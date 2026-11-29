"""Restore a verified SQLite backup after stopping the BEAST service."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.recovery.service import restore_backup, sqlite_database_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", required=True, type=Path, help="Verified .db backup file")
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Required acknowledgement that the current database will be replaced",
    )
    args = parser.parse_args()

    result = restore_backup(args.backup, sqlite_database_path(), confirmed=args.confirm)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
