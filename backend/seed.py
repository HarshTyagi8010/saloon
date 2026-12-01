import asyncio
from datetime import datetime, timezone
import os
from motor.motor_asyncio import AsyncIOMotorClient
from app.auth import hash_password
from app.config import settings


async def seed():
    admin_password = os.environ.get("SEED_ADMIN_PASSWORD")
    staff_password = os.environ.get("SEED_STAFF_PASSWORD")
    customer_password = os.environ.get("SEED_CUSTOMER_PASSWORD", "customer123")

    if not admin_password or not staff_password:
        raise ValueError(
            "SEED_ADMIN_PASSWORD and SEED_STAFF_PASSWORD environment variables are required with no defaults in code."
        )

    client = AsyncIOMotorClient(settings.mongodb_uri)
    db = client[settings.mongodb_db]

    # Create indexes
    await db.users.create_index("email", unique=True)
    await db.jobs.create_index("user_id")
    await db.generations.create_index("job_id")
    await db.sample_assets.create_index("service")

    now = datetime.now(timezone.utc)

    # 1. Seed Users
    admin_user = await db.users.find_one({"email": "admin@glow.local"})
    if not admin_user:
        res = await db.users.insert_one({
            "name": "Glow Admin",
            "email": "admin@glow.local",
            "password_hash": hash_password(admin_password),
            "role": "admin",
            "is_active": True,
            "created_at": now,
        })
        admin_id = str(res.inserted_id)
    else:
        admin_id = str(admin_user["_id"])

    staff_user = await db.users.find_one({"email": "staff@glow.local"})
    if not staff_user:
        res = await db.users.insert_one({
            "name": "Glow Staff",
            "email": "staff@glow.local",
            "password_hash": hash_password(staff_password),
            "role": "staff",
            "is_active": True,
            "created_at": now,
        })
        staff_id = str(res.inserted_id)
    else:
        staff_id = str(staff_user["_id"])

    customer_user = await db.users.find_one({"email": "customer@example.com"})
    if not customer_user:
        res = await db.users.insert_one({
            "name": "Priya Sharma",
            "email": "customer@example.com",
            "password_hash": hash_password(customer_password),
            "role": "customer",
            "is_active": True,
            "created_at": now,
        })
        customer_id = str(res.inserted_id)
        await db.customers.insert_one({
            "user_id": customer_id,
            "phone": "555-0199",
            "notes": "Prefers natural makeup and bob haircuts.",
            "created_at": now,
        })

    # 2. Seed Leads
    lead_count = await db.leads.count_documents({})
    if lead_count == 0:
        await db.leads.insert_many([
            {
                "name": "Asha Kapoor",
                "phone": "555-0101",
                "email": "asha@example.com",
                "source": "website",
                "status": "new",
                "owner_id": admin_id,
                "notes": "Interested in bridal makeover preview.",
                "created_at": now,
            },
            {
                "name": "Rohan Mehta",
                "phone": "555-0102",
                "email": "rohan@example.com",
                "source": "walk-in",
                "status": "contacted",
                "owner_id": staff_id,
                "notes": "Asked about beard styling and hair fade try-ons.",
                "created_at": now,
            },
            {
                "name": "Mira Shah",
                "phone": "555-0103",
                "email": "mira@example.com",
                "source": "instagram",
                "status": "converted",
                "owner_id": admin_id,
                "notes": "Purchased Pro membership.",
                "created_at": now,
            },
            {
                "name": "Dev Arora",
                "phone": "555-0104",
                "email": "dev@example.com",
                "source": "referral",
                "status": "lost",
                "owner_id": staff_id,
                "notes": "Decided on competitor salon.",
                "created_at": now,
            },
        ])

    # 3. Seed Plans
    plan_count = await db.plans.count_documents({})
    if plan_count == 0:
        await db.plans.insert_many([
            {"name": "Starter", "monthly_quota": 30, "price": 19.0},
            {"name": "Pro", "monthly_quota": 120, "price": 49.0},
            {"name": "Studio Salon", "monthly_quota": 500, "price": 149.0},
        ])

    # 4. Seed Provider Keys metadata
    provider_count = await db.provider_keys.count_documents({})
    if provider_count == 0:
        await db.provider_keys.insert_many([
            {"provider": "gemini", "label": "Google AI Studio (Gemini)", "is_enabled": True, "last_checked_at": now},
            {"provider": "openrouter", "label": "OpenRouter API", "is_enabled": True, "last_checked_at": now},
            {"provider": "xai", "label": "xAI Grok Image API", "is_enabled": True, "last_checked_at": now},
        ])

    print("MongoDB seed complete: admin@glow.local, staff@glow.local, customer@example.com")


if __name__ == "__main__":
    asyncio.run(seed())
