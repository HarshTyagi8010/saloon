import asyncio
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from pymongo.errors import DuplicateKeyError

from app.db import get_db
from app.main import app

client = TestClient(app)


@pytest.mark.asyncio
async def test_mongo_collections_and_indexes():
    db = get_db()
    now = datetime.now(timezone.utc)

    # 1. Test unique index on users.email
    await db.users.insert_one({"name": "User 1", "email": "unique_test@glow.local", "created_at": now})

    with pytest.raises(DuplicateKeyError):
        await db.users.insert_one({"name": "User 2", "email": "unique_test@glow.local", "created_at": now})

    # 2. Test inserting into all collections
    user_res = await db.users.find_one({"email": "unique_test@glow.local"})
    user_id = str(user_res["_id"])

    cust_res = await db.customers.insert_one({"user_id": user_id, "phone": "123", "notes": "test", "created_at": now})
    assert cust_res.inserted_id

    lead_res = await db.leads.insert_one({"name": "Lead", "email": "lead@test.com", "status": "new", "created_at": now})
    assert lead_res.inserted_id

    plan_res = await db.plans.insert_one({"name": "Pro", "monthly_quota": 100, "price": 49.0})
    assert plan_res.inserted_id

    pkey_res = await db.provider_keys.insert_one({"provider": "test_p", "label": "Test", "is_enabled": True})
    assert pkey_res.inserted_id

    job_res = await db.jobs.insert_one({"user_id": user_id, "gender": "women", "services": ["hairstyle"], "consent_at": now, "status": "queued", "created_at": now})
    job_id = str(job_res.inserted_id)

    gen_res = await db.generations.insert_one({"job_id": job_id, "service": "hairstyle", "prompt_text": "text", "status": "queued", "created_at": now})
    assert gen_res.inserted_id

    usage_res = await db.usage_logs.insert_one({"user_id": user_id, "job_id": job_id, "provider": "mock", "units": 1.0, "cost_estimate": 0.04, "created_at": now})
    assert usage_res.inserted_id


@pytest.mark.asyncio
async def test_cloudinary_sample_assets_and_endpoint():
    db = get_db()
    now = datetime.now(timezone.utc)

    # Insert sample asset
    await db.sample_assets.insert_one({
        "public_id": "glow_samples/sample_test_fade",
        "url": "https://res.cloudinary.com/demo/image/upload/sample_fade.jpg",
        "service": "hairstyle",
        "gender": "men",
        "label": "Textured Fade (Men)",
        "created_at": now,
    })

    await db.sample_assets.insert_one({
        "public_id": "glow_samples/sample_test_beard",
        "url": "https://res.cloudinary.com/demo/image/upload/sample_beard.jpg",
        "service": "beard",
        "gender": "men",
        "label": "Clean Stubble (Men)",
        "created_at": now,
    })

    # Test GET /samples with service filter
    resp_hair = client.get("/samples?service=hairstyle")
    assert resp_hair.status_code == 200
    items = resp_hair.json()
    assert any(i["public_id"] == "glow_samples/sample_test_fade" for i in items)
    assert not any(i["service"] == "beard" for i in items)

    # Test GET /samples all
    resp_all = client.get("/samples")
    assert resp_all.status_code == 200
    all_items = resp_all.json()
    assert len(all_items) >= 2


def test_cloudinary_seeding_script_uses_mock(monkeypatch):
    import cloudinary.uploader
    from seed_cloudinary_samples import seed_samples

    # Ensure environment variables are set for the seed script
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "mock_cloud")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "mock_key")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "mock_secret")

    # Run seed_samples
    asyncio.run(seed_samples())

    # Verify upload was called
    assert cloudinary.uploader.upload.called
