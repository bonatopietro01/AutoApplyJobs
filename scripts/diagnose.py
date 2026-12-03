"""Print a health report of recent cover-letter generations.

Usage (from the project folder):
    .\\.venv\\Scripts\\python.exe scripts\\diagnose.py            # last 14 days
    .\\.venv\\Scripts\\python.exe scripts\\diagnose.py --days 30
    .\\.venv\\Scripts\\python.exe scripts\\diagnose.py --job 4488144399
    .\\.venv\\Scripts\\python.exe scripts\\diagnose.py --json

Read-only: it opens data/jobs.sqlite3 and data/logs/events.jsonl, makes no
network calls and never prints CV or letter text.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from linkedin_connector.diagnostics import DiagnosticsStore  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--job", default="")
    parser.add_argument("--data", default=str(ROOT / "data"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = Path(args.data)
    database = data / "jobs.sqlite3"
    if not database.exists():
        print(f"Database non trovato: {database}")
        return 1
    store = DiagnosticsStore(database)
    if args.job:
        recent = store.latest(args.job, limit=10)
        print(json.dumps(recent, ensure_ascii=False, indent=2))
        return 0
    summary = store.summary(days=args.days, log_directory=data / "logs")
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    print(f"== Diagnostica generazioni: ultimi {summary['window_days']} giorni ==")
    print(f"Generazioni registrate: {summary['generations']}")
    print("\nProblemi da guardare:")
    for finding in summary["findings"]:
        print(f"  - {finding}")
    for label, key in (("Esiti", "outcomes"), ("Laya (selezione)", "laya_selection"),
                       ("Motivi di revisione", "review_reasons"),
                       ("Formule prima della correzione", "style_phrases_before_fix"),
                       ("Modelli", "models"), ("Tempi mediani ms", "stage_median_ms"),
                       ("Database", "database"), ("Warning nei log", "log_warnings")):
        print(f"\n{label}:")
        value = summary.get(key) or {}
        if isinstance(value, dict) and value:
            for name, item in value.items():
                print(f"  {name}: {item}")
        else:
            print("  —")
    print(f"\nRiscritture di stile applicate: {summary['quality_rewrites_applied']}")
    print(f"Esempi di stile medi per lettera: {summary['average_style_examples']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
