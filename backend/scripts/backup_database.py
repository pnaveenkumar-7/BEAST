"""Create a verified, timestamped SQLite backup."""

from __future__ import annotations

import json

from app.recovery.service import create_backup


def main() -> None:
    result = create_backup()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
