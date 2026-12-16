"""Image checking and resizing. Uses Pillow to build small test pictures."""
import io

import pytest
from PIL import Image

from app.services import player_photo_service as photos


def _image(fmt="PNG", size=(800, 600), mode="RGB", color=(200, 30, 30)):
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, fmt)
    return buffer.getvalue()


def _open(data):
    return Image.open(io.BytesIO(data))


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_supported_formats_become_a_400px_jpeg(fmt):
    result = _open(photos.process(_image(fmt)))
    assert result.format == "JPEG"
    assert result.size == (photos.SIZE, photos.SIZE)


def test_tall_and_wide_pictures_are_cropped_square():
    for size in ((300, 900), (900, 300)):
        assert _open(photos.process(_image(size=size))).size == (400, 400)


def test_transparent_png_gets_a_white_background():
    data = photos.process(_image(mode="RGBA", color=(0, 0, 0, 0)))
    assert _open(data).convert("RGB").getpixel((200, 200)) == (255, 255, 255)


def test_unsupported_format_is_refused():
    with pytest.raises(photos.PhotoError):
        photos.process(_image("GIF", mode="P", color=0))


def test_non_images_and_empty_files_are_refused():
    for bad in (b"", b"not an image at all", b"<svg></svg>"):
        with pytest.raises(photos.PhotoError):
            photos.process(bad)


def test_oversized_files_and_images_are_refused(monkeypatch):
    monkeypatch.setattr(photos, "MAX_BYTES", 100)
    with pytest.raises(photos.PhotoError):
        photos.process(_image())
    monkeypatch.setattr(photos, "MAX_BYTES", 2_000_000)
    monkeypatch.setattr(photos, "MAX_PIXELS", 1000)
    with pytest.raises(photos.PhotoError):
        photos.process(_image())


def test_stored_names_are_validated():
    assert photos.path_for(None) is None
    assert photos.path_for("../../secret.jpg") is None
    assert photos.path_for("not-hex.jpg") is None