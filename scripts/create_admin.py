"""Create a staff account or rotate its password without exposing it on the command line."""
import argparse
from getpass import getpass
import re

from sqlalchemy import delete, select

from app.config import get_settings
from app.core.security import PASSWORDS
from app.database import make_database
from app.models import Administrator, AdminSession

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", required=True)
    parser.add_argument("--reset", action="store_true", help="Rotate an existing password and revoke its sessions")
    args = parser.parse_args()
    username = args.username.strip().casefold()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.@-]{2,79}", username):
        parser.error("Use 3–80 letters, digits, dots, underscores, @ or hyphens.")
    _, sessions = make_database(get_settings().database_url)
    with sessions() as db:
        admin = db.scalar(select(Administrator).where(Administrator.username == username))
        if bool(admin) != args.reset:
            parser.error("Use --reset for an existing account. Omit it when creating a new account.")
        password = getpass("New password: ")
        if not 14 <= len(password) <= 256:
            parser.error("Use a unique password of 14–256 characters.")
        if password != getpass("Repeat password: "):
            parser.error("Passwords differ.")
        password_hash = PASSWORDS.hash(password)
        if admin:
            admin.password_hash = password_hash
            db.execute(delete(AdminSession).where(AdminSession.admin_id == admin.id))
        else:
            db.add(Administrator(username=username, password_hash=password_hash, role="administrator"))
        db.commit()
    print("Administrator credentials saved.")

if __name__ == "__main__":
    main()
