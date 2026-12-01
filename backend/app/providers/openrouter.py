import base64
import logging
from typing import Optional
import httpx
from ..config import settings
from .base import ProviderError, QuotaExhaustedError

logger = logging.getLogger("glow.providers.openrouter")


class OpenRouterProvider:
    name = "openrouter"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.api_key = api_key if api_key is not None else settings.openrouter_api_key
        self.model = model or settings.openrouter_image_model or "google/gemini-2.5-flash-image"
        raw_base = base_url or settings.openrouter_base_url or "https://openrouter.ai/api/v1"
        self.base_url = raw_base.rstrip("/")

    async def generate(self, prompt: str, reference_images: list[bytes], size: str = "1024x1024") -> bytes:
        if not self.api_key or not self.api_key.strip():
            raise ProviderError("openrouter", "NOT_CONFIGURED")

        content: list[dict] = [{"type": "text", "text": prompt}]
        for image in reference_images:
            content.append({
                "type": "image_url",
                "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(image).decode("utf-8")},
            })

        endpoint = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "http://localhost:3000",
            "X-Title": "Glow Beauty Try-On",
        }

        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                response = await client.post(
                    endpoint,
                    headers=headers,
                    json={"model": self.model, "messages": [{"role": "user", "content": content}]},
                )
        except Exception:
            raise ProviderError("openrouter", 500) from None

        resp_text_lower = response.text.lower()
        if (
            response.status_code in (429, 402)
            or "resource_exhausted" in resp_text_lower
            or "quota" in resp_text_lower
            or "credits" in resp_text_lower
        ):
            raise QuotaExhaustedError("openrouter", f"Status {response.status_code}: {response.text}")

        if response.status_code >= 400:
            raise ProviderError("openrouter", response.status_code) from None

        try:
            data = response.json()
            choices = data.get("choices", [])
            if not choices:
                raise ProviderError("openrouter", 500)
            message_content = choices[0].get("message", {}).get("content", "")
            if isinstance(message_content, str) and message_content.startswith("data:image"):
                return base64.b64decode(message_content.split(",", 1)[1])
            if isinstance(message_content, list):
                for part in message_content:
                    if isinstance(part, dict) and part.get("type") == "image_url":
                        url = part.get("image_url", {}).get("url", "")
                        if url.startswith("data:image"):
                            return base64.b64decode(url.split(",", 1)[1])
                        elif url.startswith("http://") or url.startswith("https://"):
                            async with httpx.AsyncClient(timeout=30.0) as img_client:
                                img_resp = await img_client.get(url)
                                if img_resp.status_code == 200:
                                    return img_resp.content
            raise ProviderError("openrouter", 500)
        except (ProviderError, QuotaExhaustedError):
            raise
        except Exception:
            raise ProviderError("openrouter", 500) from None
