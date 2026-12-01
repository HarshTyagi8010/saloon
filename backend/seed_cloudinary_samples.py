import asyncio
from datetime import datetime, timezone
import os
from pathlib import Path
import cloudinary
import cloudinary.uploader
from motor.motor_asyncio import AsyncIOMotorClient
from app.config import settings

SAMPLE_METADATA = {
    "sample_haircut_layers.jpg": {"service": "hairstyle", "gender": "women", "label": "Soft Layers (Women)"},
    "sample_beard_stubble.jpg": {"service": "beard", "gender": "men", "label": "Clean Stubble (Men)"},
    "sample_lipstick_rose.jpg": {"service": "lipstick shade", "gender": "women", "label": "Rose Satin (Women)"},
    "sample_glow_bronze.jpg": {"service": "face glow", "gender": "women", "label": "Sunlit Bronze Glow"},
}


async def seed_samples(db=None):
    cloudinary_url = os.environ.get("CLOUDINARY_URL") or getattr(settings, "cloudinary_url", "")
    if cloudinary_url:
        cloudinary.config(cloudinary_url=cloudinary_url, secure=True)
    else:
        cloud_name = os.environ.get("CLOUDINARY_CLOUD_NAME") or settings.cloudinary_cloud_name
        api_key = os.environ.get("CLOUDINARY_API_KEY") or settings.cloudinary_api_key
        api_secret = os.environ.get("CLOUDINARY_API_SECRET") or settings.cloudinary_api_secret

        if not cloud_name or not api_key or not api_secret:
            raise ValueError(
                "Cloudinary credentials missing: CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET or CLOUDINARY_URL"
            )

        cloudinary.config(
            cloud_name=cloud_name,
            api_key=api_key,
            api_secret=api_secret,
            secure=True,
        )

    client = None
    if db is None:
        from app.db import get_db
        db = get_db()

    samples_dir = Path(__file__).parent / "samples"
    if not samples_dir.exists():
        samples_dir.mkdir(parents=True, exist_ok=True)

    for file_path in samples_dir.glob("*.jpg"):
        meta = SAMPLE_METADATA.get(file_path.name, {
            "service": "hairstyle",
            "gender": "both",
            "label": file_path.stem.replace("_", " ").title(),
        })

        # Upload strictly sample assets to Cloudinary (never user photos or outputs)
        upload_res = cloudinary.uploader.upload(
            str(file_path),
            folder="glow_samples",
            overwrite=True,
            resource_type="image",
        )

        public_id = upload_res.get("public_id")
        secure_url = upload_res.get("secure_url")

        # Save to SampleAsset collection in MongoDB
        await db.sample_assets.update_one(
            {"public_id": public_id},
            {
                "$set": {
                    "public_id": public_id,
                    "url": secure_url,
                    "service": meta["service"],
                    "gender": meta["gender"],
                    "label": meta["label"],
                    "created_at": datetime.now(timezone.utc),
                }
            },
            upsert=True,
        )
        print(f"Uploaded sample {file_path.name} -> {secure_url}")


if __name__ == "__main__":
    asyncio.run(seed_samples())
