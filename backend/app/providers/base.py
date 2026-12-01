from typing import Any, Protocol


class ProviderError(Exception):
    def __init__(self, provider: str, status_code: Any = 500, message: str = ""):
        code_str = str(status_code)
        msg = message or f"Provider {provider} failed with error {code_str}"
        super().__init__(msg)
        self.provider = provider
        self.status_code = status_code
        self.code = code_str


class QuotaExhaustedError(RuntimeError):
    def __init__(self, provider: str = "all", message: str = "Quota or credits exhausted"):
        super().__init__(f"Provider {provider} quota exhausted: {message}")
        self.provider = provider
        self.message = message
        self.error_code = "QUOTA_EXCEEDED"
        self.code = "QUOTA_EXCEEDED"


class GenerationFailedError(RuntimeError):
    def __init__(self, message: str = "All image providers failed"):
        super().__init__(message)
        self.message = message
        self.error_code = "GENERATION_FAILED"
        self.code = "GENERATION_FAILED"


class ImageProvider(Protocol):
    name: str

    async def generate(self, prompt: str, reference_images: list[bytes], size: str = "1024x1024") -> bytes:
        ...
