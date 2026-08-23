"""Local filesystem media storage (spec §20, §104, §133).

Namespaced keys: users/{user_id}/wardrobe/{item_id}/{uuid}.{ext}
For production swap with an S3 adapter behind the same interface.
"""

from __future__ import annotations

import io
import shutil
import uuid
from pathlib import Path

from PIL import Image

from app.config import Settings

MAX_DIMENSION = 6000


def _validate_bytes(data: bytes, max_bytes: int) -> tuple[bool, str]:
    if len(data) > max_bytes:
        return False, "too_large"
    try:
        img = Image.open(io.BytesIO(data))
        img.verify()
    except Exception:
        return False, "invalid_image"
    return True, "ok"


def _detect_content_type(data: bytes) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _extension(content_type: str) -> str:
    return {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(content_type, "jpg")


class MediaStorage:
    def __init__(self, settings: Settings) -> None:
        self.root = Path(settings.storage_root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_bytes = settings.max_upload_bytes
        self.thumb_size = settings.thumbnail_size

    def _path(self, key: str) -> Path:
        return self.root / key

    def store(
        self, user_id: str, item_id: str | None, data: bytes
    ) -> tuple[str, str | None, str, int, int | None, int | None]:
        """Returns (storage_key, thumb_key, content_type, size, width, height)."""
        ok, err = _validate_bytes(data, self.max_bytes)
        if not ok:
            raise ValueError(err)
        content_type = _detect_content_type(data)
        ext = _extension(content_type)
        file_uuid = uuid.uuid4().hex[:12]
        prefix = f"users/{user_id}/wardrobe/{item_id or 'unlinked'}"
        key = f"{prefix}/{file_uuid}.{ext}"
        img = Image.open(io.BytesIO(data))
        if img.width > MAX_DIMENSION or img.height > MAX_DIMENSION:
            img.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.LANCZOS)
        w, h = img.size
        # Strip EXIF (spec §21)
        clean = Image.new(img.mode, img.size)
        clean.putdata(list(img.getdata()))
        clean.save(self._path(key), format=ext.upper() if ext != "jpg" else "JPEG", quality=90)
        # Thumbnail
        thumb = img.copy()
        thumb.thumbnail((self.thumb_size, self.thumb_size), Image.LANCZOS)
        thumb_key = key.replace(f".{ext}", f"_thumb.{ext}")
        thumb.save(self._path(thumb_key), format=ext.upper() if ext != "jpg" else "JPEG", quality=80)
        return key, thumb_key, content_type, len(data), w, h

    def read(self, key: str) -> bytes | None:
        p = self._path(key)
        return p.read_bytes() if p.exists() else None

    def read_thumb(self, key: str, thumb_key: str | None) -> bytes:
        if thumb_key:
            data = self.read(thumb_key)
            if data:
                return data
        return self.read(key) or b""

    def delete(self, key: str) -> None:
        p = self._path(key)
        if p.exists():
            p.unlink()
        thumb = key.rsplit(".", 1)[0] + "_thumb." + key.rsplit(".", 1)[1]
        tp = self._path(thumb)
        if tp.exists():
            tp.unlink()

    def delete_all_for_user(self, user_id: str) -> int:
        base = self.root / f"users/{user_id}"
        if not base.exists():
            return 0
        count = sum(1 for _ in base.rglob("*") if _.is_file())
        shutil.rmtree(base, ignore_errors=True)
        return count
