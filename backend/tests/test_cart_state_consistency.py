"""Regression tests for cart-state consistency and single-restaurant enforcement.

Covers:
1. Empty -> add Restaurant A (R031/D0764) -> GET cart matches -> Restaurant B blocked (409 DIFFERENT_RESTAURANT)
   -> DELETE /api/cart -> GET empty -> add Restaurant B succeeds -> DELETE /api/cart/items/{id} -> add A succeeds.
2. Re-login (fresh JWT) reflects exact persisted database cart state.
3. Concurrent add_to_cart + clear_cart never leaves cart.restaurant_id inconsistent with cart_items.
4. Two authenticated users remain strictly isolated across simultaneous carts.
"""
from __future__ import annotations

import asyncio
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.database import AsyncSessionLocal
from app.main import app
from app.models import Cart, CartItem, User


@pytest.mark.asyncio
async def test_cart_clear_and_switch_restaurants_consistent():
    tag = uuid.uuid4().hex[:8]
    email = f"cart_switch_{tag}@twiggygenie.eval"
    password = "SafePassword123!"
    uid: str | None = None

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            reg = await client.post(
                "/api/auth/register",
                json={
                    "email": email,
                    "password": password,
                    "full_name": "Cart Switch User",
                    "diet": "nonveg",
                    "allergens": [],
                    "city": "Bengaluru",
                    "default_budget": 2000,
                },
            )
            assert reg.status_code == 201, reg.text
            uid = reg.json()["user"]["id"]
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

            # Start empty
            empty = await client.get("/api/cart", headers=headers)
            assert empty.status_code == 200
            assert empty.json()["item_count"] == 0
            assert empty.json()["restaurant"] is None

            # Pick Restaurant A (R031 / Biryani Express 31) and Restaurant B (R001)
            menu_a = await client.get("/api/restaurants/R031/menu", headers=headers)
            assert menu_a.status_code == 200 and menu_a.json()["dishes"]
            dish_a = menu_a.json()["dishes"][0]

            menu_b = await client.get("/api/restaurants/R001/menu", headers=headers)
            assert menu_b.status_code == 200 and menu_b.json()["dishes"]
            dish_b = menu_b.json()["dishes"][0]

            # Add item from Restaurant A
            add_a = await client.post("/api/cart/items", headers=headers, json={"dish_id": dish_a["id"], "quantity": 1})
            assert add_a.status_code == 200, add_a.text
            assert add_a.json()["restaurant"]["id"] == "R031"
            assert add_a.json()["item_count"] == 1

            # GET cart reflects Restaurant A
            get_a = await client.get("/api/cart", headers=headers)
            assert get_a.status_code == 200
            assert get_a.json()["restaurant"]["id"] == "R031"
            assert get_a.json()["item_count"] == 1

            # Re-login (fresh JWT) still returns Restaurant A cart
            login = await client.post("/api/auth/login", json={"email": email, "password": password})
            assert login.status_code == 200
            fresh_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            get_relogin = await client.get("/api/cart", headers=fresh_headers)
            assert get_relogin.status_code == 200
            assert get_relogin.json()["restaurant"]["id"] == "R031"
            assert get_relogin.json()["item_count"] == 1

            # Adding from Restaurant B is rejected with DIFFERENT_RESTAURANT
            conflict = await client.post("/api/cart/items", headers=fresh_headers, json={"dish_id": dish_b["id"], "quantity": 1})
            assert conflict.status_code == 409
            assert conflict.json()["detail"]["code"] == "DIFFERENT_RESTAURANT"

            # Clear cart via API
            cleared = await client.delete("/api/cart", headers=fresh_headers)
            assert cleared.status_code == 200
            assert cleared.json()["item_count"] == 0
            assert cleared.json()["restaurant"] is None

            # Verify backend returns zero items and DB restaurant_id is cleared
            get_cleared = await client.get("/api/cart", headers=fresh_headers)
            assert get_cleared.status_code == 200
            assert get_cleared.json()["item_count"] == 0
            assert get_cleared.json()["restaurant"] is None

            async with AsyncSessionLocal() as db:
                db_cart = (await db.execute(select(Cart).where(Cart.user_id == uid))).scalar_one()
                assert db_cart.restaurant_id is None
                db_items = (await db.execute(select(CartItem).where(CartItem.cart_id == db_cart.id))).scalars().all()
                assert db_items == []

            # Add item from Restaurant B now succeeds and holds only B
            add_b = await client.post("/api/cart/items", headers=fresh_headers, json={"dish_id": dish_b["id"], "quantity": 1})
            assert add_b.status_code == 200, add_b.text
            assert add_b.json()["restaurant"]["id"] == "R001"
            assert add_b.json()["item_count"] == 1
            assert [i["dish_id"] for i in add_b.json()["items"]] == [dish_b["id"]]

            # Removing last item via DELETE /items/{id} also unlocks Restaurant A
            rm_b = await client.delete(f"/api/cart/items/{dish_b['id']}", headers=fresh_headers)
            assert rm_b.status_code == 200
            assert rm_b.json()["item_count"] == 0
            assert rm_b.json()["restaurant"] is None

            add_a2 = await client.post("/api/cart/items", headers=fresh_headers, json={"dish_id": dish_a["id"], "quantity": 1})
            assert add_a2.status_code == 200
            assert add_a2.json()["restaurant"]["id"] == "R031"
    finally:
        if uid:
            async with AsyncSessionLocal() as db:
                await db.execute(delete(User).where(User.id == uid))
                await db.commit()


@pytest.mark.asyncio
async def test_concurrent_add_and_clear_keeps_cart_invariant_and_users_isolated():
    tag = uuid.uuid4().hex[:8]
    email_a = f"cart_iso_a_{tag}@twiggygenie.eval"
    email_b = f"cart_iso_b_{tag}@twiggygenie.eval"
    created: list[str] = []

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ra = await client.post(
                "/api/auth/register",
                json={"email": email_a, "password": "SafePassword123!", "full_name": "Iso A", "diet": "nonveg", "allergens": [], "city": "Bengaluru"},
            )
            rb = await client.post(
                "/api/auth/register",
                json={"email": email_b, "password": "SafePassword456!", "full_name": "Iso B", "diet": "nonveg", "allergens": [], "city": "Bengaluru"},
            )
            assert ra.status_code == 201 and rb.status_code == 201
            uid_a, uid_b = ra.json()["user"]["id"], rb.json()["user"]["id"]
            created.extend([uid_a, uid_b])
            hdr_a = {"Authorization": f"Bearer {ra.json()['access_token']}"}
            hdr_b = {"Authorization": f"Bearer {rb.json()['access_token']}"}

            menu_a = await client.get("/api/restaurants/R031/menu", headers=hdr_a)
            menu_b = await client.get("/api/restaurants/R001/menu", headers=hdr_b)
            dish_a = menu_a.json()["dishes"][0]["id"]
            dish_b = menu_b.json()["dishes"][0]["id"]

            # User A adds R031; User B adds R001 simultaneously — zero cross-user interference
            res_a, res_b = await asyncio.gather(
                client.post("/api/cart/items", headers=hdr_a, json={"dish_id": dish_a, "quantity": 1}),
                client.post("/api/cart/items", headers=hdr_b, json={"dish_id": dish_b, "quantity": 1}),
            )
            assert res_a.status_code == 200 and res_a.json()["restaurant"]["id"] == "R031"
            assert res_b.status_code == 200 and res_b.json()["restaurant"]["id"] == "R001"

            # Concurrent clear_cart + add_to_cart on User A preserves restaurant_id/items invariant
            c_res = await asyncio.gather(
                client.delete("/api/cart", headers=hdr_a),
                client.post("/api/cart/items", headers=hdr_a, json={"dish_id": dish_a, "quantity": 1}),
                client.post("/api/cart/items", headers=hdr_a, json={"dish_id": dish_a, "quantity": 1}),
            )
            assert all(r.status_code == 200 for r in c_res)

            # Invariant check: if items exist, restaurant_id matches R031; if empty, restaurant_id is None
            final_a = await client.get("/api/cart", headers=hdr_a)
            assert final_a.status_code == 200
            data_a = final_a.json()
            async with AsyncSessionLocal() as db:
                db_cart = (await db.execute(select(Cart).where(Cart.user_id == uid_a))).scalar_one()
                db_items = (await db.execute(select(CartItem).where(CartItem.cart_id == db_cart.id))).scalars().all()
                if db_items:
                    assert db_cart.restaurant_id == "R031"
                    assert data_a["restaurant"]["id"] == "R031"
                    assert data_a["item_count"] == sum(i.quantity for i in db_items)
                else:
                    assert db_cart.restaurant_id is None
                    assert data_a["restaurant"] is None
                    assert data_a["item_count"] == 0

            # User B's cart remained untouched
            final_b = await client.get("/api/cart", headers=hdr_b)
            assert final_b.status_code == 200
            assert final_b.json()["restaurant"]["id"] == "R001"
            assert final_b.json()["item_count"] == 1
    finally:
        if created:
            async with AsyncSessionLocal() as db:
                await db.execute(delete(User).where(User.id.in_(created)))
                await db.commit()
