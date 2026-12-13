"""Authentication logic: Google and username/password sign-in, plus audit writes."""
import json
import re
from datetime import UTC, timedelta

from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models.audit import AuditLog
from app.models.user import User
from app.utils.helpers import utcnow

USERNAME_RE = re.compile(r"^[a-z0-9_]{3,30}$")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128  # stops absurdly long inputs from slowing the hash
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
INVALID_LOGIN = "Invalid username or password."

COMMON_PASSWORDS = frozenset(
    {
        "password", "password1", "password12", "password123", "12345678", "123456789",
        "1234567890", "qwerty123", "qwertyui", "qwertyuiop", "iloveyou", "admin123",
        "welcome1", "welcome123", "letmein123", "abc12345", "cricket123", "cricketer",
        "cricpro123", "11111111", "passw0rd", "india123", "virat1818", "dhoni0707",
    }
)

# Used to burn the same time when the username does not exist (timing-attack defence).
_DUMMY_HASH = generate_password_hash("cricpro-dummy-password")


class AuthError(Exception):
    """Sign-in refused. The message is safe to show to the user."""


class AccountDisabledError(AuthError):
    """The account exists but has been deactivated."""


class ValidationError(AuthError):
    """Sign-up form problems, keyed by field name."""

    def __init__(self, errors: dict[str, str]):
        super().__init__("Please fix the highlighted fields.")
        self.errors = errors


def record_audit(
    action: str,
    *,
    user_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    details: dict | None = None,
    ip_address: str | None = None,
    commit: bool = True,
) -> None:
    """Write one audit entry. Never pass secrets, passwords or tokens in `details`."""
    db.session.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=json.dumps(details) if details else None,
            ip_address=ip_address,
        )
    )
    if commit:
        db.session.commit()


# ---------------------------------------------------------------- username / password


def _as_utc(value):
    """SQLite returns naive datetimes; treat them as UTC."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def validate_password(password: str, username: str = "") -> str | None:
    """Return an error message, or None if the password is acceptable."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Use at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Use at most {MAX_PASSWORD_LENGTH} characters."
    lowered = password.lower()
    if lowered in COMMON_PASSWORDS:
        return "That password is too common. Choose something harder to guess."
    if username and lowered == username.lower():
        return "Your password must not be the same as your username."
    return None


def register_local_user(
    full_name: str,
    username: str,
    password: str,
    confirm: str,
    ip_address: str | None = None,
) -> User:
    """Create a username/password account. Raises ValidationError on bad input."""
    full_name = " ".join((full_name or "").split())
    username = (username or "").strip().lower()
    password = password or ""
    errors: dict[str, str] = {}

    if not 2 <= len(full_name) <= 100:
        errors["full_name"] = "Enter your name (2 to 100 characters)."

    if not USERNAME_RE.match(username):
        errors["username"] = "Use 3 to 30 characters: letters, numbers or underscores."
    elif db.session.execute(db.select(User.id).where(User.username == username)).first():
        errors["username"] = "That username is taken."

    password_error = validate_password(password, username)
    if password_error:
        errors["password"] = password_error
    elif password != (confirm or ""):
        errors["confirm"] = "Passwords do not match."

    if errors:
        raise ValidationError(errors)

    user = User(
        username=username,
        name=full_name,
        password_hash=generate_password_hash(password),
        last_login_at=utcnow(),
    )
    db.session.add(user)
    try:
        db.session.flush()
    except IntegrityError:  # two people claimed the name at the same moment
        db.session.rollback()
        raise ValidationError({"username": "That username is taken."}) from None

    record_audit(
        "user_created",
        user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        details={"method": "password"},
        ip_address=ip_address,
        commit=False,
    )
    record_audit(
        "login_success",
        user_id=user.id,
        details={"method": "password"},
        ip_address=ip_address,
        commit=False,
    )
    db.session.commit()
    return user


def authenticate_local(
    username: str, password: str, ip_address: str | None = None
) -> User:
    """Check a username and password. Raises AuthError with a safe message."""
    username = (username or "").strip().lower()
    password = (password or "")[:MAX_PASSWORD_LENGTH]

    user = None
    if USERNAME_RE.match(username):
        user = db.session.execute(
            db.select(User).where(User.username == username)
        ).scalar_one_or_none()

    if user is None or not user.password_hash:
        check_password_hash(_DUMMY_HASH, password)  # same cost as a real check
        record_audit("login_failed", details={"reason": "unknown_user"}, ip_address=ip_address)
        raise AuthError(INVALID_LOGIN)

    now = utcnow()
    locked_until = _as_utc(user.locked_until)
    if locked_until is not None and locked_until > now:
        minutes = int((locked_until - now).total_seconds() // 60) + 1
        record_audit(
            "login_blocked",
            user_id=user.id,
            details={"reason": "locked"},
            ip_address=ip_address,
        )
        raise AuthError(f"Too many failed attempts. Try again in {minutes} minutes.")

    if not check_password_hash(user.password_hash, password):
        user.failed_login_count += 1
        if user.failed_login_count >= MAX_FAILED_LOGINS:
            user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
            user.failed_login_count = 0
        record_audit(
            "login_failed",
            user_id=user.id,
            details={"reason": "bad_password"},
            ip_address=ip_address,
            commit=False,
        )
        db.session.commit()
        raise AuthError(INVALID_LOGIN)

    if not user.is_active:
        record_audit(
            "login_blocked",
            user_id=user.id,
            details={"reason": "account_disabled"},
            ip_address=ip_address,
        )
        raise AccountDisabledError("This account has been deactivated.")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    record_audit(
        "login_success",
        user_id=user.id,
        details={"method": "password"},
        ip_address=ip_address,
        commit=False,
    )
    db.session.commit()
    return user


# ---------------------------------------------------------------------- Google


def _is_email_verified(value) -> bool:
    return value is True or str(value).lower() == "true"


def find_or_create_user(userinfo: dict, ip_address: str | None = None) -> tuple[User, bool]:
    """Return (user, created) for a verified Google identity.

    `userinfo` is the claims dict from Google's ID token.
    """
    sub = str(userinfo.get("sub") or "").strip()
    email = str(userinfo.get("email") or "").strip().lower()

    if not sub or not email:
        raise AuthError("Google did not return the account details we need.")
    if not _is_email_verified(userinfo.get("email_verified")):
        record_audit(
            "login_failed", details={"reason": "email_not_verified"}, ip_address=ip_address
        )
        raise AuthError("Your Google email address is not verified.")

    name = (userinfo.get("name") or email.split("@")[0])[:150]
    picture = userinfo.get("picture")
    picture_url = picture if isinstance(picture, str) and picture.startswith("https://") else None

    user = db.session.execute(db.select(User).where(User.google_sub == sub)).scalar_one_or_none()
    created = False

    if user is None:
        clash = db.session.execute(db.select(User).where(User.email == email)).scalar_one_or_none()
        if clash is not None:
            record_audit(
                "login_failed", details={"reason": "email_conflict"}, ip_address=ip_address
            )
            raise AuthError("This email is already linked to a different Google account.")
        user = User(google_sub=sub, email=email, name=name, picture_url=picture_url)
        db.session.add(user)
        db.session.flush()  # assigns user.id
        created = True
        record_audit(
            "user_created",
            user_id=user.id,
            entity_type="user",
            entity_id=user.id,
            ip_address=ip_address,
            commit=False,
        )
    else:
        if not user.is_active:
            record_audit(
                "login_blocked",
                user_id=user.id,
                details={"reason": "account_disabled"},
                ip_address=ip_address,
            )
            raise AccountDisabledError("This account has been deactivated.")
        # Keep profile details in sync with Google (skip the email if another row owns it)
        if email != user.email:
            taken = db.session.execute(
                db.select(User.id).where(User.email == email, User.id != user.id)
            ).first()
            if taken is None:
                user.email = email
        user.name = name
        user.picture_url = picture_url

    user.last_login_at = utcnow()
    record_audit("login_success", user_id=user.id, ip_address=ip_address, commit=False)
    db.session.commit()
    return user, created