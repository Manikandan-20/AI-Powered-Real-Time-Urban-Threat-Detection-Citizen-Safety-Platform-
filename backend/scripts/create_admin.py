"""One-time interactive CLI script to create an ADMIN user in the configured database.

Usage (from E:\\Urban-Threat-Detection\\backend):
    python scripts\\create_admin.py
"""

from getpass import getpass
from pathlib import Path
import re
import sys

# Ensure backend root is on sys.path regardless of how the script is invoked
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.database import SessionLocal, init_db
from app.models.user import User, UserRole
from app.utils.security import hash_password

_EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _prompt_valid_email() -> str:
    email = input("Administrator email: ").strip().lower()
    if not _EMAIL_REGEX.match(email):
        raise ValueError("Invalid email address format.")
    return email


def _prompt_full_name() -> str:
    full_name = input("Administrator full name: ").strip()
    if len(full_name) < 2 or len(full_name) > 120:
        raise ValueError("Full name must be between 2 and 120 characters.")
    return full_name


def _prompt_confirmed_password() -> str:
    password = getpass("Administrator password (min 8 characters): ")
    if len(password) < 8 or len(password) > 128:
        raise ValueError("Password must be between 8 and 128 characters.")
    confirm = getpass("Confirm password: ")
    if password != confirm:
        raise ValueError("Passwords do not match.")
    return password


def create_admin_interactive() -> int:
    """Create a single ADMIN account using the backend database and password hasher."""
    init_db()
    db = SessionLocal()
    try:
        full_name = _prompt_full_name()
        email = _prompt_valid_email()

        existing = db.query(User).filter(User.email == email).first()
        if existing is not None:
            if existing.role == UserRole.CITIZEN.value:
                print(
                    f"Conflict: '{email}' is already registered as a CITIZEN account "
                    f"(user id={existing.id}). Refusing to silently promote a citizen "
                    "account to ADMIN. Use a dedicated administrator email address.",
                    file=sys.stderr,
                )
                return 1
            print(
                f"Conflict: '{email}' already exists with role '{existing.role}' "
                f"(user id={existing.id}). No changes were made.",
                file=sys.stderr,
            )
            return 1

        password = _prompt_confirmed_password()

        admin_user = User(
            full_name=full_name,
            email=email,
            hashed_password=hash_password(password),
            role=UserRole.ADMIN.value,
            is_active=True,
        )
        db.add(admin_user)
        db.commit()
        db.refresh(admin_user)

        print(
            f"Administrator account created successfully: "
            f"id={admin_user.id}, email={admin_user.email}, "
            f"role={admin_user.role}, is_active={admin_user.is_active}"
        )
        return 0
    except ValueError as exc:
        db.rollback()
        print(f"Validation error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        db.rollback()
        print("\nAborted by user.", file=sys.stderr)
        return 1
    except Exception as exc:
        db.rollback()
        print(f"Failed to create administrator account: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(create_admin_interactive())
