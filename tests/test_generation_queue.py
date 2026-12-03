import tempfile
import unittest
from pathlib import Path

from linkedin_connector.database import JobStore
from linkedin_connector.generation_store import GenerationStore, STOPPED_BY_USER_ERROR
from tests.test_automation import make_job


class GenerationQueueTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.store = JobStore(Path(self.temp_dir.name) / "data" / "jobs.sqlite3")
        self.store.sync_jobs([make_job("111111111"), make_job("222222222"), make_job("333333333")])
        self.tasks = GenerationStore(self.store)
        self.tasks.reconcile()

    def test_overview_splits_running_queued_new_and_regenerate(self) -> None:
        connection = self.store._connection()
        connection.execute(
            "INSERT INTO job_materials(linkedin_job_id,cover_letter_text,updated_at) VALUES (?,?,?)",
            ("333333333", "Existing letter", "2026-01-01T00:00:00+00:00"))
        connection.commit()
        connection.close()
        self.tasks.queue_manual("333333333")
        claimed = self.tasks.claim_next(auto_enabled=True)
        self.assertIsNotNone(claimed)
        overview = self.tasks.queue_overview()
        self.assertTrue(overview["active"])
        self.assertEqual(overview["counts"], {"running": 1, "queued": 2, "new": 2, "regenerate": 1})
        self.assertEqual(overview["items"][0]["state"], "RUNNING")
        self.assertEqual(overview["items"][0]["kind"], "regenerate")

    def test_stop_all_empties_queue_and_interrupts_running(self) -> None:
        claimed = self.tasks.claim_next(auto_enabled=True)
        job_id, digest = str(claimed["linkedin_job_id"]), str(claimed["job_hash"])
        stopped = self.tasks.stop_all()
        self.assertEqual(stopped, {"running": 1, "queued": 2})
        self.assertFalse(self.tasks.is_running(job_id, digest))
        self.assertFalse(self.tasks.queue_overview()["active"])
        self.assertIsNone(self.tasks.claim_next(auto_enabled=True))
        self.assertEqual(self.tasks.get(job_id)["error_code"], STOPPED_BY_USER_ERROR)
        # A later reconcile with unchanged jobs must not silently restart them.
        self.assertEqual(self.tasks.reconcile(), 0)
        self.assertFalse(self.tasks.queue_overview()["active"])

    def test_stop_all_restores_bulk_items_that_had_not_started(self) -> None:
        self.tasks.stop_all()
        batch = self.tasks.queue_bulk_regeneration("a" * 32, ["111111111", "222222222"], only_new=True)
        self.assertEqual(batch["counts"]["queued"], 2)
        self.tasks.stop_all()
        status = self.tasks.bulk_regeneration_status("a" * 32)
        self.assertTrue(status["complete"])
        self.assertEqual(status["counts"]["cancelled"], 2)
        self.assertFalse(self.tasks.queue_overview()["active"])


if __name__ == "__main__":
    unittest.main()
