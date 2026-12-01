import logging
from typing import List, Optional, Tuple
from ..config import settings
from ..db import get_db
from .base import ImageProvider
from .gemini import GeminiProvider
from .openrouter import OpenRouterProvider
from .xai import XAIProvider
from .mock import MockProvider

logger = logging.getLogger("glow.providers")


class NoProviderConfiguredError(Exception):
    def __init__(self, message: str = "No image provider is configured"):
        super().__init__(message)
        self.code = "NO_PROVIDER_CONFIGURED"
        self.message = message


class NoProviderEnabledError(Exception):
    def __init__(self, message: str = "No image provider is enabled"):
        super().__init__(message)
        self.code = "NO_PROVIDER_ENABLED"
        self.message = message


def create_provider_by_name(name: str) -> ImageProvider | None:
    norm = name.strip().lower()
    if norm == "gemini":
        return GeminiProvider(api_key=settings.gemini_api_key, model=settings.gemini_image_model)
    elif norm == "openrouter":
        return OpenRouterProvider(
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_image_model,
            base_url=settings.openrouter_base_url,
        )
    elif norm == "xai":
        return XAIProvider(api_key=settings.xai_api_key, model=settings.xai_image_model)
    elif norm == "mock":
        return MockProvider()
    return None


async def get_configured_providers(db=None) -> List[Tuple[str, ImageProvider]]:
    """Builds the provider fallback chain from IMAGE_PROVIDER_ORDER (or legacy settings).
    Filters out any provider where is_enabled is False in the database.
    Skips and logs any provider whose API key is not configured.
    If no provider is enabled, raises NoProviderEnabledError.
    If no enabled provider has a configured API key, raises NoProviderConfiguredError.
    """
    if db is None:
        try:
            db = get_db()
        except Exception:
            db = None

    disabled_providers = set()
    if db is not None:
        try:
            keys = await db.provider_keys.find({}).to_list(100)
            for k in keys:
                if not k.get("is_enabled", True):
                    disabled_providers.add(k.get("provider", "").strip().lower())
        except Exception:
            pass

    raw_order = getattr(settings, "image_provider_order", "") or f"{settings.image_provider},{settings.image_provider_fallbacks}"
    ordered_candidates = [p.strip().lower() for p in raw_order.split(",") if p.strip()]

    # If all configured providers in ordered_candidates are disabled in DB, raise NoProviderEnabledError
    active_candidates = [p for p in ordered_candidates if p not in disabled_providers]
    if ordered_candidates and not active_candidates:
        raise NoProviderEnabledError("No image provider is enabled")

    chain: List[Tuple[str, ImageProvider]] = []

    for name in ordered_candidates:
        if name in disabled_providers:
            continue

        # Check key configuration
        has_key = False
        if name == "gemini":
            has_key = bool(settings.gemini_api_key and settings.gemini_api_key.strip())
        elif name == "openrouter":
            has_key = bool(settings.openrouter_api_key and settings.openrouter_api_key.strip())
        elif name == "xai":
            has_key = bool(settings.xai_api_key and settings.xai_api_key.strip())
        elif name == "mock":
            has_key = True

        if not has_key:
            logger.warning("skipped: not configured: %s", name)
            continue

        inst = create_provider_by_name(name)
        if inst:
            chain.append((name, inst))

    if not chain:
        raise NoProviderConfiguredError("No image provider is configured")

    return chain
