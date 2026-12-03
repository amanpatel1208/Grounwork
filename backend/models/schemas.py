from typing import Literal, Optional
from pydantic import BaseModel, Field


class ProspectCreate(BaseModel):
    name: str = Field(..., min_length=1)
    company: str = Field(..., min_length=1)
    domain: Optional[str] = None
    role: Optional[str] = None
    linkedinUrl: Optional[str] = None
    notes: Optional[str] = None


class DraftPatch(BaseModel):
    subject: Optional[str] = None
    body: Optional[str] = None
    status: Optional[Literal["pending", "approved", "rejected"]] = None


class ReviewBody(BaseModel):
    status: Literal["approved", "rejected"]
