import argparse
import getpass
import os

from sqlalchemy.orm import Session

from app.auth.service import create_user, get_user_by_username
from app.database.session import SessionLocal, init_db


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or verify the initial BEAST owner account")
    parser.add_argument("--username", default=os.environ.get("BEAST_BOOTSTRAP_USERNAME"))
    args = parser.parse_args()

    username = args.username or input("Owner username: ").strip()
    if not username:
        parser.error("Username cannot be empty")

    init_db()
    db: Session = SessionLocal()
    try:
        if get_user_by_username(db, username) is not None:
            print(f"Owner already exists: {username}")
            return

        password = getpass.getpass("Owner password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            parser.error("Passwords do not match")
        if len(password) < 12:
            parser.error("Owner password must be at least 12 characters")

        create_user(db, username, password)
        print(f"Created BEAST owner: {username}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
