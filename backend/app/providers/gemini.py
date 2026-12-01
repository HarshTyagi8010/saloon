import base64
import logging
from typing import Optional
import httpx
from ..config import settings
from .base import ProviderError, QuotaExhaustedError

logger = logging.getLogger("glow.providers.gemini")


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        self.api_key = api_key if api_key is not None else settings.gemini_api_key
        self.model = model or settings.gemini_image_model or "gemini-2.5-flash-image"

    async def generate(self, prompt: str, reference_images: list[bytes], size: str = "1024x1024") -> bytes:
        if not self.api_key or not self.api_key.strip():
            raise ProviderError("gemini", "NOT_CONFIGURED")

        parts: list[dict] = [{"text": prompt}]
        for image in reference_images:
            parts.append({
                "inlineData": {
                    "mimeType": "image/jpeg",
                    "data": base64.b64encode(image).decode("utf-8"),
                }
            })

        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
        }
        headers = {"x-goog-api-key": self.api_key}
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"

        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                response = await client.post(
                    url,
                    headers=headers,
                    json=payload,
                )
        except Exception as exc:
            # Mask URL and secret from exception text
            raise ProviderError("gemini", 500) from None

        resp_text_lower = response.text.lower()
        if (
            response.status_code in (429, 402)
            or "resource_exhausted" in resp_text_lower
            or "quota" in resp_text_lower
            or "credits" in resp_text_lower
        ):
            raise QuotaExhaustedError("gemini", f"Status {response.status_code}: {response.text}")

        if response.status_code >= 400:
            raise ProviderError("gemini", response.status_code) from None

        try:
            data = response.json()
            candidates = data.get("candidates", [])
            for candidate in candidates:
                for part in candidate.get("content", {}).get("parts", []):
                    if "inlineData" in part:
                        return base64.b64decode(part["inlineData"]["data"])
        except Exception:
            raise ProviderError("gemini", 500) from None

        raise ProviderError("gemini", 500) from None
