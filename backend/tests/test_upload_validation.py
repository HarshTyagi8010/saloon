import asyncio
from datetime import datetime, timezone
import io
import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from starlette.datastructures import Headers
from PIL import Image

from app.auth import hash_password
from app.db import get_db
from app.main import app
from app.uploads import UploadError, validate_and_strip

client = TestClient(app)


def make_upload(content_type: str, data: bytes, filename: str = "photo.jpg") -> UploadFile:
    return UploadFile(io.BytesIO(data), size=len(data), headers=Headers({"content-type": content_type}), filename=filename)


@pytest.fixture(autouse=True)
def setup_user():
    db = get_db()

    async def add_u():
        await db.users.update_one(
            {"email": "uploadtest@glow.local"},
            {
                "$set": {
                    "name": "Upload Test",
                    "email": "uploadtest@glow.local",
                    "password_hash": hash_password("testpass"),
                    "role": "customer",
                    "is_active": True,
                    "created_at": datetime.now(timezone.utc),
                }
            },
            upsert=True,
        )

    asyncio.run(add_u())


@pytest.mark.asyncio
async def test_png_is_stripped_and_converted_to_jpeg():
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), (180, 100, 120)).save(buffer, format="PNG")
    upload = make_upload("image/png", buffer.getvalue())
    data, content_type = await validate_and_strip(upload, "front")
    assert content_type == "image/jpeg"
    assert data.startswith(b"\xff\xd8")


@pytest.mark.asyncio
async def test_rejects_invalid_slot_and_type():
    upload = make_upload("text/plain", b"not an image")
    with pytest.raises(UploadError) as exc_info:
        await validate_and_strip(upload, "profile")
    assert exc_info.value.status_code == 400


def test_api_upload_format_validation():
    # Login as customer
    login_resp = client.post("/auth/login", json={"email": "uploadtest@glow.local", "password": "testpass"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # a) real GIF renamed to .jpg -> returns 415
    gif_buf = io.BytesIO()
    Image.new("RGB", (30, 30), (255, 0, 0)).save(gif_buf, format="GIF")
    gif_bytes = gif_buf.getvalue()

    resp_gif = client.post(
        "/jobs",
        data={"gender": "women", "services": '["hairstyle"]', "consent": "true"},
        files={"front": ("fake_gif.jpg", gif_bytes, "image/jpeg")},
        headers=headers,
    )
    assert resp_gif.status_code == 415
    assert resp_gif.json()["code"] == "UNSUPPORTED_FORMAT"
    assert resp_gif.json()["message"] == "Only JPG, PNG, or WEBP images are allowed."

    # b) real PNG -> 200
    png_buf = io.BytesIO()
    Image.new("RGB", (30, 30), (0, 255, 0)).save(png_buf, format="PNG")
    png_bytes = png_buf.getvalue()

    resp_png = client.post(
        "/jobs",
        data={"gender": "women", "services": '["hairstyle"]', "consent": "true"},
        files={"front": ("valid.png", png_bytes, "image/png")},
        headers=headers,
    )
    assert resp_png.status_code == 200

    # c) real JPEG -> 200
    jpg_buf = io.BytesIO()
    Image.new("RGB", (30, 30), (0, 0, 255)).save(jpg_buf, format="JPEG")
    jpg_bytes = jpg_buf.getvalue()

    resp_jpg = client.post(
        "/jobs",
        data={"gender": "women", "services": '["hairstyle"]', "consent": "true"},
        files={"front": ("valid.jpg", jpg_bytes, "image/jpeg")},
        headers=headers,
    )
    assert resp_jpg.status_code == 200
