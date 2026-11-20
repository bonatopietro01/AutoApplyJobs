"""Per-generation diagnostics and an aggregate health report.

Every generation saves one compact JSON report (stages, Laya usage, examples,
quality checks, review reasons, models, tokens). `summary()` aggregates the
reports with the event log so problems such as "Laya never runs" or "every
letter ends in REVIEW" are visible in one place (dashboard API and CLI).
No candidate text or letter text is stored here.
"""
from __future__ import annotations

import json
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCHEMA = """CREATE TABLE IF NOT EXISTS generation_diagnostics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    linkedin_job_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    outcome TEXT NOT NULL,
    report_json TEXT NOT NULL
)"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DiagnosticsStore:
    def __init__(self, database_path: Path | str) -> None:
        self.database_path = Path(database_path)

    def _connection(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 15000")
        connection.execute(SCHEMA)
        return connection

    def save(self, job_id: str, request_id: str, outcome: str, report: dict[str, Any]) -> None:
        connection = self._connection()
        try:
            connection.execute(
                "INSERT INTO generation_diagnostics (linkedin_job_id,request_id,created_at,outcome,report_json) "
                "VALUES (?,?,?,?,?)",
                (str(job_id), str(request_id), _now(), outcome, json.dumps(report, ensure_ascii=False)[:60_000]))
            connection.execute(
                "DELETE FROM generation_diagnostics WHERE id NOT IN "
                "(SELECT id FROM generation_diagnostics ORDER BY id DESC LIMIT 2000)")
            connection.commit()
        finally:
            connection.close()

    def latest(self, job_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        connection = self._connection()
        try:
            if job_id:
                rows = connection.execute(
                    "SELECT * FROM generation_diagnostics WHERE linkedin_job_id=? ORDER BY id DESC LIMIT ?",
                    (str(job_id), int(limit))).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM generation_diagnostics ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
            return [{"job_id": row["linkedin_job_id"], "request_id": row["request_id"],
                     "created_at": row["created_at"], "outcome": row["outcome"],
                     "report": json.loads(row["report_json"])} for row in rows]
        finally:
            connection.close()

    def summary(self, *, days: int = 14, log_directory: Path | str | None = None) -> dict[str, Any]:
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        connection = self._connection()
        try:
            rows = connection.execute(
                "SELECT outcome, report_json FROM generation_diagnostics WHERE created_at >= ?", (since,)
            ).fetchall()
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            database: dict[str, Any] = {}
            if "generation_tasks" in tables:
                database["task_states"] = dict(connection.execute(
                    "SELECT state, COUNT(*) FROM generation_tasks GROUP BY state").fetchall())
            if "jobs" in tables:
                database["job_statuses"] = dict(connection.execute(
                    "SELECT status, COUNT(*) FROM jobs GROUP BY status").fetchall())
            if "cover_letter_knowledge" in tables:
                database["style_examples"] = connection.execute(
                    "SELECT COUNT(*) FROM cover_letter_knowledge").fetchone()[0]
            if "cover_letter_feedback" in tables:
                count, average = connection.execute(
                    "SELECT COUNT(*), AVG(rating) FROM cover_letter_feedback").fetchone()
                database["feedback"] = {"count": count, "average_rating": round(average, 2) if average else None}
            if "company_profiles" in tables:
                stale_before = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat(timespec="seconds")
                total, without_facts, stale = connection.execute(
                    "SELECT COUNT(*), SUM(facts_json='[]'), SUM(researched_at < ?) FROM company_profiles",
                    (stale_before,)).fetchone()
                database["company_profiles"] = {"total": total, "without_facts": without_facts or 0,
                                                "older_than_90_days": stale or 0}
            if "job_tracking" in tables:
                database["applications"] = dict(connection.execute(
                    "SELECT status, COUNT(*) FROM job_tracking GROUP BY status").fetchall())
            if "ai_usage" in tables:
                inputs, cached = connection.execute(
                    "SELECT COALESCE(SUM(input_tokens),0), COALESCE(SUM(cached_input_tokens),0) FROM ai_usage "
                    "WHERE created_at >= ?", (since,)).fetchone()
                database["prompt_cache_ratio"] = round(cached / inputs, 3) if inputs else None
            if "agent_learning" in tables:
                database["learned_rules"] = connection.execute("SELECT COUNT(*) FROM agent_learning").fetchone()[0]
        finally:
            connection.close()

        reports = [(row["outcome"], json.loads(row["report_json"])) for row in rows]
        outcomes = Counter(outcome for outcome, _ in reports)
        laya = Counter(str((report.get("laya") or {}).get("selection_state") or "unknown") for _, report in reports)
        review_reasons = Counter(reason for _, report in reports for reason in report.get("review_reasons", []))
        phrases = Counter()
        for _, report in reports:
            for item in (report.get("quality_before") or {}).get("style_issues", []):
                phrases[item["phrase"]] += 1
        rewrites = sum(1 for _, report in reports if (report.get("quality_rewrite") or {}).get("applied"))
        examples_used = [len(report.get("style_examples") or []) for _, report in reports]
        stage_ms: dict[str, list[int]] = defaultdict(list)
        for _, report in reports:
            for name, value in (report.get("stage_ms") or {}).items():
                if isinstance(value, (int, float)):
                    stage_ms[name].append(int(value))
        models = Counter(model for _, report in reports for model in report.get("models", []))
        result: dict[str, Any] = {
            "window_days": days,
            "generations": len(reports),
            "outcomes": dict(outcomes),
            "laya_selection": dict(laya),
            "laya_used_ratio": round(laya.get("READY", 0) / len(reports), 3) if reports else None,
            "review_reasons": dict(review_reasons.most_common(10)),
            "style_phrases_before_fix": dict(phrases.most_common(10)),
            "quality_rewrites_applied": rewrites,
            "average_style_examples": round(statistics.mean(examples_used), 2) if examples_used else None,
            "stage_median_ms": {name: int(statistics.median(values)) for name, values in sorted(stage_ms.items())},
            "models": dict(models),
            "database": database,
        }
        if log_directory:
            result["log_warnings"] = _log_warnings(Path(log_directory), since)
        result["findings"] = _findings(result)
        return result


def _log_warnings(log_directory: Path, since: str) -> dict[str, int]:
    counts: Counter = Counter()
    path = log_directory / "events.jsonl"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if str(event.get("timestamp", "")) < since or event.get("level") not in {"WARNING", "ERROR"}:
                continue
            code = (event.get("context") or {}).get("error_code") or event.get("event")
            counts[f'{event.get("level")}:{code}'] += 1
    return dict(counts.most_common(15))


def _findings(summary: dict[str, Any]) -> list[str]:
    """Plain-language problems worth acting on."""
    findings: list[str] = []
    total = summary["generations"]
    database = summary.get("database", {})
    if total and (summary.get("laya_used_ratio") or 0) < 0.5:
        findings.append(f"Laya usata solo nel {round(100 * (summary['laya_used_ratio'] or 0))}% delle generazioni: "
                        "controlla Impostazioni → Laya locale e i warning 'laya_*'.")
    review = summary["outcomes"].get("REVIEW", 0)
    if total and review / total > 0.5:
        findings.append(f"{review}/{total} lettere finiscono in revisione: vedi 'review_reasons'.")
    if database.get("style_examples", 99) < 5:
        findings.append(f"Solo {database.get('style_examples')} lettere di esempio: aggiungine (o vota ≥8 le migliori).")
    if (database.get("feedback") or {}).get("count", 99) < 5:
        findings.append("Pochi feedback: votare le lettere permette di imparare regole e ampliare gli esempi.")
    profiles = database.get("company_profiles") or {}
    if profiles.get("total") and profiles.get("without_facts", 0) / profiles["total"] > 0.3:
        findings.append(f"{profiles['without_facts']}/{profiles['total']} profili aziendali senza fatti verificati: "
                        "usa 'Riprova profili incompleti' (verranno ricercati solo quando servono).")
    if database.get("job_statuses", {}).get("PROCESSED", 0) == 0 and database.get("job_statuses"):
        findings.append("Nessun job segnato come PROCESSED: esporta o approva le lettere inviate.")
    if not findings:
        findings.append("Nessun problema evidente nel periodo considerato.")
    return findings
