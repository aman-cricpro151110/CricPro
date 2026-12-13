"""Authentication logic: find or create a user from Google's identity, and audit writes."""
import json

from app.extensions import db
from app.models.audit import AuditLog
from app.models.user import User
from app.utils.helpers import utcnow


class AuthError(Exception):
    """Sign-in refused. The message is safe to show to the user."""


class AccountDisabledError(AuthError):
    """The account exists but has been deactivated."""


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
    """Write one audit entry. Never pass secrets or tokens in `details`."""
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