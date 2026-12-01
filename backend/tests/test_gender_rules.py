import io
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.db import get_db
from app.main import app

client = TestClient(app)


def make_dummy_image():
    buf = io.BytesIO()
    Image.new("RGB", (60, 60), (210, 150, 120)).save(buf, format="JPEG")
    return buf.getvalue()


def test_gender_service_rules_rejection():
    login_resp = client.post("/auth/login", json={"email": "testadmin@glow.local", "password": "adminpass"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    img = make_dummy_image()

    # 1. men + face glow -> 422 SERVICE_NOT_ALLOWED
    resp_men_glow = client.post(
        "/jobs",
        headers=headers,
        data={"gender": "men", "services": '["face glow"]', "consent": "true"},
        files={"front": ("front.jpg", img, "image/jpeg")},
    )
    assert resp_men_glow.status_code == 422
    assert resp_men_glow.json()["code"] == "SERVICE_NOT_ALLOWED"

    # 2. women + beard -> 422 SERVICE_NOT_ALLOWED
    resp_women_beard = client.post(
        "/jobs",
        headers=headers,
        data={"gender": "women", "services": '["beard"]', "consent": "true"},
        files={"front": ("front.jpg", img, "image/jpeg")},
    )
    assert resp_women_beard.status_code == 422
    assert resp_women_beard.json()["code"] == "SERVICE_NOT_ALLOWED"


def test_gender_service_rules_acceptance():
    login_resp = client.post("/auth/login", json={"email": "testadmin@glow.local", "password": "adminpass"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    img = make_dummy_image()

    # 3. men + beard + hairstyle + tailored clothes -> 3 Generation rows
    resp_men_allowed = client.post(
        "/jobs",
        headers=headers,
        data={"gender": "men", "services": '["beard", "hairstyle", "tailored clothes"]', "consent": "true"},
        files={"front": ("front.jpg", img, "image/jpeg")},
    )
    assert resp_men_allowed.status_code == 200
    job_id_men = resp_men_allowed.json()["id"]

    get_men = client.get(f"/jobs/{job_id_men}", headers=headers)
    assert get_men.status_code == 200
    assert len(get_men.json()["generations"]) == 3

    # 4. women + all six services except beard -> 6 Generation rows
    women_services = ["hairstyle", "face glow", "lipstick shade", "makeup", "eyebrow shade", "tailored clothes"]
    import json
    resp_women_allowed = client.post(
        "/jobs",
        headers=headers,
        data={"gender": "women", "services": json.dumps(women_services), "consent": "true"},
        files={"front": ("front.jpg", img, "image/jpeg")},
    )
    assert resp_women_allowed.status_code == 200
    job_id_women = resp_women_allowed.json()["id"]

    get_women = client.get(f"/jobs/{job_id_women}", headers=headers)
    assert get_women.status_code == 200
    assert len(get_women.json()["generations"]) == 6


def test_get_services_by_gender():
    # 5. GET /services?gender=men returns exactly 3 services
    resp_men = client.get("/services?gender=men")
    assert resp_men.status_code == 200
    services_men = resp_men.json()
    assert len(services_men) == 3
    men_ids = {s["id"] for s in services_men}
    assert men_ids == {"beard", "hairstyle", "tailored clothes"}

    # Women returns 6 services
    resp_women = client.get("/services?gender=women")
    assert resp_women.status_code == 200
    services_women = resp_women.json()
    assert len(services_women) == 6
    women_ids = {s["id"] for s in services_women}
    assert "beard" not in women_ids

    # Everyone returns union (all 7 services)
    resp_both = client.get("/services?gender=both")
    assert resp_both.status_code == 200
    assert len(resp_both.json()) == 7
