"""Verify a SQLite backup can be restored/opened (non-destructive).

Usage:
  python scripts/verify_backup_restore.py path/to/backup.sqlite

This does NOT touch the live database. It copies the backup to a temp file,
opens it with sqlite3, runs integrity_check, and prints basic table counts.
"""
from __future__ import annotations

import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python scripts/verify_backup_restore.py <backup.sqlite>")
        return 2
    src = Path(sys.argv[1]).resolve()
    if not src.exists():
        print(f"Backup not found: {src}")
        return 2

    with tempfile.TemporaryDirectory() as td:
        dst = Path(td) / src.name
        shutil.copy2(src, dst)
        con = sqlite3.connect(dst)
        try:
            cur = con.cursor()
            cur.execute("PRAGMA integrity_check;")
            row = cur.fetchone()
            ok = row and str(row[0]).lower() == "ok"
            print(f"integrity_check: {row[0] if row else 'NO RESULT'}")
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            tables = [r[0] for r in cur.fetchall()]
            print(f"tables: {len(tables)}")
            for t in tables[:10]:
                try:
                    cur.execute(f"SELECT COUNT(*) FROM '{t}'")
                    c = cur.fetchone()[0]
                    print(f" - {t}: {c} rows")
                except Exception as e:
                    print(f" - {t}: count failed ({e})")
            return 0 if ok else 1
        finally:
            con.close()


if __name__ == "__main__":
    raise SystemExit(main())
