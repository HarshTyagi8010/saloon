import asyncio
import base64
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import httpx
import pytest

from app.db import get_db, parse_id
from app.job_runner import FastAPIJobRunner
from app.providers.base import ProviderError
from app.providers.fallback import generate_with_fallback
from app.providers.gemini import GeminiProvider
from app.providers.openrouter import OpenRouterProvider
from app.providers.registry import get_configured_providers


class MockProvider:
    def __init__(self, name, data=None, fail=False):
        self.name = name
        self.data = data
        self.fail = fail

    async def generate(self, prompt, refs, size):
        if self.fail:
            raise RuntimeError("quota")
        return self.data


@pytest.mark.asyncio
async def test_fallback_moves_to_next_provider():
    first = MockProvider("gemini", fail=True)
    second = MockProvider("openrouter", data=b"image")
    name, data = await generate_with_fallback([(first.name, first), (second.name, second)], "prompt", [], "1024x1024")
    assert name == "openrouter"
    assert data == b"image"


@pytest.mark.asyncio
async def test_gemini_key_not_in_url_or_error(caplog):
    secret_key = "AIzaSySecretFakeApiKey12345"
    provider = GeminiProvider(api_key=secret_key)

    with patch("httpx.AsyncClient.post", side_effect=httpx.ConnectError("Failed to connect to http://url")):
        with pytest.raises(ProviderError) as exc_info:
            await provider.generate("test prompt", [])

        # Assert key and url are not in exception message
        err_msg = str(exc_info.value)
        assert secret_key not in err_msg
        assert "generativelanguage.googleapis.com" not in err_msg
        assert exc_info.value.provider == "gemini"
        assert exc_info.value.status_code == 500

        # Also test with fallback runner to check logs
        caplog.clear()
        with pytest.raises(RuntimeError) as run_err:
            await generate_with_fallback([("gemini", provider)], "prompt", [])
        assert secret_key not in caplog.text
        assert "generativelanguage.googleapis.com" not in caplog.text
        assert secret_key not in str(run_err.value)


@pytest.mark.asyncio
async def test_disabled_providers_skipped_in_fallback_chain(monkeypatch):
    db = get_db()

    monkeypatch.setattr("app.config.settings.image_provider_order", "gemini,openrouter,xai")
    monkeypatch.setattr("app.config.settings.image_provider", "gemini")
    monkeypatch.setattr("app.config.settings.image_provider_fallbacks", "openrouter,xai")
    monkeypatch.setattr("app.config.settings.gemini_api_key", "fake-key")
    monkeypatch.setattr("app.config.settings.openrouter_api_key", "fake-key")
    monkeypatch.setattr("app.config.settings.xai_api_key", "fake-key")

    for name in ["gemini", "openrouter", "xai"]:
        await db.provider_keys.update_one(
            {"provider": name},
            {"$set": {"provider": name, "label": name.capitalize(), "is_enabled": True}},
            upsert=True,
        )

    # Disable openrouter
    await db.provider_keys.update_one(
        {"provider": "openrouter"},
        {"$set": {"is_enabled": False}},
    )

    providers = await get_configured_providers(db=db)
    provider_names = [p[0] for p in providers]
    assert "openrouter" not in provider_names
    assert "gemini" in provider_names
    assert "xai" in provider_names

    # If all providers are disabled, raises error with code "NO_PROVIDER_ENABLED"
    for name in ["gemini", "openrouter", "xai", "mock"]:
        await db.provider_keys.update_one(
            {"provider": name},
            {"$set": {"provider": name, "label": name.capitalize(), "is_enabled": False}},
            upsert=True,
        )

    with pytest.raises(Exception) as exc_info:
        await get_configured_providers(db=db)
    assert getattr(exc_info.value, "code", "") == "NO_PROVIDER_ENABLED" or "NO_PROVIDER_ENABLED" in str(exc_info.value)

    # Re-enable gemini, openrouter, xai
    for name in ["gemini", "openrouter", "xai"]:
        await db.provider_keys.update_one(
            {"provider": name},
            {"$set": {"is_enabled": True}},
        )


@pytest.mark.asyncio
async def test_empty_gemini_key_skips_gemini_uses_openrouter(monkeypatch, caplog):
    db = get_db()
    monkeypatch.setattr("app.config.settings.image_provider_order", "gemini,openrouter")
    monkeypatch.setattr("app.config.settings.gemini_api_key", "")
    monkeypatch.setattr("app.config.settings.openrouter_api_key", "dummy-openrouter-key")

    for name in ["gemini", "openrouter"]:
        await db.provider_keys.update_one(
            {"provider": name},
            {"$set": {"provider": name, "is_enabled": True}},
            upsert=True,
        )

    caplog.clear()
    providers = await get_configured_providers(db=db)
    assert len(providers) == 1
    assert providers[0][0] == "openrouter"
    assert "skipped: not configured: gemini" in caplog.text


@pytest.mark.asyncio
async def test_empty_openrouter_key_skips_openrouter(monkeypatch, caplog):
    db = get_db()
    monkeypatch.setattr("app.config.settings.image_provider_order", "gemini,openrouter")
    monkeypatch.setattr("app.config.settings.gemini_api_key", "dummy-gemini-key")
    monkeypatch.setattr("app.config.settings.openrouter_api_key", "")

    for name in ["gemini", "openrouter"]:
        await db.provider_keys.update_one(
            {"provider": name},
            {"$set": {"provider": name, "is_enabled": True}},
            upsert=True,
        )

    caplog.clear()
    providers = await get_configured_providers(db=db)
    assert len(providers) == 1
    assert providers[0][0] == "gemini"
    assert "skipped: not configured: openrouter" in caplog.text


@pytest.mark.asyncio
async def test_both_keys_empty_fails_with_no_provider_configured(monkeypatch, caplog):
    db = get_db()
    monkeypatch.setattr("app.config.settings.image_provider_order", "gemini,openrouter")
    monkeypatch.setattr("app.config.settings.gemini_api_key", "")
    monkeypatch.setattr("app.config.settings.openrouter_api_key", "")

    for name in ["gemini", "openrouter"]:
        await db.provider_keys.update_one(
            {"provider": name},
            {"$set": {"provider": name, "is_enabled": True}},
            upsert=True,
        )

    caplog.clear()
    with pytest.raises(Exception) as exc_info:
        await get_configured_providers(db=db)
    assert getattr(exc_info.value, "code", "") == "NO_PROVIDER_CONFIGURED"

    # Also test job runner marks job and generation failed with NO_PROVIDER_CONFIGURED
    now = datetime.now(timezone.utc)
    user_res = await db.users.insert_one({"name": "NoKey User", "email": "nokey@glow.local", "password_hash": "x", "created_at": now})
    user_id = str(user_res.inserted_id)

    job_res = await db.jobs.insert_one({"user_id": user_id, "gender": "women", "services": ["hairstyle"], "consent_at": now, "status": "queued", "created_at": now})
    job_id = str(job_res.inserted_id)

    gen_res = await db.generations.insert_one({"job_id": job_id, "service": "hairstyle", "prompt_text": "sample", "status": "queued", "created_at": now})
    gen_id = str(gen_res.inserted_id)

    runner = FastAPIJobRunner(background_tasks=None)
    await runner.run_job(job_id)

    updated_job = await db.jobs.find_one({"_id": parse_id(job_id)})
    assert updated_job["status"] == "failed"

    updated_gen = await db.generations.find_one({"_id": parse_id(gen_id)})
    assert updated_gen["status"] == "failed"
    assert "NO_PROVIDER_CONFIGURED" in updated_gen["error"]


@pytest.mark.asyncio
async def test_provider_keys_sent_in_headers_not_in_urls_or_logs(monkeypatch, caplog):
    gemini_key = "AIzaSyDummyGeminiKey99999"
    openrouter_key = "sk-or-v1-DummyOpenRouterKey88888"

    monkeypatch.setattr("app.config.settings.gemini_api_key", gemini_key)
    monkeypatch.setattr("app.config.settings.openrouter_api_key", openrouter_key)

    gem_provider = GeminiProvider(api_key=gemini_key)
    open_provider = OpenRouterProvider(api_key=openrouter_key)

    # 1. Verify empty key raises ProviderError NOT_CONFIGURED without calling network
    empty_gem = GeminiProvider(api_key="")
    with pytest.raises(ProviderError) as exc_gem:
        await empty_gem.generate("prompt", [])
    assert exc_gem.value.code == "NOT_CONFIGURED"
    assert exc_gem.value.provider == "gemini"

    empty_open = OpenRouterProvider(api_key="")
    with pytest.raises(ProviderError) as exc_open:
        await empty_open.generate("prompt", [])
    assert exc_open.value.code == "NOT_CONFIGURED"
    assert exc_open.value.provider == "openrouter"

    # 2. Test Gemini sends key in x-goog-api-key header only
    caplog.clear()
    recorded_gemini_request = {}

    async def mock_gemini_post(url, headers=None, json=None, **kwargs):
        recorded_gemini_request["url"] = str(url)
        recorded_gemini_request["headers"] = dict(headers or {})
        return httpx.Response(
            status_code=200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": "image/jpeg",
                                        "data": base64.b64encode(b"fake_gemini_image").decode("utf-8"),
                                    }
                                }
                            ]
                        }
                    }
                ]
            },
        )

    with patch("httpx.AsyncClient.post", side_effect=mock_gemini_post):
        result_gem = await gem_provider.generate("test prompt", [b"fake_ref"])
        assert result_gem == b"fake_gemini_image"
        assert recorded_gemini_request["headers"].get("x-goog-api-key") == gemini_key
        assert gemini_key not in recorded_gemini_request["url"]
        assert gemini_key not in caplog.text

    # 3. Test OpenRouter sends key in Authorization Bearer header only
    caplog.clear()
    recorded_openrouter_request = {}

    async def mock_openrouter_post(url, headers=None, json=None, **kwargs):
        recorded_openrouter_request["url"] = str(url)
        recorded_openrouter_request["headers"] = dict(headers or {})
        return httpx.Response(
            status_code=200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "data:image/jpeg;base64," + base64.b64encode(b"fake_openrouter_image").decode("utf-8")
                        }
                    }
                ]
            },
        )

    with patch("httpx.AsyncClient.post", side_effect=mock_openrouter_post):
        result_open = await open_provider.generate("test prompt", [b"fake_ref"])
        assert result_open == b"fake_openrouter_image"
        assert recorded_openrouter_request["headers"].get("Authorization") == f"Bearer {openrouter_key}"
        assert openrouter_key not in recorded_openrouter_request["url"]
        assert openrouter_key not in caplog.text


@pytest.mark.asyncio
async def test_gemini_429_quota_exceeded_clean_customer_response(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    db = get_db()
    now = datetime.now(timezone.utc)

    # Customer user
    cust_res = await db.users.insert_one({
        "name": "Quota Customer",
        "email": "quotacust@glow.local",
        "password_hash": "$2b$12$e80yq7hFvU56B3h6h7L2veTzCj1sZ872h1pLqK8w7tW0s5Z6Y8.",
        "role": "customer",
        "is_active": True,
        "created_at": now,
    })
    cust_id = str(cust_res.inserted_id)

    # Admin user
    adm_res = await db.users.find_one({"email": "testadmin@glow.local"})
    if not adm_res:
        adm_insert = await db.users.insert_one({
            "name": "Test Admin",
            "email": "testadmin@glow.local",
            "role": "admin",
            "is_active": True,
            "created_at": now,
        })
        admin_id = str(adm_insert.inserted_id)
    else:
        admin_id = str(adm_res["_id"])

    from app.auth import create_token
    cust_token = create_token(cust_id)
    admin_token = create_token(admin_id)

    monkeypatch.setattr("app.config.settings.image_provider_order", "gemini")
    monkeypatch.setattr("app.config.settings.gemini_api_key", "dummy-gemini-key")
    await db.provider_keys.update_one({"provider": "gemini"}, {"$set": {"is_enabled": True}}, upsert=True)
    await db.provider_keys.update_one({"provider": "openrouter"}, {"$set": {"is_enabled": False}}, upsert=True)
    await db.provider_keys.update_one({"provider": "xai"}, {"$set": {"is_enabled": False}}, upsert=True)

    job_res = await db.jobs.insert_one({
        "user_id": cust_id,
        "gender": "women",
        "services": ["hairstyle"],
        "consent_at": now,
        "status": "queued",
        "created_at": now,
    })
    job_id = str(job_res.inserted_id)

    gen_res = await db.generations.insert_one({
        "job_id": job_id,
        "service": "hairstyle",
        "prompt_text": "Sensitive custom hair prompt",
        "status": "queued",
        "created_at": now,
    })
    gen_id = str(gen_res.inserted_id)

    # Mock Gemini 429 Resource Exhausted
    async def mock_gemini_429(*args, **kwargs):
        return httpx.Response(
            status_code=429,
            json={"error": {"code": 429, "message": "Resource has been exhausted", "status": "RESOURCE_EXHAUSTED"}},
        )

    with patch("httpx.AsyncClient.post", side_effect=mock_gemini_429):
        runner = FastAPIJobRunner(background_tasks=None)
        await runner.run_job(job_id)

    # 1. Customer GET /jobs/{id}
    cust_headers = {"Authorization": f"Bearer {cust_token}"}
    resp_job = client.get(f"/jobs/{job_id}", headers=cust_headers)
    assert resp_job.status_code == 200
    job_json_str = resp_job.text.lower()
    job_data = resp_job.json()
    assert job_data["status"] == "failed"
    assert job_data["generations"][0]["error_code"] == "QUOTA_EXCEEDED"
    assert job_data["generations"][0]["message"] == "Your daily quota limit has been reached. Please try again later."

    # 2. Customer GET /jobs/{id}/results
    resp_res = client.get(f"/jobs/{job_id}/results", headers=cust_headers)
    assert resp_res.status_code == 200
    results_json_str = resp_res.text.lower()
    res_data = resp_res.json()
    assert len(res_data) == 1
    assert res_data[0]["status"] == "failed"
    assert res_data[0]["error_code"] == "QUOTA_EXCEEDED"
    assert res_data[0]["message"] == "Your daily quota limit has been reached. Please try again later."
    assert res_data[0]["image_data"] is None

    # Forbidden strings check on both customer endpoints
    for forbidden in ["gemini", "openrouter", "mock", "402", "429", "prompt_text", "resource_exhausted"]:
        assert forbidden not in job_json_str, f"Forbidden '{forbidden}' leaked in GET /jobs/{{id}}"
        assert forbidden not in results_json_str, f"Forbidden '{forbidden}' leaked in GET /jobs/{{id}}/results"

    # 3. Admin GET /admin/jobs retains audit info
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    admin_resp = client.get("/admin/jobs", headers=admin_headers)
    assert admin_resp.status_code == 200
    admin_jobs = admin_resp.json()
    target_job = next(j for j in admin_jobs if j["id"] == job_id)
    target_gen = target_job["generations"][0]
    assert target_gen["provider"] == "gemini"
    assert target_gen["prompt"] == "Sensitive custom hair prompt"
    assert "resource_exhausted" in target_gen["error"].lower() or "429" in target_gen["error"] or "quota" in target_gen["error"].lower()


@pytest.mark.asyncio
async def test_openrouter_402_clean_customer_response(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    db = get_db()
    now = datetime.now(timezone.utc)

    cust_res = await db.users.insert_one({
        "name": "Customer 402",
        "email": "cust402@glow.local",
        "password_hash": "x",
        "role": "customer",
        "is_active": True,
        "created_at": now,
    })
    cust_id = str(cust_res.inserted_id)

    from app.auth import create_token
    cust_token = create_token(cust_id)

    monkeypatch.setattr("app.config.settings.image_provider_order", "openrouter")
    monkeypatch.setattr("app.config.settings.openrouter_api_key", "dummy-openrouter-key")
    await db.provider_keys.update_one({"provider": "openrouter"}, {"$set": {"is_enabled": True}}, upsert=True)
    await db.provider_keys.update_one({"provider": "gemini"}, {"$set": {"is_enabled": False}}, upsert=True)
    await db.provider_keys.update_one({"provider": "xai"}, {"$set": {"is_enabled": False}}, upsert=True)

    job_res = await db.jobs.insert_one({
        "user_id": cust_id,
        "gender": "men",
        "services": ["beard"],
        "consent_at": now,
        "status": "queued",
        "created_at": now,
    })
    job_id = str(job_res.inserted_id)

    await db.generations.insert_one({
        "job_id": job_id,
        "service": "beard",
        "prompt_text": "Sensitive beard styling prompt",
        "status": "queued",
        "created_at": now,
    })

    # Mock OpenRouter 402 Payment Required
    async def mock_openrouter_402(*args, **kwargs):
        return httpx.Response(
            status_code=402,
            json={"error": {"code": 402, "message": "This request requires at least $1.00 in balance"}},
        )

    with patch("httpx.AsyncClient.post", side_effect=mock_openrouter_402):
        runner = FastAPIJobRunner(background_tasks=None)
        await runner.run_job(job_id)

    cust_headers = {"Authorization": f"Bearer {cust_token}"}
    resp_res = client.get(f"/jobs/{job_id}/results", headers=cust_headers)
    assert resp_res.status_code == 200
    res_str = resp_res.text.lower()
    res_data = resp_res.json()
    assert res_data[0]["status"] == "failed"
    assert res_data[0]["error_code"] == "QUOTA_EXCEEDED"
    assert res_data[0]["message"] == "Your daily quota limit has been reached. Please try again later."
    assert res_data[0]["image_data"] is None

    for forbidden in ["gemini", "openrouter", "mock", "402", "429", "prompt_text", "balance"]:
        assert forbidden not in res_str


@pytest.mark.asyncio
async def test_gemini_500_plus_openrouter_402_results_in_generation_failed(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    db = get_db()
    now = datetime.now(timezone.utc)

    cust_res = await db.users.insert_one({
        "name": "Customer 500+402",
        "email": "cust500402@glow.local",
        "password_hash": "x",
        "role": "customer",
        "is_active": True,
        "created_at": now,
    })
    cust_id = str(cust_res.inserted_id)

    from app.auth import create_token
    cust_token = create_token(cust_id)

    monkeypatch.setattr("app.config.settings.image_provider_order", "gemini,openrouter")
    monkeypatch.setattr("app.config.settings.gemini_api_key", "dummy-gemini-key")
    monkeypatch.setattr("app.config.settings.openrouter_api_key", "dummy-openrouter-key")
    await db.provider_keys.update_one({"provider": "gemini"}, {"$set": {"is_enabled": True}}, upsert=True)
    await db.provider_keys.update_one({"provider": "openrouter"}, {"$set": {"is_enabled": True}}, upsert=True)
    await db.provider_keys.update_one({"provider": "xai"}, {"$set": {"is_enabled": False}}, upsert=True)

    job_res = await db.jobs.insert_one({
        "user_id": cust_id,
        "gender": "both",
        "services": ["glow"],
        "consent_at": now,
        "status": "queued",
        "created_at": now,
    })
    job_id = str(job_res.inserted_id)

    await db.generations.insert_one({
        "job_id": job_id,
        "service": "glow",
        "prompt_text": "Sensitive skin glow prompt",
        "status": "queued",
        "created_at": now,
    })

    # Gemini fails with 500, OpenRouter fails with 402
    async def mock_multipost(url, *args, **kwargs):
        url_str = str(url)
        if "generativelanguage" in url_str:
            return httpx.Response(status_code=500, json={"error": "Internal Server Error"})
        return httpx.Response(status_code=402, json={"error": {"code": 402, "message": "Insufficient credits"}})

    with patch("httpx.AsyncClient.post", side_effect=mock_multipost):
        runner = FastAPIJobRunner(background_tasks=None)
        await runner.run_job(job_id)

    cust_headers = {"Authorization": f"Bearer {cust_token}"}
    resp_res = client.get(f"/jobs/{job_id}/results", headers=cust_headers)
    assert resp_res.status_code == 200
    res_str = resp_res.text.lower()
    res_data = resp_res.json()
    assert res_data[0]["status"] == "failed"
    assert res_data[0]["error_code"] == "GENERATION_FAILED"
    assert res_data[0]["message"] == "Something went wrong. Please try again."
    assert res_data[0]["image_data"] is None

    for forbidden in ["gemini", "openrouter", "mock", "402", "429", "500", "prompt_text"]:
        assert forbidden not in res_str

