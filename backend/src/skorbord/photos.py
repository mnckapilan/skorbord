"""Photo files on disk: checking uploads, random unguessable names, and serving them.

A photo's URL is its capability: names are random, and only endpoints that may show a photo
(your own team's submissions, the host's judging log, the gallery once the game is over) ever
return one.
"""

import re
import secrets
from pathlib import Path

# Phones resize to ~1600px JPEG before uploading (a few hundred KB); this is a generous cap.
MAX_BYTES = 10 * 1024 * 1024
URL_PREFIX = "/photos/"

_NAME = re.compile(r"^[A-Za-z0-9_-]{22,64}\.(?:jpg|png|webp)$")
_SIGNATURES = (
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
)


def image_extension(data: bytes) -> str | None:
    """The file extension for a JPEG, PNG or WebP image (by its magic bytes), else None."""
    for signature, ext in _SIGNATURES:
        if data.startswith(signature):
            return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def save(photos_dir: Path, data: bytes, ext: str) -> str:
    """Write the photo under a new random name and return that name."""
    name = f"{secrets.token_urlsafe(24)}.{ext}"
    (photos_dir / name).write_bytes(data)
    return name


MIME_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def mime_type(name: str) -> str:
    return MIME_TYPES[name.rsplit(".", 1)[-1]]


def url(name: str | None) -> str | None:
    return None if name is None else f"{URL_PREFIX}{name}"


def path_for(photos_dir: Path, name: str) -> Path | None:
    """The file for a stored photo name, or None if the name isn't one we'd ever create."""
    if not _NAME.match(name):
        return None
    path = photos_dir / name
    return path if path.is_file() else None


def delete(photos_dir: Path, names: list[str]) -> None:
    """Remove stored photos (names we never created, or already gone, are skipped)."""
    for name in names:
        path = path_for(photos_dir, name)
        if path is not None:
            path.unlink(missing_ok=True)
