from datetime import datetime, timezone
from typing import Any, List, Optional
from bson import ObjectId
from pydantic import BaseModel, EmailStr, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(BaseModel):
    id: str = ""
    name: str
    email: str
    password_hash: str
    role: str = "customer"
    is_active: bool = True
    created_at: datetime = Field(default_factory=utcnow)


class Customer(BaseModel):
    id: str = ""
    user_id: str
    phone: str = ""
    notes: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Lead(BaseModel):
    id: str = ""
    name: str
    phone: str = ""
    email: str = ""
    source: str = "website"
    status: str = "new"
    owner_id: Optional[str] = None
    notes: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Plan(BaseModel):
    id: str = ""
    name: str
    monthly_quota: int
    price: float


class ProviderKey(BaseModel):
    id: str = ""
    provider: str
    label: str
    is_enabled: bool = True
    last_checked_at: Optional[datetime] = None


class Job(BaseModel):
    id: str = ""
    user_id: str
    gender: str
    services: List[str]
    consent_at: datetime
    status: str = "queued"
    created_at: datetime = Field(default_factory=utcnow)


class Generation(BaseModel):
    id: str = ""
    job_id: str
    service: str
    prompt_text: str
    provider: str = ""
    status: str = "queued"
    error: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class UsageLog(BaseModel):
    id: str = ""
    user_id: str
    job_id: str
    provider: str
    units: float = 1.0
    cost_estimate: float = 0.0
    created_at: datetime = Field(default_factory=utcnow)


class SampleAsset(BaseModel):
    id: str = ""
    public_id: str
    url: str
    service: str
    gender: str
    label: str
    created_at: datetime = Field(default_factory=utcnow)
