import asyncio
import base64
from datetime import datetime, timezone
import io
from pathlib import Path
from bson import ObjectId
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.auth import hash_password
from app.config import settings
from app.db import get_db
from app.main import app
from app.memory_store import ephemeral_store

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_user():
    db = get_db()

    async def add_user():
        await db.users.update_one(
            {"email": "ephemeral_user@glow.local"},
            {
                "$set": {
                    "name": "Ephemeral User",
                    "email": "ephemeral_user@glow.local",
                    "password_hash": hash_password("userpass"),
                    "role": "customer",
                    "is_active": True,
                    "created_at": datetime.now(timezone.utc),
                }
            },
            upsert=True,
        )

    asyncio.run(add_user())


def test_upload_and_generation_never_writes_to_disk():
    login_resp = client.post("/auth/login", json={"email": "ephemeral_user@glow.local", "password": "userpass"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    upload_path = Path(settings.upload_dir)
    upload_path.mkdir(parents=True, exist_ok=True)
    out_path = upload_path / "outputs"
    out_path.mkdir(parents=True, exist_ok=True)

    files_before = set(upload_path.rglob("*"))

    buf = io.BytesIO()
    Image.new("RGB", (60, 60), (200, 100, 50)).save(buf, format="JPEG")
    img_bytes = buf.getvalue()

    post_resp = client.post(
        "/jobs",
        headers=headers,
        data={"gender": "women", "services": '["hairstyle"]', "consent": "true"},
        files={"front": ("front.jpg", img_bytes, "image/jpeg")},
    )
    assert post_resp.status_code == 200

    files_after = set(upload_path.rglob("*"))
    new_files = files_after - files_before
    assert len(new_files) == 0, f"Expected 0 new files on disk, found: {new_files}"


def test_results_endpoint_returns_bytes_once_and_second_call_returns_410():
    login_resp = client.post("/auth/login", json={"email": "ephemeral_user@glow.local", "password": "userpass"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    db = get_db()

    async def create_job_in_mongo():
        user = await db.users.find_one({"email": "ephemeral_user@glow.local"})
        now = datetime.now(timezone.utc)
        j_res = await db.jobs.insert_one({
            "user_id": str(user["_id"]),
            "gender": "women",
            "services": ["hairstyle"],
            "consent_at": now,
            "status": "done",
            "created_at": now,
        })
        jid = str(j_res.inserted_id)
        g_res = await db.generations.insert_one({
            "job_id": jid,
            "service": "hairstyle",
            "prompt_text": "test prompt",
            "provider": "mock",
            "status": "done",
            "error": "",
            "created_at": now,
        })
        gid = str(g_res.inserted_id)
        return jid, gid

    job_id, gen_id = asyncio.run(create_job_in_mongo())

    fake_img = b"\xff\xd8\xff\xe0mock_image_bytes"
    ephemeral_store.store_result(job_id, gen_id, fake_img)

    # 1. First call: returns 200 with base64 data
    resp1 = client.get(f"/jobs/{job_id}/results", headers=headers)
    assert resp1.status_code == 200
    data = resp1.json()
    assert len(data) == 1
    assert "data:image/jpeg;base64," in data[0]["image_data"]
    assert base64.b64decode(data[0]["image_base64"]) == fake_img

    # 2. Second call: returns 410 Gone
    resp2 = client.get(f"/jobs/{job_id}/results", headers=headers)
    assert resp2.status_code == 410
    assert resp2.json()["code"] == "RESULTS_EXPIRED"


def test_results_after_ttl_expiry_returns_410():
    login_resp = client.post("/auth/login", json={"email": "ephemeral_user@glow.local", "password": "userpass"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    db = get_db()

    async def create_job_in_mongo():
        user = await db.users.find_one({"email": "ephemeral_user@glow.local"})
        now = datetime.now(timezone.utc)
        j_res = await db.jobs.insert_one({
            "user_id": str(user["_id"]),
            "gender": "women",
            "services": ["hairstyle"],
            "consent_at": now,
            "status": "done",
            "created_at": now,
        })
        jid = str(j_res.inserted_id)
        g_res = await db.generations.insert_one({
            "job_id": jid,
            "service": "hairstyle",
            "prompt_text": "test prompt",
            "provider": "mock",
            "status": "done",
            "error": "",
            "created_at": now,
        })
        gid = str(g_res.inserted_id)
        return jid, gid

    job_id, gen_id = asyncio.run(create_job_in_mongo())

    fake_img = b"\xff\xd8\xff\xe0mock_image_bytes"
    ephemeral_store.store_result(job_id, gen_id, fake_img)

    # Simulate TTL expiry
    jid = str(job_id)
    if jid in ephemeral_store._jobs:
        ephemeral_store._jobs[jid]["created_at"] = 0

    resp = client.get(f"/jobs/{job_id}/results", headers=headers)
    assert resp.status_code == 410
    assert resp.json()["code"] == "RESULTS_EXPIRED"


def test_outputs_and_retention_routes_removed():
    login_resp = client.post("/auth/login", json={"email": "ephemeral_user@glow.local", "password": "userpass"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    resp_out = client.get("/outputs/test.jpg", headers=headers)
    assert resp_out.status_code == 404

    resp_clean = client.post("/admin/retention/cleanup", headers=headers)
    assert resp_clean.status_code == 404
