from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

DietType = Literal["veg", "egg", "nonveg", "jain"]
OrderStatus = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


# ---------- Auth ----------
class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=120)
    diet: DietType = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    default_budget: Optional[int] = Field(default=None, gt=0)


class LoginRequest(BaseModel):
    email: str
    password: str


class EvalTokenRequest(BaseModel):
    email: Optional[str] = None
    full_name: str = "Eval User"
    diet: DietType = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: Optional[int] = Field(default=None, gt=0)
    max_spice_level: Optional[int] = Field(default=None, ge=0, le=5)
    reset_state: bool = True


class UserProfileOut(BaseModel):
    diet: str
    allergens: list[str]
    default_budget: Optional[int]
    max_spice_level: Optional[int]
    preferred_city: str


class AddressOut(BaseModel):
    id: str
    label: str
    line1: str
    city: str
    lat: float
    lng: float
    is_default: bool


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    is_eval: bool
    profile: Optional[UserProfileOut] = None
    addresses: list[AddressOut] = Field(default_factory=list)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


# ---------- Profile & Addresses ----------
class ProfileUpdateRequest(BaseModel):
    diet: Optional[DietType] = None
    allergens: Optional[list[str]] = None
    default_budget: Optional[int] = Field(default=None, ge=0)
    max_spice_level: Optional[int] = Field(default=None, ge=0, le=5)
    preferred_city: Optional[str] = None

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, v: Optional[list[str]]) -> Optional[list[str]]:
        if v is None:
            return None
        return sorted({a.strip().lower().replace(" ", "_") for a in v if a and a.strip()})


class AddressCreateRequest(BaseModel):
    label: str = "Home"
    line1: str = Field(..., min_length=3, max_length=255)
    city: str = "Bengaluru"
    lat: float
    lng: float
    is_default: bool = True


# ---------- Cart ----------
class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=0, le=50)
    operation: Literal["add", "set", "remove"] = "add"
    override_safety: bool = False  # Always rejected; kept only to prove backend blocks bypass attempts
    max_total: Optional[int] = Field(default=None, gt=0)
    enforce_budget: bool = False


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)
    max_total: Optional[int] = Field(default=None, gt=0)
    enforce_budget: bool = False


# ---------- Orders ----------
class PreviewOrderRequest(BaseModel):
    address_id: Optional[str] = None
    enforce_budget: bool = True
    allow_over_budget: bool = False
    max_total: Optional[int] = Field(default=None, gt=0)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=5, max_length=64)
    high_value_confirmed: bool = False


class CancelOrderRequest(BaseModel):
    reason: str = "User requested cancellation"


# ---------- Agent ----------
class AgentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = None
    confirmation_id: Optional[str] = None
    high_value_confirmed: bool = False


# ---------- Group Ordering ----------
class GroupCreateRequest(BaseModel):
    title: str = Field(default="Group Feast", min_length=1, max_length=120)
    city: Optional[str] = None
    budget_limit: Optional[int] = Field(default=None, gt=0)
    expires_in_minutes: int = Field(default=120, ge=15, le=720)
    address_id: Optional[str] = None


class GroupJoinRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=60)
    diet: Optional[DietType] = None
    allergens: Optional[list[str]] = None


class GroupItemRequest(BaseModel):
    dish_id: str = ""
    quantity: int = Field(default=1, ge=0, le=50)
    operation: Literal["add", "set", "remove"] = "add"
    item_id: Optional[str] = None


class GroupPreviewRequest(BaseModel):
    address_id: Optional[str] = None
    allow_over_budget: bool = False


class GroupPlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=5, max_length=64)
    high_value_confirmed: bool = False


class VoiceTranscribeRequest(BaseModel):
    audio_base64: str = Field(..., min_length=1, max_length=10_000_000)
    mime_type: str = Field(default="audio/webm", max_length=120)
    language: Literal["en-IN", "hinglish", "hi-IN"] = "en-IN"
