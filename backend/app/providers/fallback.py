import logging
from .base import ImageProvider, QuotaExhaustedError, GenerationFailedError

logger = logging.getLogger("glow.providers")


async def generate_with_fallback(
    providers: list[tuple[str, ImageProvider]],
    prompt: str,
    refs: list[bytes],
    size: str = "1024x1024",
) -> tuple[str, bytes]:
    if not providers:
        raise GenerationFailedError("No image providers configured")

    quota_errors: list[QuotaExhaustedError] = []
    other_errors: list[Exception] = []

    for name, provider in providers:
        try:
            data = await provider.generate(prompt, refs, size)
            return name, data
        except QuotaExhaustedError as exc:
            quota_errors.append(exc)
            logger.warning("Provider %s quota/credit exhausted; switching to next provider: %s", name, exc)
        except Exception as exc:
            other_errors.append(exc)
            logger.warning("Switching image provider after %s failure: %s", name, exc)

    # If every provider in the chain raised QuotaExhaustedError, raise QuotaExhaustedError("all")
    if quota_errors and not other_errors:
        detail = "; ".join(f"{getattr(e, 'provider', 'unknown')}: {e}" for e in quota_errors)
        err = QuotaExhaustedError("all", f"All configured image providers have exhausted their quota: {detail}")
        err.provider = quota_errors[0].provider if len(quota_errors) == 1 else "all"
        raise err

    all_err_details = "; ".join(
        [f"{getattr(e, 'provider', 'unknown')}: {e}" for e in quota_errors] +
        [str(e) for e in other_errors]
    )
    err = GenerationFailedError(f"All image providers failed: {all_err_details}")
    err.provider = providers[-1][0] if providers else ""
    raise err
