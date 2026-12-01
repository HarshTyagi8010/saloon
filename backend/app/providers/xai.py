import httpx
from .base import ProviderError, QuotaExhaustedError


class XAIProvider:
    name = "xai"

    def __init__(self, api_key: str, model: str = "grok-2-image"):
        self.api_key = api_key
        self.model = model

    async def generate(self, prompt: str, reference_images: list[bytes], size: str = "1024x1024") -> bytes:
        if not self.api_key:
            raise ProviderError("xai", "NOT_CONFIGURED")
        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post(
                "https://api.x.ai/v1/images/generations",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": self.model, "prompt": prompt, "n": 1},
            )
        resp_text_lower = response.text.lower()
        if (
            response.status_code in (429, 402)
            or "resource_exhausted" in resp_text_lower
            or "quota" in resp_text_lower
            or "credits" in resp_text_lower
        ):
            raise QuotaExhaustedError("xai", f"Status {response.status_code}: {response.text}")

        if response.status_code >= 400:
            raise ProviderError("xai", response.status_code) from None

        data = response.json()
        items = data.get("data", [])
        if not items or "url" not in items[0]:
            raise ProviderError("xai", 500)
        url = items[0]["url"]
        async with httpx.AsyncClient(timeout=90.0) as client:
            image_resp = await client.get(url)
        image_resp.raise_for_status()
        return image_resp.content
