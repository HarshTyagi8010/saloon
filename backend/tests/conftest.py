import asyncio
from datetime import datetime, timezone
from unittest.mock import MagicMock
import mongomock_motor
import pytest
import cloudinary
import cloudinary.uploader

from app.auth import hash_password
from app.db import init_db_indexes, set_db


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(autouse=True)
def mock_db_and_cloudinary(monkeypatch):
    mock_client = mongomock_motor.AsyncMongoMockClient()
    mock_db = mock_client["glow_test"]
    set_db(mock_db)

    from app.main import app
    from app.db import get_db
    app.dependency_overrides[get_db] = lambda: mock_db

    # Mock cloudinary.uploader.upload so no test calls real Cloudinary API
    mock_upload = MagicMock(return_value={
        "public_id": "glow_samples/sample_test_123",
        "secure_url": "https://res.cloudinary.com/demo/image/upload/sample.jpg",
    })
    monkeypatch.setattr(cloudinary.uploader, "upload", mock_upload)

    # Initialize indexes
    asyncio.run(init_db_indexes(mock_db))

    # Pre-seed test admin and providers
    async def seed_defaults():
        now = datetime.now(timezone.utc)
        await mock_db.users.update_one(
            {"email": "testadmin@glow.local"},
            {
                "$set": {
                    "name": "Test Admin",
                    "email": "testadmin@glow.local",
                    "password_hash": hash_password("adminpass"),
                    "role": "admin",
                    "is_active": True,
                    "created_at": now,
                }
            },
            upsert=True,
        )
        for p in ["gemini", "openrouter", "xai"]:
            await mock_db.provider_keys.update_one(
                {"provider": p},
                {"$set": {"provider": p, "label": p.capitalize(), "is_enabled": True, "last_checked_at": now}},
                upsert=True,
            )

    asyncio.run(seed_defaults())
    yield mock_db
