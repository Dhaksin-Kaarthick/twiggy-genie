from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Address, User, UserProfile
from app.schemas import AddressCreateRequest, ProfileUpdateRequest
from app.security import get_current_user
from app.services.eta import CITY_CENTERS

router = APIRouter(prefix="/api", tags=["profile"])


@router.get("/profile")
async def get_profile(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    res = await db.execute(select(UserProfile).where(UserProfile.user_id == current_user.id))
    profile = res.scalar_one_or_none()
    if profile is None:
        profile = UserProfile(user_id=current_user.id, diet="nonveg", allergens=[], preferred_city="Bengaluru")
        db.add(profile)
        await db.commit()
        await db.refresh(profile)
    return {
        "diet": profile.diet,
        "allergens": list(profile.allergens or []),
        "default_budget": profile.default_budget,
        "max_spice_level": profile.max_spice_level,
        "preferred_city": profile.preferred_city,
    }


@router.put("/profile")
async def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(UserProfile).where(UserProfile.user_id == current_user.id))
    profile = res.scalar_one_or_none()
    if profile is None:
        profile = UserProfile(user_id=current_user.id, diet="nonveg", allergens=[], preferred_city="Bengaluru")
        db.add(profile)

    if payload.diet is not None:
        profile.diet = payload.diet
    if payload.allergens is not None:
        profile.allergens = payload.allergens
    if payload.default_budget is not None:
        profile.default_budget = None if payload.default_budget == 0 else payload.default_budget
    if payload.max_spice_level is not None:
        profile.max_spice_level = payload.max_spice_level
    if payload.preferred_city is not None:
        profile.preferred_city = payload.preferred_city
        # Keep default address aligned when switching cities if a matching city address exists
        addr_res = await db.execute(select(Address).where(Address.user_id == current_user.id))
        addrs = addr_res.scalars().all()
        matching = next((a for a in addrs if a.city.lower() == payload.preferred_city.lower()), None)
        if matching:
            for a in addrs:
                a.is_default = (a.id == matching.id)
        elif payload.preferred_city in CITY_CENTERS:
            for a in addrs:
                a.is_default = False
            lat, lng = CITY_CENTERS[payload.preferred_city]
            db.add(
                Address(
                    user_id=current_user.id,
                    label=f"Home ({payload.preferred_city})",
                    line1=f"Central Avenue, {payload.preferred_city}",
                    city=payload.preferred_city,
                    lat=lat,
                    lng=lng,
                    is_default=True,
                )
            )

    await db.commit()
    await db.refresh(profile)
    return {
        "diet": profile.diet,
        "allergens": list(profile.allergens or []),
        "default_budget": profile.default_budget,
        "max_spice_level": profile.max_spice_level,
        "preferred_city": profile.preferred_city,
    }


@router.get("/addresses")
async def list_addresses(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    res = await db.execute(select(Address).where(Address.user_id == current_user.id).order_by(Address.is_default.desc(), Address.created_at.asc()))
    return [
        {
            "id": a.id,
            "label": a.label,
            "line1": a.line1,
            "city": a.city,
            "lat": a.lat,
            "lng": a.lng,
            "is_default": a.is_default,
        }
        for a in res.scalars().all()
    ]


@router.post("/addresses", status_code=status.HTTP_201_CREATED)
async def create_address(
    payload: AddressCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if payload.is_default:
        await db.execute(update(Address).where(Address.user_id == current_user.id).values(is_default=False))
    addr = Address(
        user_id=current_user.id,
        label=payload.label,
        line1=payload.line1,
        city=payload.city,
        lat=payload.lat,
        lng=payload.lng,
        is_default=payload.is_default,
    )
    db.add(addr)
    await db.commit()
    await db.refresh(addr)
    return {
        "id": addr.id,
        "label": addr.label,
        "line1": addr.line1,
        "city": addr.city,
        "lat": addr.lat,
        "lng": addr.lng,
        "is_default": addr.is_default,
    }


@router.delete("/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def delete_address(
    address_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    res = await db.execute(select(Address).where(Address.id == address_id, Address.user_id == current_user.id))
    addr = res.scalar_one_or_none()
    if addr is None:
        raise HTTPException(status_code=404, detail="Address not found")
    await db.delete(addr)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
