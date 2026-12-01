import base64
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from bson import ObjectId
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr

from .auth import (
    create_token,
    get_current_user,
    hash_password,
    require_admin,
    require_admin_only,
    verify_password,
)
from .config import settings
from .db import get_client, get_db, init_db_indexes, parse_id, set_db, to_id_str
from .job_runner import FastAPIJobRunner
from .memory_store import ephemeral_store
from .models import (
    Customer,
    Generation,
    Job,
    Lead,
    Plan,
    ProviderKey,
    UsageLog,
    User,
    utcnow,
)
from .prompts.analysis import analyze_photo_set
from .prompts.builder import build_prompt
from .rate_limiter import check_rate_limit
from .services import (
    SERVICES_CATALOG,
    get_services_for_gender,
    is_service_allowed_for_gender,
)
from .uploads import UploadError, validate_and_strip

logger = logging.getLogger("glow.api")

app = FastAPI(title="Glow API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def on_startup():
    try:
        client = get_client()
        await client.admin.command("ping")
        await init_db_indexes()
        logger.info("Connected to MongoDB at %s", settings.mongodb_uri)
    except Exception as exc:
        logger.warning(
            "MongoDB at %s not reachable (%s). Falling back to in-memory database for local dev.",
            settings.mongodb_uri,
            exc,
        )
        try:
            import mongomock_motor
            mock_client = mongomock_motor.AsyncMongoMockClient()
            mock_db = mock_client[settings.mongodb_db]
            set_db(mock_db)
            await init_db_indexes(mock_db)
            # Ensure providers are enabled by default
            now = datetime.now(timezone.utc)
            for p in ["gemini", "openrouter", "xai"]:
                await mock_db.provider_keys.update_one(
                    {"provider": p},
                    {"$set": {"provider": p, "label": p.capitalize(), "is_enabled": True, "last_checked_at": now}},
                    upsert=True,
                )
        except Exception as mock_exc:
            logger.error("Failed to initialize in-memory fallback database: %s", mock_exc)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError):
    for err in exc.errors():
        loc = err.get("loc", [])
        if "front" in loc:
            return JSONResponse(
                status_code=422,
                content={"code": "FRONT_PHOTO_REQUIRED", "message": "Please add a front photo to continue."},
            )
    return JSONResponse(
        status_code=422,
        content={"code": "VALIDATION_ERROR", "message": str(exc)},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException):
    if isinstance(exc.detail, dict) and "code" in exc.detail and "message" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": "HTTP_ERROR", "message": str(exc.detail)},
    )


def error_response(code: str, message: str, status: int = 400):
    return HTTPException(status_code=status, detail={"code": code, "message": message})


# --- SCHEMAS ---
class RegisterPayload(BaseModel):
    name: str
    email: str
    password: str


class LoginPayload(BaseModel):
    email: str
    password: str


class UserCreatePayload(BaseModel):
    name: str
    email: str
    password: str
    role: str = "customer"


class UserUpdatePayload(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None


class CustomerCreatePayload(BaseModel):
    user_id: str
    phone: str = ""
    notes: str = ""


class CustomerUpdatePayload(BaseModel):
    phone: Optional[str] = None
    notes: Optional[str] = None


class LeadCreatePayload(BaseModel):
    name: str
    phone: str = ""
    email: str = ""
    source: str = "website"
    status: str = "new"
    owner_id: Optional[str] = None
    notes: str = ""


class LeadUpdatePayload(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    source: Optional[str] = None
    status: Optional[str] = None
    owner_id: Optional[str] = None
    notes: Optional[str] = None


class ProviderUpdatePayload(BaseModel):
    label: Optional[str] = None
    is_enabled: Optional[bool] = None


# --- AUTH ENDPOINTS ---
@app.post("/auth/register")
async def register(payload: RegisterPayload, db=Depends(get_db)):
    clean_email = payload.email.lower().strip()
    existing = await db.users.find_one({"email": clean_email})
    if existing:
        raise error_response("EMAIL_EXISTS", "A user with this email already exists", 409)

    user_doc = {
        "name": payload.name.strip(),
        "email": clean_email,
        "password_hash": hash_password(payload.password),
        "role": "customer",
        "is_active": True,
        "created_at": utcnow(),
    }
    res = await db.users.insert_one(user_doc)
    user_id = str(res.inserted_id)

    # Automatically create customer record
    await db.customers.insert_one({
        "user_id": user_id,
        "phone": "",
        "notes": "",
        "created_at": utcnow(),
    })

    token = create_token(user_id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user_id,
            "name": user_doc["name"],
            "email": clean_email,
            "role": user_doc["role"],
        },
    }


@app.post("/auth/login")
async def login(payload: LoginPayload, db=Depends(get_db)):
    user = await db.users.find_one({"email": payload.email.lower().strip()})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise error_response("INVALID_CREDENTIALS", "Invalid email or password", 401)
    if not user.get("is_active", True):
        raise error_response("ACCOUNT_DISABLED", "Your account has been deactivated", 403)

    user_id = str(user["_id"])
    token = create_token(user_id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user_id,
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
        },
    }


@app.get("/auth/me")
async def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
    }


# --- SERVICES & SAMPLES ---
@app.get("/services")
async def get_services(gender: Optional[str] = None):
    if gender:
        return get_services_for_gender(gender)
    return SERVICES_CATALOG


@app.get("/samples")
async def get_samples(
    service: Optional[str] = None,
    gender: Optional[str] = None,
    db=Depends(get_db),
):
    query: Dict[str, Any] = {}
    if service:
        query["service"] = service.lower().strip()
    if gender:
        query["gender"] = gender.lower().strip()

    samples = []
    cursor = db.sample_assets.find(query).sort("created_at", -1)
    async for doc in cursor:
        samples.append({
            "id": str(doc["_id"]),
            "public_id": doc.get("public_id", ""),
            "url": doc.get("url", ""),
            "service": doc.get("service", ""),
            "gender": doc.get("gender", ""),
            "label": doc.get("label", ""),
            "created_at": doc.get("created_at"),
        })
    return samples


# --- JOBS & TRY-ON ---
@app.post("/jobs")
async def create_job(
    background_tasks: BackgroundTasks,
    gender: str = Form(...),
    services: str = Form(...),
    options: str = Form("{}"),
    consent: bool = Form(...),
    front: Optional[UploadFile] = File(None),
    side: Optional[UploadFile] = File(None),
    back: Optional[UploadFile] = File(None),
    extra: Optional[UploadFile] = File(None),
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    if front is None or not front.filename:
        raise HTTPException(
            status_code=422,
            detail={"code": "FRONT_PHOTO_REQUIRED", "message": "Please add a front photo to continue."},
        )

    if not check_rate_limit(user.id, action="upload", max_per_minute=settings.rate_limit_uploads_per_minute):
        raise error_response("RATE_LIMIT_EXCEEDED", "Upload rate limit reached. Please wait a minute.", 429)

    if not consent:
        raise error_response("CONSENT_REQUIRED", "Photo consent is required to generate try-ons.", 400)

    try:
        selected_services: List[str] = json.loads(services)
    except Exception:
        raise error_response("INVALID_JSON", "Services payload must be valid JSON array", 400)

    try:
        parsed_options: Dict[str, Any] = json.loads(options)
    except Exception:
        parsed_options = {}

    valid_genders = {"men", "women", "both"}
    clean_gender = gender.lower().strip()
    if clean_gender not in valid_genders:
        raise error_response("INVALID_GENDER", "Gender must be 'men', 'women', or 'both'", 400)

    if not selected_services:
        raise error_response("NO_SERVICES_SELECTED", "Choose at least one service to preview", 400)

    # Validate gender rules: reject any service not allowed for the gender with 422 SERVICE_NOT_ALLOWED
    for svc in selected_services:
        if not is_service_allowed_for_gender(svc, clean_gender):
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "SERVICE_NOT_ALLOWED",
                    "message": f"Service '{svc}' is not allowed for gender '{clean_gender}'.",
                },
            )

    raw_images_bytes: List[bytes] = []
    photo_slots = [("front", front), ("side", side), ("back", back), ("extra", extra)]
    photo_set_flags = {}

    for slot, upload_file in photo_slots:
        if upload_file is not None and upload_file.filename:
            try:
                data, _ = await validate_and_strip(upload_file, slot)
            except UploadError as exc:
                raise error_response(exc.code, exc.message, exc.status_code)
            except ValueError as exc:
                raise error_response("UPLOAD_INVALID", str(exc), 400)

            raw_images_bytes.append(data)
            photo_set_flags[slot] = True
        else:
            photo_set_flags[slot] = False

    if not photo_set_flags.get("front"):
        raise error_response("FRONT_PHOTO_REQUIRED", "Please add a front photo to continue.", 422)

    now = utcnow()
    job_doc = {
        "user_id": user.id,
        "gender": clean_gender,
        "services": selected_services,
        "consent_at": now,
        "status": "queued",
        "created_at": now,
    }
    job_res = await db.jobs.insert_one(job_doc)
    job_id = str(job_res.inserted_id)

    # Store uploaded reference photos strictly in ephemeral memory, never to disk
    ephemeral_store.store_job_inputs(job_id, raw_images_bytes)

    # Photo feature analysis
    photo_analysis = analyze_photo_set(raw_images_bytes)

    # Build and store generations
    for service_id in selected_services:
        try:
            prompt_text = build_prompt(
                gender=clean_gender,
                services=[service_id],
                options=parsed_options,
                photo_set=photo_set_flags,
                photo_analysis=photo_analysis,
            )
        except ValueError as exc:
            raise error_response("PROMPT_REJECTED", str(exc), 400)

        await db.generations.insert_one({
            "job_id": job_id,
            "service": service_id,
            "prompt_text": prompt_text,
            "provider": "",
            "status": "queued",
            "error": "",
            "created_at": now,
        })

    # Submit to background runner
    runner = FastAPIJobRunner(background_tasks)
    await runner.submit(job_id)

    return {
        "id": job_id,
        "status": "queued",
        "gender": clean_gender,
        "services": selected_services,
        "created_at": now,
    }


@app.get("/jobs/{job_id}")
async def get_job(job_id: str, user: User = Depends(get_current_user), db=Depends(get_db)):
    job = await db.jobs.find_one({"_id": parse_id(job_id)})
    if not job or (str(job.get("user_id")) != user.id and user.role not in ("admin", "staff")):
        raise error_response("NOT_FOUND", "Job not found", 404)

    generations = await db.generations.find({"job_id": str(job_id)}).to_list(100)
    is_admin = user.role in ("admin", "staff")

    gen_list = []
    for g in generations:
        status = g.get("status", "")
        if is_admin:
            gen_list.append({
                "id": str(g["_id"]),
                "service": g.get("service"),
                "prompt_text": g.get("prompt_text"),
                "provider": g.get("provider", ""),
                "status": status,
                "error": g.get("admin_debug_error") or g.get("error", ""),
                "error_code": g.get("error_code", ""),
            })
        else:
            if status == "failed":
                err_code = g.get("error_code") or (
                    "QUOTA_EXCEEDED"
                    if any(x in str(g.get("error", "")).upper() for x in ("QUOTA", "402", "429", "CREDITS"))
                    else "GENERATION_FAILED"
                )
                msg = (
                    "Your daily quota limit has been reached. Please try again later."
                    if err_code == "QUOTA_EXCEEDED"
                    else "Something went wrong. Please try again."
                )
                gen_list.append({
                    "id": str(g["_id"]),
                    "service": g.get("service"),
                    "status": "failed",
                    "error_code": err_code,
                    "message": msg,
                })
            else:
                gen_list.append({
                    "id": str(g["_id"]),
                    "service": g.get("service"),
                    "status": status,
                })

    return {
        "id": str(job["_id"]),
        "gender": job.get("gender"),
        "services": job.get("services"),
        "status": job.get("status"),
        "consent_at": job.get("consent_at"),
        "created_at": job.get("created_at"),
        "generations": gen_list,
    }


@app.get("/jobs/{job_id}/results")
async def get_job_results(job_id: str, user: User = Depends(get_current_user), db=Depends(get_db)):
    job = await db.jobs.find_one({"_id": parse_id(job_id)})
    if not job or (str(job.get("user_id")) != user.id and user.role not in ("admin", "staff")):
        raise error_response("NOT_FOUND", "Job not found", 404)

    # Consume results from ephemeral memory store (deletes on first full read or if TTL expired)
    gen_bytes_map = ephemeral_store.consume_results(job_id)
    if gen_bytes_map is None:
        raise HTTPException(
            status_code=410,
            detail={"code": "RESULTS_EXPIRED", "message": "Job results have expired or already been retrieved."},
        )

    generations = await db.generations.find({"job_id": str(job_id)}).to_list(100)
    is_admin = user.role in ("admin", "staff")
    results = []
    for g in generations:
        gid_str = str(g["_id"])
        img_bytes = gen_bytes_map.get(gid_str, b"")
        b64_str = base64.b64encode(img_bytes).decode("utf-8") if img_bytes else ""
        data_url = f"data:image/jpeg;base64,{b64_str}" if b64_str else ""
        status = g.get("status")

        if is_admin:
            results.append({
                "id": gid_str,
                "service": g.get("service"),
                "provider": g.get("provider", ""),
                "status": status,
                "image_data": data_url,
                "image_base64": b64_str,
                "prompt_text": g.get("prompt_text"),
                "error": g.get("admin_debug_error") or g.get("error", ""),
                "error_code": g.get("error_code", ""),
            })
        else:
            if status == "failed":
                err_code = g.get("error_code") or (
                    "QUOTA_EXCEEDED"
                    if any(x in str(g.get("error", "")).upper() for x in ("QUOTA", "402", "429", "CREDITS"))
                    else "GENERATION_FAILED"
                )
                clean_msg = (
                    "Your daily quota limit has been reached. Please try again later."
                    if err_code == "QUOTA_EXCEEDED"
                    else "Something went wrong. Please try again."
                )
                results.append({
                    "id": gid_str,
                    "service": g.get("service"),
                    "status": "failed",
                    "error_code": err_code,
                    "message": clean_msg,
                    "image_data": None,
                })
            else:
                results.append({
                    "id": gid_str,
                    "service": g.get("service"),
                    "status": "done",
                    "image_data": data_url,
                    "image_base64": b64_str,
                })
    return results


# --- ADMIN CRM ENDPOINTS ---
@app.get("/admin/stats")
async def admin_stats(_: User = Depends(require_admin), db=Depends(get_db)):
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    jobs_today = await db.jobs.count_documents({"created_at": {"$gte": today_start}})
    total_jobs = await db.jobs.count_documents({})

    total_generations = await db.generations.count_documents({})
    successful_generations = await db.generations.count_documents({"status": "done"})
    success_rate = (
        round((successful_generations / total_generations * 100), 1) if total_generations > 0 else 100.0
    )

    # Provider usage aggregation
    pipeline = [
        {"$group": {"_id": "$provider", "count": {"$sum": 1}, "cost": {"$sum": "$cost_estimate"}}}
    ]
    cursor = db.usage_logs.aggregate(pipeline)
    provider_stats = []
    async for doc in cursor:
        provider_stats.append({
            "provider": doc["_id"],
            "count": doc["count"],
            "estimated_cost": round(float(doc.get("cost", 0)), 2),
        })

    # Leads by status
    lead_pipeline = [{"$group": {"_id": "$status", "count": {"$sum": 1}}}]
    lead_cursor = db.leads.aggregate(lead_pipeline)
    lead_stats = {}
    async for doc in lead_cursor:
        lead_stats[doc["_id"]] = doc["count"]

    return {
        "jobs_today": jobs_today,
        "total_jobs": total_jobs,
        "success_rate": success_rate,
        "provider_usage": provider_stats,
        "leads_by_status": {
            "new": lead_stats.get("new", 0),
            "contacted": lead_stats.get("contacted", 0),
            "converted": lead_stats.get("converted", 0),
            "lost": lead_stats.get("lost", 0),
        },
    }


# Admin Users CRUD
@app.get("/admin/users")
async def admin_users(_: User = Depends(require_admin_only), db=Depends(get_db)):
    users = []
    cursor = db.users.find({}).sort("created_at", -1)
    async for u in cursor:
        users.append({
            "id": str(u["_id"]),
            "name": u.get("name"),
            "email": u.get("email"),
            "role": u.get("role"),
            "is_active": u.get("is_active", True),
            "created_at": u.get("created_at"),
        })
    return users


@app.post("/admin/users")
async def admin_create_user(payload: UserCreatePayload, _: User = Depends(require_admin_only), db=Depends(get_db)):
    clean_email = payload.email.lower().strip()
    if await db.users.find_one({"email": clean_email}):
        raise error_response("EMAIL_EXISTS", "User email already exists", 409)

    user_doc = {
        "name": payload.name.strip(),
        "email": clean_email,
        "password_hash": hash_password(payload.password),
        "role": payload.role,
        "is_active": True,
        "created_at": utcnow(),
    }
    res = await db.users.insert_one(user_doc)
    return {"id": str(res.inserted_id), "name": user_doc["name"], "email": clean_email, "role": user_doc["role"]}


@app.put("/admin/users/{user_id}")
async def admin_update_user(
    user_id: str,
    payload: UserUpdatePayload,
    _: User = Depends(require_admin_only),
    db=Depends(get_db),
):
    updates: Dict[str, Any] = {}
    if payload.name is not None:
        updates["name"] = payload.name.strip()
    if payload.role is not None:
        updates["role"] = payload.role
    if payload.is_active is not None:
        updates["is_active"] = payload.is_active

    if not updates:
        user = await db.users.find_one({"_id": parse_id(user_id)})
        if not user:
            raise error_response("NOT_FOUND", "User not found", 404)
        return {
            "id": str(user["_id"]),
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
            "is_active": user.get("is_active", True),
        }

    res = await db.users.find_one_and_update(
        {"_id": parse_id(user_id)},
        {"$set": updates},
        return_document=True,
    )
    if not res:
        raise error_response("NOT_FOUND", "User not found", 404)
    return {
        "id": str(res["_id"]),
        "name": res["name"],
        "email": res["email"],
        "role": res["role"],
        "is_active": res.get("is_active", True),
    }


@app.delete("/admin/users/{user_id}")
async def admin_delete_user(user_id: str, admin: User = Depends(require_admin_only), db=Depends(get_db)):
    if user_id == admin.id:
        raise error_response("CANNOT_DELETE_SELF", "You cannot delete your own admin account", 400)

    res = await db.users.update_one({"_id": parse_id(user_id)}, {"$set": {"is_active": False}})
    if res.matched_count == 0:
        raise error_response("NOT_FOUND", "User not found", 404)
    return {"ok": True, "message": f"User {user_id} deactivated"}


# Admin Customers CRUD
@app.get("/admin/customers")
async def admin_customers(q: Optional[str] = None, _: User = Depends(require_admin), db=Depends(get_db)):
    customers = []
    cursor = db.customers.find({}).sort("created_at", -1)
    async for c in cursor:
        user = await db.users.find_one({"_id": parse_id(c.get("user_id"))})
        user_name = user.get("name", "") if user else ""
        user_email = user.get("email", "") if user else ""

        if q:
            ql = q.lower().strip()
            if ql not in user_name.lower() and ql not in user_email.lower() and ql not in c.get("phone", "").lower():
                continue

        customers.append({
            "id": str(c["_id"]),
            "user_id": str(c.get("user_id")),
            "name": user_name,
            "email": user_email,
            "phone": c.get("phone", ""),
            "notes": c.get("notes", ""),
            "created_at": c.get("created_at"),
        })
    return customers


@app.post("/admin/customers")
async def admin_create_customer(payload: CustomerCreatePayload, _: User = Depends(require_admin), db=Depends(get_db)):
    user = await db.users.find_one({"_id": parse_id(payload.user_id)})
    if not user:
        raise error_response("NOT_FOUND", "User not found", 404)
    existing = await db.customers.find_one({"user_id": str(payload.user_id)})
    if existing:
        raise error_response("CUSTOMER_EXISTS", "Customer record already exists for this user", 409)

    doc = {
        "user_id": str(payload.user_id),
        "phone": payload.phone,
        "notes": payload.notes,
        "created_at": utcnow(),
    }
    res = await db.customers.insert_one(doc)
    return {"id": str(res.inserted_id), "user_id": doc["user_id"], "phone": doc["phone"], "notes": doc["notes"]}


@app.put("/admin/customers/{customer_id}")
async def admin_update_customer(
    customer_id: str,
    payload: CustomerUpdatePayload,
    _: User = Depends(require_admin),
    db=Depends(get_db),
):
    updates: Dict[str, Any] = {}
    if payload.phone is not None:
        updates["phone"] = payload.phone
    if payload.notes is not None:
        updates["notes"] = payload.notes

    res = await db.customers.find_one_and_update(
        {"_id": parse_id(customer_id)},
        {"$set": updates},
        return_document=True,
    )
    if not res:
        raise error_response("NOT_FOUND", "Customer not found", 404)
    return {"id": str(res["_id"]), "phone": res.get("phone", ""), "notes": res.get("notes", "")}


# Admin Leads CRUD
@app.get("/admin/leads")
async def admin_leads(_: User = Depends(require_admin), db=Depends(get_db)):
    leads = []
    cursor = db.leads.find({}).sort("created_at", -1)
    async for l in cursor:
        leads.append({
            "id": str(l["_id"]),
            "name": l.get("name", ""),
            "phone": l.get("phone", ""),
            "email": l.get("email", ""),
            "source": l.get("source", "website"),
            "status": l.get("status", "new"),
            "owner_id": l.get("owner_id"),
            "notes": l.get("notes", ""),
            "created_at": l.get("created_at"),
        })
    return leads


@app.post("/admin/leads")
async def admin_create_lead(payload: LeadCreatePayload, _: User = Depends(require_admin), db=Depends(get_db)):
    doc = {
        "name": payload.name.strip(),
        "phone": payload.phone,
        "email": payload.email,
        "source": payload.source,
        "status": payload.status,
        "owner_id": payload.owner_id,
        "notes": payload.notes,
        "created_at": utcnow(),
    }
    res = await db.leads.insert_one(doc)
    return {"id": str(res.inserted_id), "name": doc["name"], "status": doc["status"]}


@app.put("/admin/leads/{lead_id}")
async def admin_update_lead(
    lead_id: str,
    payload: LeadUpdatePayload,
    _: User = Depends(require_admin),
    db=Depends(get_db),
):
    valid_statuses = {"new", "contacted", "converted", "lost"}
    if payload.status is not None and payload.status not in valid_statuses:
        raise error_response("INVALID_STATUS", f"Status must be one of {valid_statuses}", 400)

    updates: Dict[str, Any] = {}
    if payload.name is not None:
        updates["name"] = payload.name
    if payload.phone is not None:
        updates["phone"] = payload.phone
    if payload.email is not None:
        updates["email"] = payload.email
    if payload.source is not None:
        updates["source"] = payload.source
    if payload.status is not None:
        updates["status"] = payload.status
    if payload.owner_id is not None:
        updates["owner_id"] = payload.owner_id
    if payload.notes is not None:
        updates["notes"] = payload.notes

    res = await db.leads.find_one_and_update(
        {"_id": parse_id(lead_id)},
        {"$set": updates},
        return_document=True,
    )
    if not res:
        raise error_response("NOT_FOUND", "Lead not found", 404)
    return {
        "id": str(res["_id"]),
        "name": res.get("name"),
        "status": res.get("status"),
        "owner_id": res.get("owner_id"),
    }


@app.delete("/admin/leads/{lead_id}")
async def admin_delete_lead(lead_id: str, _: User = Depends(require_admin), db=Depends(get_db)):
    res = await db.leads.delete_one({"_id": parse_id(lead_id)})
    if res.deleted_count == 0:
        raise error_response("NOT_FOUND", "Lead not found", 404)
    return {"ok": True, "message": f"Lead {lead_id} removed"}


# Admin Providers & Health Check
@app.get("/admin/providers")
async def admin_providers(_: User = Depends(require_admin), db=Depends(get_db)):
    keys = await db.provider_keys.find({}).to_list(100)
    # Mask secrets: return status only, never secret keys
    return [
        {
            "id": str(p["_id"]),
            "provider": p.get("provider"),
            "label": p.get("label"),
            "is_enabled": p.get("is_enabled", True),
            "last_checked_at": p.get("last_checked_at"),
        }
        for p in keys
    ]


@app.put("/admin/providers/{provider_id}")
@app.patch("/admin/providers/{provider_id}")
async def admin_update_provider(
    provider_id: str,
    payload: ProviderUpdatePayload,
    _: User = Depends(require_admin_only),
    db=Depends(get_db),
):
    updates: Dict[str, Any] = {"last_checked_at": utcnow()}
    if payload.label is not None:
        updates["label"] = payload.label
    if payload.is_enabled is not None:
        updates["is_enabled"] = payload.is_enabled

    res = await db.provider_keys.find_one_and_update(
        {"_id": parse_id(provider_id)},
        {"$set": updates},
        return_document=True,
    )
    if not res:
        raise error_response("NOT_FOUND", "Provider not found", 404)
    return {
        "id": str(res["_id"]),
        "provider": res.get("provider"),
        "is_enabled": res.get("is_enabled"),
        "last_checked_at": res.get("last_checked_at"),
    }


# Admin Usage & Jobs Log
@app.get("/admin/usage")
async def admin_usage(_: User = Depends(require_admin), db=Depends(get_db)):
    logs = await db.usage_logs.find({}).sort("created_at", -1).to_list(200)
    result = []
    for log in logs:
        user = await db.users.find_one({"_id": parse_id(log.get("user_id"))})
        result.append({
            "id": str(log["_id"]),
            "user_id": str(log.get("user_id")),
            "user_name": user.get("name") if user else "",
            "job_id": str(log.get("job_id")),
            "provider": log.get("provider"),
            "units": log.get("units", 1.0),
            "cost_estimate": log.get("cost_estimate", 0.0),
            "created_at": log.get("created_at"),
        })
    return result


@app.get("/admin/jobs")
async def admin_jobs(_: User = Depends(require_admin), db=Depends(get_db)):
    jobs = await db.jobs.find({}).sort("created_at", -1).to_list(100)
    rows = []
    for j in jobs:
        jid_str = str(j["_id"])
        generations = await db.generations.find({"job_id": jid_str}).to_list(100)
        rows.append({
            "id": jid_str,
            "user_id": str(j.get("user_id")),
            "gender": j.get("gender"),
            "status": j.get("status"),
            "services": j.get("services"),
            "consent_at": j.get("consent_at"),
            "created_at": j.get("created_at"),
            "generations": [
                {
                    "id": str(g["_id"]),
                    "service": g.get("service"),
                    "provider": g.get("provider") or g.get("admin_provider", ""),
                    "prompt": g.get("prompt_text"),
                    "status": g.get("status"),
                    "error": g.get("admin_debug_error") or g.get("error", ""),
                }
                for g in generations
            ],
        })
    return rows
