"""Player photos: validate, resize, store in the data folder and clean up."""
import io
import re
import secrets
from pathlib import Path

from flask import current_app
from flask_login import current_user
from PIL import Image, ImageOps, UnidentifiedImageError

from app.extensions import db
from app.models.player import Player
from app.services.auth_service import record_audit

MAX_BYTES = 2_000_000
MAX_PIXELS = 25_000_000
SIZE = 400
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
NAME_RE = re.compile(r"^[a-f0-9]{32}\.jpg$")


class PhotoError(Exception):
    """The picture was refused. The message is safe to show."""


def photo_dir() -> Path:
    path = Path(current_app.config["DATA_DIR"]) / "photos"
    path.mkdir(parents=True, exist_ok=True)
    return path


def path_for(filename: str | None) -> Path | None:
    """The file on disk, or None if the stored name is missing or not one of ours."""
    if not filename or not NAME_RE.match(filename):
        return None
    return photo_dir() / filename


def delete_file(filename: str | None) -> None:
    path = path_for(filename)
    if path is not None:
        path.unlink(missing_ok=True)


def process(data: bytes) -> bytes:
    """Check an image and return a clean 400x400 JPEG."""
    if not data:
        raise PhotoError("That file is empty.")
    if len(data) > MAX_BYTES:
        raise PhotoError("That picture is too large. The limit is 2 MB.")
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in ALLOWED_FORMATS:
                raise PhotoError("Use a JPEG, PNG or WebP picture.")
            if image.width * image.height > MAX_PIXELS:
                raise PhotoError("That picture has too many pixels. Use a smaller one.")
            image.load()
            image = ImageOps.exif_transpose(image)
            rgba = image.convert("RGBA")
            background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            flat = Image.alpha_composite(background, rgba).convert("RGB")
            square = ImageOps.fit(flat, (SIZE, SIZE), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            square.save(out, "JPEG", quality=85, optimize=True)  # re-encoding drops EXIF data
            return out.getvalue()
    except PhotoError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise PhotoError("That file is not a valid picture.") from None


def save_photo(player: Player, upload, ip_address: str | None = None) -> None:
    if upload is None or not upload.filename:
        raise PhotoError("Choose a picture first.")
    jpeg = process(upload.stream.read(MAX_BYTES + 1))
    name = secrets.token_hex(16) + ".jpg"
    (photo_dir() / name).write_bytes(jpeg)
    old = player.photo_filename
    player.photo_filename = name
    record_audit(
        "player_photo_saved",
        user_id=current_user.id,
        entity_type="player",
        entity_id=player.id,
        ip_address=ip_address,
        commit=False,
    )
    db.session.commit()
    delete_file(old)


def remove_photo(player: Player, ip_address: str | None = None) -> bool:
    old = player.photo_filename
    if not old:
        return False
    player.photo_filename = None
    record_audit(
        "player_photo_removed",
        user_id=current_user.id,
        entity_type="player",
        entity_id=player.id,
        ip_address=ip_address,
        commit=False,
    )
    db.session.commit()
    delete_file(old)
    return True