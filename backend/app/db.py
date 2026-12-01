from typing import Any, Dict, Optional
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from .config import settings

_client: Optional[Any] = None
_db: Optional[Any] = None


def get_client() -> Any:
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=2000)
    return _client


def get_db() -> Any:
    global _db
    if _db is None:
        client = get_client()
        _db = client[settings.mongodb_db]
    return _db


def set_db(database: Any) -> None:
    global _db
    _db = database


async def init_db_indexes(db: Optional[Any] = None) -> None:
    if db is None:
        db = get_db()
    # Unique index on users.email
    await db.users.create_index("email", unique=True)
    # Index on jobs.user_id and generations.job_id
    await db.jobs.create_index("user_id")
    await db.generations.create_index("job_id")
    # Index on sample_assets.service
    await db.sample_assets.create_index("service")


def to_id_str(val: Any) -> str:
    if isinstance(val, ObjectId):
        return str(val)
    return str(val) if val is not None else ""


def parse_id(val: Any) -> Any:
    if isinstance(val, str) and ObjectId.is_valid(val):
        return ObjectId(val)
    return val


def doc_to_dict(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not doc:
        return None
    d = dict(doc)
    if "_id" in d:
        d["id"] = str(d.pop("_id"))
    return d
