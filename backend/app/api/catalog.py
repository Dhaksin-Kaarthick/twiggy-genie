from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Dish, Restaurant, User
from app.security import get_current_user
from app.services import commerce
from app.services.commerce import CommerceError

router = APIRouter(prefix="/api", tags=["catalog"])


@router.get("/restaurants/stats")
async def catalog_stats(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    total_r = (await db.execute(select(func.count(Restaurant.id)))).scalar_one()
    open_r = (await db.execute(select(func.count(Restaurant.id)).where(Restaurant.is_open.is_(True)))).scalar_one()
    total_d = (await db.execute(select(func.count(Dish.id)))).scalar_one()
    jain_d = (await db.execute(select(func.count(Dish.id)).where(Dish.jain_friendly.is_(True)))).scalar_one()
    cities = [r[0] for r in (await db.execute(select(Restaurant.city).distinct().order_by(Restaurant.city))).all()]
    cuisines = [r[0] for r in (await db.execute(select(Restaurant.cuisine).distinct().order_by(Restaurant.cuisine))).all()]
    return {
        "total_restaurants": total_r,
        "open_restaurants": open_r,
        "closed_restaurants": total_r - open_r,
        "total_dishes": total_d,
        "jain_dishes": jain_d,
        "cities": cities,
        "cuisines": cuisines,
    }


@router.get("/restaurants")
async def list_restaurants(
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    query: Optional[str] = None,
    diet: Optional[str] = None,
    max_price: Optional[int] = None,
    min_rating: Optional[float] = None,
    only_open: bool = False,
    min_spice: Optional[int] = None,
    max_eta_minutes: Optional[int] = None,
    limit: int = Query(default=24, ge=1, le=120),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await commerce.search_restaurants(
        db=db,
        user_id=current_user.id,
        city=city,
        cuisine=cuisine,
        query=query,
        diet=diet,
        max_price=max_price,
        min_rating=min_rating,
        only_open=only_open,
        min_spice=min_spice,
        max_eta_minutes=max_eta_minutes,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu")
async def restaurant_menu(
    restaurant_id: str,
    diet: Optional[str] = None,
    max_price: Optional[int] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    search: Optional[str] = None,
    only_safe: bool = False,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await commerce.get_menu(
            db=db,
            user_id=current_user.id,
            restaurant_id=restaurant_id,
            diet=diet,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            search=search,
            only_safe=only_safe,
        )
    except CommerceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})
