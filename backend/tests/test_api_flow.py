import asyncio
from datetime import datetime, timezone
import io
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.auth import hash_password
from app.db import get_db
from app.main import app

client = TestClient(app)


def test_auth_register_and_login():
    email = "testcustomer_api@example.com"
    # Register
    reg_resp = client.post("/auth/register", json={"name": "New Customer", "email": email, "password": "securepassword"})
    assert reg_resp.status_code in (200, 409)

    # Login
    login_resp = client.post("/auth/login", json={"email": email, "password": "securepassword"})
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    assert token

    # Me
    me_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == email


def test_create_and_fetch_job():
    login_resp = client.post("/auth/login", json={"email": "testadmin@glow.local", "password": "adminpass"})
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    img_buf = io.BytesIO()
    Image.new("RGB", (100, 100), (220, 180, 160)).save(img_buf, format="JPEG")
    img_bytes = img_buf.getvalue()

    resp = client.post(
        "/jobs",
        headers={"Authorization": f"Bearer {token}"},
        data={
            "gender": "women",
            "services": '["hairstyle", "lipstick shade"]',
            "options": '{"haircut_style": "soft bob", "lipstick_shade": "Berry"}',
            "consent": "true",
        },
        files={
            "front": ("front.jpg", img_bytes, "image/jpeg"),
        },
    )
    assert resp.status_code == 200
    job_data = resp.json()
    job_id = job_data["id"]

    # Fetch job
    get_resp = client.get(f"/jobs/{job_id}", headers={"Authorization": f"Bearer {token}"})
    assert get_resp.status_code == 200
    assert len(get_resp.json()["generations"]) == 2


def test_missing_front_photo_error_shape():
    login_resp = client.post("/auth/login", json={"email": "testadmin@glow.local", "password": "adminpass"})
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    resp = client.post(
        "/jobs",
        headers={"Authorization": f"Bearer {token}"},
        data={
            "gender": "women",
            "services": '["hairstyle"]',
            "consent": "true",
        },
    )
    assert resp.status_code == 422
    assert resp.json() == {"code": "FRONT_PHOTO_REQUIRED", "message": "Please add a front photo to continue."}


def test_admin_stats_and_leads():
    login_resp = client.post("/auth/login", json={"email": "testadmin@glow.local", "password": "adminpass"})
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    # Stats
    stats_resp = client.get("/admin/stats", headers={"Authorization": f"Bearer {token}"})
    assert stats_resp.status_code == 200
    data = stats_resp.json()
    assert "jobs_today" in data
    assert "success_rate" in data

    # Leads list
    leads_resp = client.get("/admin/leads", headers={"Authorization": f"Bearer {token}"})
    assert leads_resp.status_code == 200


def test_output_files_route_removed():
    login_resp = client.post("/auth/login", json={"email": "testadmin@glow.local", "password": "adminpass"})
    token = login_resp.json()["access_token"]

    # /outputs/{filename} is removed -> returns 404
    resp_no_token = client.get("/outputs/test.jpg")
    assert resp_no_token.status_code == 404

    resp_with_token = client.get("/outputs/test.jpg", headers={"Authorization": f"Bearer {token}"})
    assert resp_with_token.status_code == 404


def test_staff_cannot_manage_users_or_providers():
    db = get_db()

    async def setup_staff():
        now = datetime.now(timezone.utc)
        staff_doc = {
            "name": "Test Staff",
            "email": "teststaff@glow.local",
            "password_hash": hash_password("staffpass"),
            "role": "staff",
            "is_active": True,
            "created_at": now,
        }
        await db.users.update_one({"email": "teststaff@glow.local"}, {"$set": staff_doc}, upsert=True)
        pkey = await db.provider_keys.find_one({"provider": "gemini"})
        return str(pkey["_id"])

    provider_id = asyncio.run(setup_staff())

    staff_token = client.post("/auth/login", json={"email": "teststaff@glow.local", "password": "staffpass"}).json()["access_token"]
    admin_token = client.post("/auth/login", json={"email": "testadmin@glow.local", "password": "adminpass"}).json()["access_token"]

    # 1. Staff token on /admin/users -> 403
    resp_staff_users = client.get("/admin/users", headers={"Authorization": f"Bearer {staff_token}"})
    assert resp_staff_users.status_code == 403

    # 2. Staff token on PATCH/PUT /admin/providers/{id} -> 403
    resp_staff_patch = client.patch(f"/admin/providers/{provider_id}", json={"is_enabled": False}, headers={"Authorization": f"Bearer {staff_token}"})
    assert resp_staff_patch.status_code == 403
    resp_staff_put = client.put(f"/admin/providers/{provider_id}", json={"is_enabled": False}, headers={"Authorization": f"Bearer {staff_token}"})
    assert resp_staff_put.status_code == 403

    # 3. Staff token on GET /admin/leads -> 200
    resp_staff_leads = client.get("/admin/leads", headers={"Authorization": f"Bearer {staff_token}"})
    assert resp_staff_leads.status_code == 200

    # 4. Admin token can access users and update providers
    resp_admin_users = client.get("/admin/users", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp_admin_users.status_code == 200

    resp_admin_patch = client.patch(f"/admin/providers/{provider_id}", json={"is_enabled": True}, headers={"Authorization": f"Bearer {admin_token}"})
    assert resp_admin_patch.status_code == 200
