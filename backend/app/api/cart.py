from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.schemas import AddToCartRequest, UpdateCartItemRequest
from app.security import get_current_user_with_context
from app.services import commerce
from app.services.commerce import CommerceError

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
async def get_cart(current_user: User = Depends(get_current_user_with_context), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await commerce.view_cart(db, current_user.id, preloaded_user=current_user)


@router.post("/items")
async def add_cart_item(
    payload: AddToCartRequest,
    current_user: User = Depends(get_current_user_with_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await commerce.add_to_cart(
            db,
            user_id=current_user.id,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
            operation=payload.operation,
            override_safety=payload.override_safety,
            max_total=payload.max_total,
            enforce_budget=payload.enforce_budget,
            preloaded_user=current_user,
        )
    except CommerceError as exc:
        detail = {"code": exc.code, "message": exc.message}
        if exc.details:
            detail["details"] = exc.details
        raise HTTPException(status_code=exc.status_code, detail=detail)


@router.patch("/items/{dish_id}")
async def patch_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user_with_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await commerce.update_cart_item(
            db,
            current_user.id,
            dish_id,
            payload.quantity,
            max_total=payload.max_total,
            enforce_budget=payload.enforce_budget,
            preloaded_user=current_user,
        )
    except CommerceError as exc:
        detail = {"code": exc.code, "message": exc.message}
        if exc.details:
            detail["details"] = exc.details
        raise HTTPException(status_code=exc.status_code, detail=detail)


@router.delete("/items/{dish_id}")
async def remove_cart_item(
    dish_id: str,
    current_user: User = Depends(get_current_user_with_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await commerce.update_cart_item(
            db,
            current_user.id,
            dish_id,
            0,
            preloaded_user=current_user,
        )
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.delete("")
async def empty_cart(current_user: User = Depends(get_current_user_with_context), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await commerce.clear_cart(db, current_user.id, preloaded_user=current_user)
