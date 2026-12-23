"""Group ordering REST & SSE endpoints.

Supports authenticated hosts/participants (Bearer JWT) AND isolated guest
participants (X-Group-Guest-Token). Guests never gain access to any owner
account, saved address line, or order history endpoint.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.database import AsyncSessionLocal, get_db
from app.models import Dish, Restaurant, User
from app.schemas import (
    GroupCreateRequest,
    GroupItemRequest,
    GroupJoinRequest,
    GroupPlaceOrderRequest,
    GroupPreviewRequest,
)
from app.security import bearer_scheme, decode_access_token, get_current_user_with_context
from app.services import commerce, groups
from app.services.commerce import CommerceError
from app.services.events import order_event_hub

router = APIRouter(prefix="/api/groups", tags=["groups"])


async def _optional_auth_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    try:
        payload = decode_access_token(credentials.credentials)
    except HTTPException:
        return None
    uid = payload.get("sub")
    if not uid:
        return None
    res = await db.execute(
        select(User).options(joinedload(User.profile), selectinload(User.addresses)).where(User.id == uid)
    )
    return res.unique().scalar_one_or_none()


def _rate_key(request: Request, invite_token: str) -> str:
    ip = request.client.host if request.client else "unknown"
    return f"{ip}:{invite_token[:12]}"


@router.post("", status_code=201)
async def create_group_endpoint(
    payload: GroupCreateRequest,
    current_user: User = Depends(get_current_user_with_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await groups.create_group(
            db,
            owner=current_user,
            title=payload.title,
            city=payload.city,
            budget_limit=payload.budget_limit,
            expires_in_minutes=payload.expires_in_minutes,
            address_id=payload.address_id,
        )
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.get("")
async def list_groups_endpoint(
    current_user: User = Depends(get_current_user_with_context),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await groups.list_user_groups(db, current_user)


@router.get("/{invite_token}")
async def get_group_endpoint(
    invite_token: str,
    auth_user: Optional[User] = Depends(_optional_auth_user),
    x_group_guest_token: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await groups.get_group(db, invite_token, auth_user=auth_user, guest_token=x_group_guest_token)
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.post("/{invite_token}/join")
async def join_group_endpoint(
    invite_token: str,
    payload: GroupJoinRequest,
    request: Request,
    auth_user: Optional[User] = Depends(_optional_auth_user),
    x_group_guest_token: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        groups.group_rate_limiter.check(_rate_key(request, invite_token))
        return await groups.join_group(
            db,
            invite_token=invite_token,
            display_name=payload.display_name,
            diet=payload.diet,
            allergens=payload.allergens,
            auth_user=auth_user,
            guest_token=x_group_guest_token,
        )
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.post("/{invite_token}/leave")
async def leave_group_endpoint(
    invite_token: str,
    auth_user: Optional[User] = Depends(_optional_auth_user),
    x_group_guest_token: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await groups.leave_group(db, invite_token, auth_user=auth_user, guest_token=x_group_guest_token)
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.post("/{invite_token}/items")
async def add_group_item_endpoint(
    invite_token: str,
    payload: GroupItemRequest,
    request: Request,
    auth_user: Optional[User] = Depends(_optional_auth_user),
    x_group_guest_token: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        groups.group_rate_limiter.check(_rate_key(request, invite_token))
        return await groups.add_or_update_group_item(
            db,
            invite_token=invite_token,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
            operation=payload.operation,
            auth_user=auth_user,
            guest_token=x_group_guest_token,
            item_id=payload.item_id,
        )
    except CommerceError as exc:
        detail: dict[str, Any] = {"code": exc.code, "message": exc.message}
        if exc.details:
            detail["details"] = exc.details
        raise HTTPException(status_code=exc.status_code, detail=detail)


@router.delete("/{invite_token}/items/{item_id}")
async def remove_group_item_endpoint(
    invite_token: str,
    item_id: str,
    request: Request,
    auth_user: Optional[User] = Depends(_optional_auth_user),
    x_group_guest_token: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        groups.group_rate_limiter.check(_rate_key(request, invite_token))
        return await groups.add_or_update_group_item(
            db,
            invite_token=invite_token,
            dish_id="",
            quantity=0,
            operation="remove",
            auth_user=auth_user,
            guest_token=x_group_guest_token,
            item_id=item_id,
        )
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.get("/{invite_token}/catalog")
async def group_catalog_endpoint(
    invite_token: str,
    query: Optional[str] = None,
    auth_user: Optional[User] = Depends(_optional_auth_user),
    x_group_guest_token: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Participant-scoped dish discovery inside the group's city (safe for guests)."""
    try:
        grp = await groups.get_group(db, invite_token, auth_user=auth_user, guest_token=x_group_guest_token)
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})

    viewer = grp.get("viewer") or {"diet": "veg", "allergens": []}
    stmt = (
        select(Dish)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .options(joinedload(Dish.restaurant))
        .where(Restaurant.city == grp["city"], Restaurant.is_open.is_(True))
    )
    if query and query.strip():
        q = f"%{query.strip().lower()}%"
        stmt = stmt.where((Dish.name.ilike(q)) | (Restaurant.name.ilike(q)) | (Restaurant.cuisine.ilike(q)))
    stmt = stmt.order_by(Dish.rating.desc()).limit(60)
    res = await db.execute(stmt)
    dishes = res.unique().scalars().all()
    prof = groups._pseudo_profile(viewer["diet"], viewer["allergens"], grp.get("budget_limit"), grp["city"])
    out = []
    for d in dishes:
        sd = commerce._serialize_dish(d, prof)
        sd["restaurant_name"] = d.restaurant.name
        sd["cuisine"] = d.restaurant.cuisine
        out.append(sd)
    return {"city": grp["city"], "viewer_diet": viewer["diet"], "viewer_allergens": viewer["allergens"], "dishes": out}


@router.post("/{invite_token}/preview")
async def preview_group_endpoint(
    invite_token: str,
    payload: GroupPreviewRequest,
    current_user: User = Depends(get_current_user_with_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await groups.preview_group_checkout(
            db,
            invite_token=invite_token,
            owner=current_user,
            address_id=payload.address_id,
            allow_over_budget=payload.allow_over_budget,
        )
    except CommerceError as exc:
        detail: dict[str, Any] = {"code": exc.code, "message": exc.message}
        if exc.details:
            detail["details"] = exc.details
        raise HTTPException(status_code=exc.status_code, detail=detail)


@router.post("/{invite_token}/checkout", status_code=201)
async def place_group_endpoint(
    invite_token: str,
    payload: GroupPlaceOrderRequest,
    current_user: User = Depends(get_current_user_with_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await groups.place_group_checkout(
            db,
            invite_token=invite_token,
            owner=current_user,
            confirmation_id=payload.confirmation_id,
            high_value_confirmed=payload.high_value_confirmed,
        )
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.get("/{invite_token}/events")
async def stream_group_events(invite_token: str):
    """SSE stream broadcasting redacted live-update pings (never leaks participant PII/allergens)."""
    async with AsyncSessionLocal() as db:
        try:
            initial = await groups.get_group(db, invite_token)
        except CommerceError as exc:
            raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})

    channel = groups.group_event_channel(initial["group_id"])
    queue = order_event_hub.subscribe(channel)

    async def event_gen():
        try:
            yield f"data: {json.dumps({'type': 'group_connected', 'group_id': initial['group_id'], 'status': initial['status'], 'item_count': initial['item_count']})}\n\n"
            while True:
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=15.0)
                    # Broadcast minimal ping so clients re-fetch with their own auth/guest token
                    safe_evt = {
                        "type": evt.get("type", "group_updated"),
                        "group_id": (evt.get("group") or {}).get("group_id", initial["group_id"]),
                        "status": (evt.get("group") or {}).get("status"),
                        "item_count": (evt.get("group") or {}).get("item_count"),
                        "participant_count": (evt.get("group") or {}).get("participant_count"),
                        "group": True,
                    }
                    yield f"data: {json.dumps(safe_evt)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            order_event_hub.unsubscribe(channel, queue)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )
