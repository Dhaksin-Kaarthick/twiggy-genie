from __future__ import annotations

import asyncio
import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal, get_db
from app.models import User
from app.schemas import CancelOrderRequest, PlaceOrderRequest, PreviewOrderRequest
from app.security import decode_access_token, get_current_user, get_current_user_with_context
from app.services import commerce
from app.services.commerce import CommerceError
from app.services.events import order_event_hub

router = APIRouter(prefix="/api", tags=["orders"])


@router.post("/orders/preview")
async def preview_order_endpoint(
    payload: PreviewOrderRequest,
    current_user: User = Depends(get_current_user_with_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await commerce.preview_order(
            db,
            user_id=current_user.id,
            address_id=payload.address_id,
            enforce_budget=payload.enforce_budget,
            allow_over_budget=payload.allow_over_budget,
            max_total=payload.max_total,
            preloaded_user=current_user,
        )
    except CommerceError as exc:
        detail = {"code": exc.code, "message": exc.message}
        if exc.details:
            detail["details"] = exc.details
        raise HTTPException(status_code=exc.status_code, detail=detail)


@router.post("/orders", status_code=201)
async def place_order_endpoint(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user_with_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await commerce.place_order(
            db,
            user_id=current_user.id,
            confirmation_id=payload.confirmation_id,
            high_value_confirmed=payload.high_value_confirmed,
            preloaded_user=current_user,
        )
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.get("/orders")
async def list_orders_endpoint(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await commerce.list_orders(db, current_user.id)


@router.get("/checkouts")
async def list_checkouts_endpoint(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    return await commerce.list_checkouts(db, current_user.id)


@router.get("/orders/{order_id}")
async def get_order_endpoint(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await commerce.track_order(db, current_user.id, order_id)
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.post("/orders/{order_id}/cancel")
async def cancel_order_endpoint(
    order_id: str,
    payload: CancelOrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await commerce.cancel_order(db, current_user.id, order_id, payload.reason)
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


async def _resolve_sse_user_id(token: Optional[str]) -> str:
    if not token:
        raise HTTPException(status_code=401, detail="Missing token query parameter for SSE stream")
    payload = decode_access_token(token)
    uid = payload.get("sub")
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(User.id).where(User.id == uid))
        if res.scalar_one_or_none() is None:
            raise HTTPException(status_code=401, detail="Invalid user token")
    return str(uid)


@router.get("/events/orders")
async def stream_user_orders(token: Optional[str] = Query(default=None)):
    """Server-Sent Events stream for all live order updates scoped to authenticated user."""
    user_id = await _resolve_sse_user_id(token)
    queue = order_event_hub.subscribe(user_id)

    async def event_generator():
        try:
            yield f"data: {json.dumps({'type': 'connected', 'user_id': user_id})}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            order_event_hub.unsubscribe(user_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/orders/{order_id}/events")
async def stream_single_order(order_id: str, token: Optional[str] = Query(default=None)):
    user_id = await _resolve_sse_user_id(token)
    async with AsyncSessionLocal() as db:
        try:
            initial = await commerce.track_order(db, user_id, order_id)
        except CommerceError as exc:
            raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})

    queue = order_event_hub.subscribe(user_id)
    target_id = initial["id"]

    async def event_generator():
        try:
            yield f"data: {json.dumps({'type': 'order_status', 'order_id': target_id, 'status': initial['status'], 'order': initial})}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    if event.get("order_id") == target_id:
                        yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            order_event_hub.unsubscribe(user_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
