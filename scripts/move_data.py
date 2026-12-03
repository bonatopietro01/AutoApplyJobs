"""Move the live data folder out of OneDrive (copy first, original left untouched).

Usage (close the dashboard first):
    .\\.venv\\Scripts\\python.exe scripts\\move_data.py
    .\\.venv\\Scripts\\python.exe scripts\\move_data.py --target "D:\\JobLetterStudio\\data"
    .\\.venv\\Scripts\\python.exe scripts\\move_data.py --undo

What it does:
1. copies jobs.sqlite3 with the SQLite backup API (consistent copy) and every other file;
2. writes data_location.txt in the project folder so the app uses the new folder;
3. leaves the old ./data folder in place: delete it yourself once everything works.
Daily database backups are then written to ./data_backups (inside OneDrive, safe: they are
closed files, never the live database).
"""
from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POINTER = ROOT / "data_location.txt"


def default_target() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "JobLetterStudio" / "data"


def main() -> int:
    parser = argparse.ArgumentParser(description="Move the app data folder out of OneDrive.")
    parser.add_argument("--source", default=str(ROOT / "data"))
    parser.add_argument("--target", default=str(default_target()))
    parser.add_argument("--undo", action="store_true", help="Use ./data again (removes data_location.txt).")
    args = parser.parse_args()
    if args.undo:
        POINTER.unlink(missing_ok=True)
        print("data_location.txt rimosso: l'app usa di nuovo la cartella ./data.")
        return 0
    source, target = Path(args.source).resolve(), Path(args.target).expanduser().resolve()
    database = source / "jobs.sqlite3"
    if not database.exists():
        print(f"Database non trovato in {source}.")
        return 1
    if (target / "jobs.sqlite3").exists():
        print(f"{target} contiene già un database: non lo sovrascrivo.")
        return 1
    target.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        if item.name.startswith("jobs.sqlite3"):
            continue
        destination = target / item.name
        if item.is_dir():
            shutil.copytree(item, destination, dirs_exist_ok=True)
        else:
            shutil.copy2(item, destination)
    with sqlite3.connect(database, timeout=15) as live, sqlite3.connect(target / "jobs.sqlite3") as copy:
        live.backup(copy)
    with sqlite3.connect(target / "jobs.sqlite3") as check:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            print("Verifica di integrità fallita: data_location.txt NON è stato scritto.")
            return 1
    POINTER.write_text(str(target), encoding="utf-8")
    print(f"Dati copiati in {target}.")
    print("L'app userà la nuova cartella dal prossimo avvio. La vecchia ./data è rimasta intatta.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
