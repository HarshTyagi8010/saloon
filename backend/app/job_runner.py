import logging
from bson import ObjectId
from .config import settings
from .db import get_db, parse_id
from .memory_store import ephemeral_store
from .providers.base import QuotaExhaustedError
from .providers.fallback import generate_with_fallback
from .providers.registry import get_configured_providers

logger = logging.getLogger("glow.jobs")


class FastAPIJobRunner:
    def __init__(self, background_tasks):
        self.background_tasks = background_tasks

    async def submit(self, job_id: str):
        self.background_tasks.add_task(self.run_job, str(job_id))

    async def run_job(self, job_id: str):
        db = get_db()
        job = await db.jobs.find_one({"_id": parse_id(job_id)})
        if not job:
            logger.error("Job %s not found in database", job_id)
            return

        await db.jobs.update_one({"_id": parse_id(job_id)}, {"$set": {"status": "running"}})

        # Gather reference images for the job strictly from ephemeral memory
        if str(job_id) not in ephemeral_store._jobs:
            ephemeral_store.store_job_inputs(job_id, [])
        ref_bytes_list = ephemeral_store.get_job_inputs(job_id)

        generations = await db.generations.find({"job_id": str(job_id)}).to_list(100)

        try:
            providers = await get_configured_providers(db=db)
        except Exception as exc:
            err_code = (
                getattr(exc, "code", None)
                or (
                    "QUOTA_EXCEEDED"
                    if isinstance(exc, QuotaExhaustedError) or getattr(exc, "error_code", "") == "QUOTA_EXCEEDED"
                    else "GENERATION_FAILED"
                )
            )
            for gen in generations:
                await db.generations.update_one(
                    {"_id": gen["_id"]},
                    {
                        "$set": {
                            "status": "failed",
                            "error_code": err_code,
                            "error": err_code,
                            "admin_debug_error": str(exc),
                        },
                        "$unset": {"provider": ""},
                    },
                )
            await db.jobs.update_one({"_id": parse_id(job_id)}, {"$set": {"status": "failed"}})
            return

        all_succeeded = True
        any_succeeded = False

        for gen in generations:
            gen_id_str = str(gen["_id"])
            await db.generations.update_one({"_id": gen["_id"]}, {"$set": {"status": "running"}})
            try:
                provider_name, img_data = await generate_with_fallback(
                    providers,
                    prompt=gen.get("prompt_text", ""),
                    refs=ref_bytes_list,
                    size="1024x1024",
                )
                # Store output bytes in ephemeral memory store, NEVER to disk
                ephemeral_store.store_result(job_id, gen_id_str, img_data)

                await db.generations.update_one(
                    {"_id": gen["_id"]},
                    {"$set": {"status": "done", "provider": provider_name, "error": ""}},
                )
                any_succeeded = True

                # Record usage log
                await db.usage_logs.insert_one({
                    "user_id": str(job["user_id"]),
                    "job_id": str(job_id),
                    "provider": provider_name,
                    "units": 1.0,
                    "cost_estimate": 0.04,
                    "created_at": gen.get("created_at"),
                })
            except Exception as exc:
                logger.error("Generation %s failed: %s", gen_id_str, exc)
                all_succeeded = False
                err_code = (
                    "QUOTA_EXCEEDED"
                    if isinstance(exc, QuotaExhaustedError) or getattr(exc, "error_code", "") == "QUOTA_EXCEEDED"
                    else "GENERATION_FAILED"
                )
                admin_prov = getattr(exc, "provider", None) or (providers[0][0] if providers else "")
                await db.generations.update_one(
                    {"_id": gen["_id"]},
                    {
                        "$set": {
                            "status": "failed",
                            "error_code": err_code,
                            "error": err_code,
                            "admin_debug_error": str(exc),
                            "admin_provider": admin_prov,
                        },
                        "$unset": {"provider": ""},
                    },
                )

        final_status = "done" if any_succeeded else "failed"
        await db.jobs.update_one({"_id": parse_id(job_id)}, {"$set": {"status": final_status}})
