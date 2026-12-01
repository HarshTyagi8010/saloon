from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    mongodb_uri: str = Field(
        default="mongodb://localhost:27017",
        validation_alias=AliasChoices("MONGODB_URI", "MONGO_URI", "MONGODB_URL", "MONGO_URL"),
    )
    mongodb_db: str = Field(
        default="glow",
        validation_alias=AliasChoices("MONGODB_DB", "MONGO_DB", "MONGODB_DATABASE"),
    )
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""
    cloudinary_url: str = ""
    secret_key: str = "glow-beauty-tryon-super-secret-key-32-bytes-minimum"
    access_token_expire_minutes: int = 60
    job_result_ttl_minutes: int = 15
    image_provider_order: str = "gemini,openrouter"
    image_provider: str = "gemini"
    image_provider_fallbacks: str = "openrouter,xai"
    gemini_api_key: str = ""
    gemini_image_model: str = "gemini-2.5-flash-image"
    openrouter_api_key: str = ""
    openrouter_image_model: str = "google/gemini-2.5-flash-image"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    xai_api_key: str = ""
    xai_image_model: str = "grok-2-image"
    cors_origins: str = "http://localhost:3000"
    upload_dir: str = "./uploads"
    max_upload_mb: int = 8
    rate_limit_uploads_per_minute: int = 15
    rate_limit_generations_per_minute: int = 15

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
