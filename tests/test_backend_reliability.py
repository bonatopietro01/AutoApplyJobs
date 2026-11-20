from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from email.message import Message
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from linkedin_connector.ai_provider import AIProviderError, OpenAIProvider
from linkedin_connector.application_store import ApplicationStore
from linkedin_connector.database import JobStore, resolve_data_directory
from linkedin_connector.generation_store import GenerationStore
from tests.test_database import make_job


class _Response:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self, _):
        return json.dumps(self.payload).encode()


def _http_error(code: int, body: str = "", retry_after: str | None = None) -> HTTPError:
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return HTTPError("https://api.openai.com/v1/models/x", code, "error", headers, io.BytesIO(body.encode()))


class RetryTests(unittest.TestCase):
    def provider(self, outcomes: list) -> tuple[OpenAIProvider, list[float]]:
        sleeps: list[float] = []

        def transport(request, timeout):
            outcome = outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return _Response(outcome)

        return OpenAIProvider("sk-test", "gpt-4o-mini", transport=transport, sleep=sleeps.append), sleeps

    def test_transient_errors_are_retried_with_backoff(self) -> None:
        provider, sleeps = self.provider([_http_error(503), URLError("reset"), {"id": "gpt-4o-mini"}])
        provider.verify()
        self.assertEqual(provider.retry_count, 2)
        self.assertEqual(sleeps, [2.0, 6.0])

    def test_rate_limit_honours_retry_after_but_quota_is_not_retried(self) -> None:
        provider, sleeps = self.provider([_http_error(429, retry_after="1"), {"id": "gpt-4o-mini"}])
        provider.verify()
        self.assertEqual(sleeps, [1.0])
        provider, sleeps = self.provider([_http_error(429, '{"error":{"code":"insufficient_quota"}}')])
        with self.assertRaises(AIProviderError) as error:
            provider.verify()
        self.assertEqual(error.exception.code, "rate_limit")
        self.assertEqual(sleeps, [])

    def test_authentication_is_never_retried(self) -> None:
        provider, sleeps = self.provider([_http_error(401)])
        with self.assertRaises(AIProviderError):
            provider.verify()
        self.assertEqual(sleeps, [])


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.store = JobStore(self.folder / "data" / "jobs.sqlite3")
        self.store.sync_jobs([make_job("123456789")])

    def test_wal_and_consistent_backup(self) -> None:
        with sqlite3.connect(self.store.database_path) as connection:
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        backup = self.store.backup_to(self.folder / "backups")
        with sqlite3.connect(backup) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)

    def test_data_directory_can_be_configured(self) -> None:
        with patch.dict("os.environ", {"LINKEDIN_CONNECTOR_DATA_DIR": str(self.folder / "elsewhere")}):
            self.assertEqual(resolve_data_directory(), self.folder / "elsewhere")

    def test_daily_cost_cap_blocks_reservations(self) -> None:
        tasks = GenerationStore(self.store)
        with self.store._connection() as connection:
            connection.execute(
                "INSERT INTO ai_usage (linkedin_job_id,model,input_tokens,output_tokens,created_at,operation) "
                "VALUES (?,?,?,?,?,?)",
                ("123456789", "gpt-5.6", 1_000_000, 0, datetime.now(timezone.utc).isoformat(), "agent"))
        self.assertAlmostEqual(tasks.spent_today_usd(), 4.0, places=2)
        self.assertIsNone(tasks.reserve_api_call("123456789", "gpt-4o-mini", "agent",
                                                 daily_limit=100, daily_cost_limit_usd=3.0))
        self.assertIsNotNone(tasks.reserve_api_call("123456789", "gpt-4o-mini", "agent",
                                                    daily_limit=100, daily_cost_limit_usd=10.0))

    def test_application_tracking(self) -> None:
        app = ApplicationStore(self.store)
        self.assertIsNone(app.get_tracking("123456789"))
        tracked = app.set_tracking("123456789", "APPLIED")
        self.assertEqual(tracked["status"], "APPLIED")
        self.assertTrue(tracked["applied_at"])
        self.assertEqual(app.set_tracking("123456789", "INTERVIEW")["applied_at"], tracked["applied_at"])
        self.assertIsNone(app.set_tracking("123456789", ""))


if __name__ == "__main__":
    unittest.main()
