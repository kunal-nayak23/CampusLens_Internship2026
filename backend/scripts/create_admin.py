"""Create or reset a CampusLens administrator account.

    python scripts/create_admin.py admin@college.edu
(you are asked for the password; it is never echoed, stored in plain text or logged)
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.core.errors import AppError  # noqa: E402
from app.core.security import hash_password, revoke_sessions, utcnow  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.models import User  # noqa: E402
from app.services.accounts import normalize_email  # noqa: E402
from app.services.admin_log import log_activity  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    try:
        email = normalize_email(sys.argv[1])
    except AppError as e:
        print(e.message)
        return 1
    init_db()
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == email))
        if existing and existing.role != "admin":
            print(f"{email} is a student account. Making it an administrator gives it full control.")
            if input("Type YES to continue: ").strip() != "YES":
                print("Nothing was changed.")
                return 1
    password = getpass.getpass("New admin password (min 10 characters): ")
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.")
        return 1
    try:
        pw_hash = hash_password(password, email)
    except AppError as e:
        print(e.message)
        return 1
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            user.password_hash, user.role, user.is_active = pw_hash, "admin", True
            user.password_changed_at = utcnow()
            revoke_sessions(db, user.id)
            action = "updated"
        else:
            user = User(email=email, full_name="Administrator", role="admin", password_hash=pw_hash,
                        password_changed_at=utcnow())
            db.add(user)
            db.flush()
            action = "created"
        log_activity(db, None, f"admin.{action}_by_script", f"users:{user.id}", "scripts/create_admin.py")
        db.commit()
    print(f"Administrator {email} {action}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
