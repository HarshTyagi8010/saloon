from io import BytesIO
from pathlib import Path
from fastapi import UploadFile
from PIL import Image, ImageOps
from .config import settings

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
VALID_SLOTS = {"front", "side", "back", "extra"}


class UploadError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 415):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


async def validate_and_strip(upload: UploadFile, slot: str) -> tuple[bytes, str]:
    if slot not in VALID_SLOTS:
        raise UploadError("INVALID_SLOT", "Invalid photo slot", 400)
    if upload.content_type not in ALLOWED_TYPES:
        raise UploadError("UNSUPPORTED_FORMAT", "Only JPG, PNG, or WEBP images are allowed.", 415)
    raw = await upload.read()
    if len(raw) > settings.max_upload_mb * 1024 * 1024:
        raise UploadError("FILE_TOO_LARGE", "A photo exceeds the 8 MB limit", 400)
    try:
        image = Image.open(BytesIO(raw))
        if not image.format or image.format.upper() not in {"JPEG", "PNG", "WEBP"}:
            raise UploadError("UNSUPPORTED_FORMAT", "Only JPG, PNG, or WEBP images are allowed.", 415)
        image.load()
        image = ImageOps.exif_transpose(image).convert("RGB")
    except UploadError:
        raise
    except Exception:
        raise UploadError("UNSUPPORTED_FORMAT", "Only JPG, PNG, or WEBP images are allowed.", 415)

    out = BytesIO()
    image.save(out, format="JPEG", quality=92)
    return out.getvalue(), "image/jpeg"

