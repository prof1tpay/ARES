"""
ARES Pydantic Schemas.
"""

from pydantic import BaseModel, Field
from typing import Optional

class LoginRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)

class ClientPatchRequest(BaseModel):
    stage: Optional[str] = Field(None, max_length=32)
    regime: Optional[str] = Field(None, pattern="^(casual|hard|analyst|retention|agent)$")
    blocked: Optional[bool] = None
    manual_mode: Optional[bool] = None
    tags: Optional[str] = Field(None, max_length=255)
    priority: Optional[int] = Field(None, ge=0, le=5)

class PostbackRequest(BaseModel):
    user_id: int = Field(..., gt=0)
    event: str = Field(..., max_length=64)
    event_id: str = Field(..., max_length=128)
    payload: Optional[str] = Field(None, max_length=2000)
    amount: Optional[float] = Field(None, ge=0)
    timestamp: int = Field(..., description="UNIX timestamp")

class LiquidateRequest(BaseModel):
    confirm: str = Field(..., description="Must be 'DELETE'")
    second_confirm: str = Field(..., description="Must be 'CONFIRM'")

class AttributionClickRequest(BaseModel):
    click_id: str = Field(..., min_length=1, max_length=128)
    source: Optional[str] = Field(None, max_length=128)
    campaign: Optional[str] = Field(None, max_length=128)
    placement: Optional[str] = Field(None, max_length=128)
    creative: Optional[str] = Field(None, max_length=128)

class AttributionBindRequest(BaseModel):
    click_id: str = Field(..., min_length=1, max_length=128)
    user_id: int = Field(..., gt=0)
