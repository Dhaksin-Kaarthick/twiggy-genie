from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import Address, Cart, CartItem, Conversation, OrderConfirmation, User, UserProfile
from app.schemas import EvalTokenRequest, LoginRequest, RegisterRequest, TokenResponse
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.services.eta import CITY_CENTERS

router = APIRouter(prefix="/api", tags=["auth"])


def serialize_user(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "is_eval": user.is_eval,
        "profile": (
            {
                "diet": user.profile.diet,
                "allergens": list(user.profile.allergens or []),
                "default_budget": user.profile.default_budget,
                "max_spice_level": user.profile.max_spice_level,
                "preferred_city": user.profile.preferred_city,
            }
            if user.profile
            else None
        ),
        "addresses": [
            {
                "id": a.id,
                "label": a.label,
                "line1": a.line1,
                "city": a.city,
                "lat": a.lat,
                "lng": a.lng,
                "is_default": a.is_default,
            }
            for a in (user.addresses or [])
        ],
    }


async def _load_full_user(db: AsyncSession, user_id: str) -> User:
    res = await db.execute(
        select(User)
        .options(selectinload(User.profile), selectinload(User.addresses))
        .where(User.id == user_id)
    )
    return res.scalar_one()


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    email_norm = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == email_norm))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Email is already registered")

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_eval=False,
    )
    db.add(user)
    await db.flush()

    db.add(
        UserProfile(
            user_id=user.id,
            diet=payload.diet,
            allergens=sorted({a.strip().lower().replace(" ", "_") for a in payload.allergens if a.strip()}),
            default_budget=payload.default_budget,
            preferred_city=payload.city,
        )
    )
    lat, lng = CITY_CENTERS.get(payload.city, CITY_CENTERS["Bengaluru"])
    db.add(
        Address(
            user_id=user.id,
            label="Home",
            line1=f"Central Avenue, {payload.city}",
            city=payload.city,
            lat=lat,
            lng=lng,
            is_default=True,
        )
    )
    await db.commit()
    full_user = await _load_full_user(db, user.id)
    token, expires_in = create_access_token(full_user.id, full_user.email, is_eval=False)
    return {"access_token": token, "token_type": "bearer", "expires_in": expires_in, "user": serialize_user(full_user)}


@router.post("/auth/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    email_norm = payload.email.strip().lower()
    res = await db.execute(
        select(User)
        .options(selectinload(User.profile), selectinload(User.addresses))
        .where(User.email == email_norm)
    )
    user = res.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token, expires_in = create_access_token(user.id, user.email, is_eval=user.is_eval)
    return {"access_token": token, "token_type": "bearer", "expires_in": expires_in, "user": serialize_user(user)}


@router.get("/auth/me")
async def get_me(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    full_user = await _load_full_user(db, current_user.id)
    return serialize_user(full_user)


@router.post("/eval/token", response_model=TokenResponse)
async def issue_eval_token(payload: EvalTokenRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Mandatory evaluation endpoint.

    Creates or updates an isolated test user with the specified dietary profile,
    allergens, city, and budget, ensures a default city address exists, and
    returns a signed Bearer JWT usable with both the Commerce API and MCP server.
    """
    email = (payload.email or f"eval_{secrets.token_hex(6)}@twiggygenie.eval").strip().lower()
    clean_allergens = sorted({a.strip().lower().replace(" ", "_") for a in payload.allergens if a and a.strip()})
    city = payload.city if payload.city in CITY_CENTERS else "Bengaluru"
    lat, lng = CITY_CENTERS[city]

    res = await db.execute(
        select(User)
        .options(selectinload(User.profile), selectinload(User.addresses))
        .where(User.email == email)
    )
    user = res.scalar_one_or_none()

    if user is None:
        user = User(
            email=email,
            full_name=payload.full_name,
            password_hash=hash_password(secrets.token_urlsafe(16)),
            is_eval=True,
        )
        db.add(user)
        await db.flush()
        db.add(
            UserProfile(
                user_id=user.id,
                diet=payload.diet,
                allergens=clean_allergens,
                default_budget=payload.budget,
                max_spice_level=payload.max_spice_level,
                preferred_city=city,
            )
        )
        db.add(
            Address(
                user_id=user.id,
                label=f"Eval Address ({city})",
                line1=f"Evaluation Hub, {city}",
                city=city,
                lat=lat,
                lng=lng,
                is_default=True,
            )
        )
    else:
        if not user.is_eval:
            raise HTTPException(
                status_code=403,
                detail="POST /api/eval/token cannot mint tokens for non-evaluation user accounts.",
            )
        user.full_name = payload.full_name
        if user.profile:
            user.profile.diet = payload.diet
            user.profile.allergens = clean_allergens
            user.profile.default_budget = payload.budget
            user.profile.max_spice_level = payload.max_spice_level
            user.profile.preferred_city = city
        else:
            db.add(
                UserProfile(
                    user_id=user.id,
                    diet=payload.diet,
                    allergens=clean_allergens,
                    default_budget=payload.budget,
                    max_spice_level=payload.max_spice_level,
                    preferred_city=city,
                )
            )
        # Update default address to requested eval city
        for a in user.addresses:
            a.is_default = False
        matching = next((a for a in user.addresses if a.city.lower() == city.lower()), None)
        if matching:
            matching.is_default = True
        else:
            db.add(
                Address(
                    user_id=user.id,
                    label=f"Eval Address ({city})",
                    line1=f"Evaluation Hub, {city}",
                    city=city,
                    lat=lat,
                    lng=lng,
                    is_default=True,
                )
            )

        if payload.reset_state:
            cart_res = await db.execute(select(Cart).where(Cart.user_id == user.id))
            cart = cart_res.scalar_one_or_none()
            if cart:
                await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
                cart.restaurant_id = None
            await db.execute(delete(Conversation).where(Conversation.user_id == user.id))
            # Clear unconsumed confirmations without touching consumed order references
            await db.execute(
                delete(OrderConfirmation).where(
                    OrderConfirmation.user_id == user.id,
                    OrderConfirmation.order_id.is_(None),
                )
            )

    await db.commit()
    full_user = await _load_full_user(db, user.id)
    token, expires_in = create_access_token(full_user.id, full_user.email, is_eval=True)
    return {"access_token": token, "token_type": "bearer", "expires_in": expires_in, "user": serialize_user(full_user)}
