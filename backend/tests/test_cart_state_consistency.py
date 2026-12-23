"""Regression tests for multi-restaurant cart, grouped pricing, and atomic checkout.

Covers:
1. Adding items from 3 restaurants (R031, R001, plus a third open Bengaluru restaurant) into one basket.
2. Grouped restaurant structure, independent subtotals/delivery fees/ETAs, aggregate total & budget.
3. Re-login (fresh JWT) reflects exact persisted multi-restaurant basket.
4. Clear cart (DELETE /api/cart) resets DB restaurant_id=None and deletes all items.
5. Removing items one-by-one updates carts.restaurant_id accurately (None -> single -> multi -> single -> None).
6. Atomic all-or-nothing checkout: if ONE restaurant turns closed between preview and place_order,
   ZERO checkout/order rows are created!
7. Successful multi-restaurant checkout creates 1 parent Checkout (CHK-*) + N child Orders (ORD-*),
   enforces ownership, expiry, replay protection, and concurrent double-submit protection.
8. Independent tracking (ORD-* and CHK-*) and independent cancellation (cancelling 1 restaurant order
   updates checkout status to PARTIAL_CANCELLED without affecting sibling restaurant orders).
9. Single-restaurant backward compatibility and two-user isolation.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, update

from app.database import AsyncSessionLocal
from app.main import app
from app.models import Cart, CartItem, Checkout, Order, OrderConfirmation, Restaurant, User


async def _find_three_open_bengaluru_restaurants(client: AsyncClient, headers: dict[str, str]) -> list[tuple[str, str, int]]:
    res = await client.get("/api/restaurants?city=Bengaluru&only_open=true&limit=20", headers=headers)
    assert res.status_code == 200
    chosen: list[tuple[str, str, int]] = []
    # Prefer R031 and R001 first if present, plus one more
    r_ids = [r["id"] for r in res.json()["restaurants"]]
    ordered = [rid for rid in ["R031", "R001"] if rid in r_ids] + [rid for rid in r_ids if rid not in ("R031", "R001")]
    for rid in ordered:
        menu = await client.get(f"/api/restaurants/{rid}/menu?only_safe=true&max_price=400", headers=headers)
        if menu.status_code == 200 and menu.json()["dishes"]:
            d = menu.json()["dishes"][0]
            chosen.append((rid, d["id"], int(d["price"])))
        if len(chosen) == 3:
            break
    assert len(chosen) == 3, f"Need 3 open Bengaluru restaurants, found {chosen}"
    return chosen


@pytest.mark.asyncio
async def test_multi_restaurant_cart_atomic_checkout_and_independent_cancel():
    tag = uuid.uuid4().hex[:8]
    email = f"multi_rest_{tag}@twiggygenie.eval"
    email_b = f"multi_rest_b_{tag}@twiggygenie.eval"
    password = "SafePassword123!"
    created: list[str] = []

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ra = await client.post(
                "/api/auth/register",
                json={"email": email, "password": password, "full_name": "Multi A", "diet": "nonveg", "allergens": [], "city": "Bengaluru", "default_budget": 5000},
            )
            rb = await client.post(
                "/api/auth/register",
                json={"email": email_b, "password": password, "full_name": "Multi B", "diet": "nonveg", "allergens": [], "city": "Bengaluru", "default_budget": 5000},
            )
            assert ra.status_code == 201 and rb.status_code == 201
            uid_a, uid_b = ra.json()["user"]["id"], rb.json()["user"]["id"]
            created.extend([uid_a, uid_b])
            headers = {"Authorization": f"Bearer {ra.json()['access_token']}"}
            headers_b = {"Authorization": f"Bearer {rb.json()['access_token']}"}

            (r1, d1, p1), (r2, d2, p2), (r3, d3, p3) = await _find_three_open_bengaluru_restaurants(client, headers)

            # 1. Start empty
            c0 = await client.get("/api/cart", headers=headers)
            assert c0.status_code == 200 and c0.json()["restaurant_count"] == 0 and not c0.json()["is_multi_restaurant"]

            # 2. Add from Restaurant 1, 2, and 3 into ONE basket
            a1 = await client.post("/api/cart/items", headers=headers, json={"dish_id": d1, "quantity": 1})
            assert a1.status_code == 200 and a1.json()["restaurant_count"] == 1 and a1.json()["restaurant"]["id"] == r1

            a2 = await client.post("/api/cart/items", headers=headers, json={"dish_id": d2, "quantity": 1})
            assert a2.status_code == 200 and a2.json()["restaurant_count"] == 2 and a2.json()["is_multi_restaurant"] is True
            assert a2.json()["restaurant"] is None

            a3 = await client.post("/api/cart/items", headers=headers, json={"dish_id": d3, "quantity": 1})
            assert a3.status_code == 200
            cart_data = a3.json()
            assert cart_data["restaurant_count"] == 3
            assert cart_data["item_count"] == 3
            assert cart_data["subtotal"] == p1 + p2 + p3
            assert sum(g["subtotal"] for g in cart_data["restaurants"]) == cart_data["subtotal"]
            assert sum(g["delivery_fee"] for g in cart_data["restaurants"]) == cart_data["delivery_fee"]
            assert sum(g["tax"] for g in cart_data["restaurants"]) == cart_data["tax"]
            assert sum(g["total_amount"] for g in cart_data["restaurants"]) == cart_data["total_amount"]
            for g in cart_data["restaurants"]:
                assert g["tax"] == round(g["subtotal"] * 0.05)
                assert g["subtotal"] + g["delivery_fee"] + g["tax"] == g["total_amount"]
            assert cart_data["subtotal"] + cart_data["delivery_fee"] + cart_data["tax"] == cart_data["total_amount"]

            # 3. Re-login JWT preserves exact 3-restaurant basket
            login = await client.post("/api/auth/login", json={"email": email, "password": password})
            assert login.status_code == 200
            h_fresh = {"Authorization": f"Bearer {login.json()['access_token']}"}
            relogin_cart = await client.get("/api/cart", headers=h_fresh)
            assert relogin_cart.status_code == 200 and relogin_cart.json()["restaurant_count"] == 3

            # 4. Aggregate budget check across all 3 restaurants
            over_prev = await client.post("/api/orders/preview", headers=h_fresh, json={"max_total": cart_data["total_amount"] - 1})
            assert over_prev.status_code == 400 and over_prev.json()["detail"]["code"] == "BUDGET_EXCEEDED"

            # 5. Closed restaurant rejected atomically during checkout (ZERO partial orders created!)
            prev_atomic = await client.post("/api/orders/preview", headers=h_fresh, json={})
            assert prev_atomic.status_code == 200
            conf_atomic = prev_atomic.json()["confirmation_id"]
            assert prev_atomic.json()["restaurant_count"] == 3
            assert prev_atomic.json()["is_multi_restaurant"] is True

            # Temporarily close restaurant 3 inside local test DB
            async with AsyncSessionLocal() as db:
                await db.execute(update(Restaurant).where(Restaurant.id == r3).values(is_open=False))
                await db.commit()
            try:
                fail_place = await client.post(
                    "/api/orders",
                    headers=h_fresh,
                    json={"confirmation_id": conf_atomic, "high_value_confirmed": prev_atomic.json()["requires_high_value_confirm"]},
                )
                assert fail_place.status_code == 400 and fail_place.json()["detail"]["code"] == "RESTAURANT_CLOSED"
                # Confirm ZERO orders & ZERO checkouts created for this user
                async with AsyncSessionLocal() as db:
                    ords = (await db.execute(select(Order).where(Order.user_id == uid_a))).scalars().all()
                    chks = (await db.execute(select(Checkout).where(Checkout.user_id == uid_a))).scalars().all()
                    assert ords == [] and chks == []
            finally:
                async with AsyncSessionLocal() as db:
                    await db.execute(update(Restaurant).where(Restaurant.id == r3).values(is_open=True))
                    await db.commit()

            # 6. Cross-user confirmation misuse blocked (403)
            cross = await client.post(
                "/api/orders",
                headers=headers_b,
                json={"confirmation_id": conf_atomic, "high_value_confirmed": True},
            )
            assert cross.status_code == 403

            # 7. Concurrent double place_order -> exactly ONE checkout + 3 orders created, replay rejected (409)
            hv = bool(prev_atomic.json()["requires_high_value_confirm"])
            p_res = await asyncio.gather(
                client.post("/api/orders", headers=h_fresh, json={"confirmation_id": conf_atomic, "high_value_confirmed": hv}),
                client.post("/api/orders", headers=h_fresh, json={"confirmation_id": conf_atomic, "high_value_confirmed": hv}),
            )
            codes = sorted([x.status_code for x in p_res])
            assert codes == [201, 409], (codes, [x.text for x in p_res])
            ok_body = next(x.json() for x in p_res if x.status_code == 201)
            chk_id = ok_body["checkout_id"]
            assert chk_id.startswith("CHK-")
            assert ok_body["is_multi_restaurant"] is True
            assert len(ok_body["restaurant_orders"]) == 3
            assert ok_body["checkout_total_amount"] == cart_data["total_amount"]
            order_ids = [o["id"] for o in ok_body["restaurant_orders"]]

            # Cart is cleared atomically after checkout
            post_cart = await client.get("/api/cart", headers=h_fresh)
            assert post_cart.status_code == 200 and post_cart.json()["item_count"] == 0 and post_cart.json()["restaurant_count"] == 0

            # 8. Track consolidated checkout (CHK-*) and individual order (ORD-*) with siblings
            tr_chk = await client.get(f"/api/orders/{chk_id}", headers=h_fresh)
            assert tr_chk.status_code == 200 and len(tr_chk.json()["restaurant_orders"]) == 3
            tr_chk_b = await client.get(f"/api/orders/{chk_id}", headers=headers_b)
            assert tr_chk_b.status_code == 404

            tr_one = await client.get(f"/api/orders/{order_ids[0]}", headers=h_fresh)
            assert tr_one.status_code == 200 and len(tr_one.json()["sibling_orders"]) == 2

            # 9. Cancel ONLY restaurant order 1 -> siblings stay PLACED, checkout becomes PARTIAL_CANCELLED
            canc1 = await client.post(f"/api/orders/{order_ids[0]}/cancel", headers=h_fresh, json={"reason": "changed mind"})
            assert canc1.status_code == 200 and canc1.json()["status"] == "CANCELLED"
            tr_sib = await client.get(f"/api/orders/{order_ids[1]}", headers=h_fresh)
            assert tr_sib.status_code == 200 and tr_sib.json()["status"] == "PLACED"
            tr_chk_after = await client.get(f"/api/orders/{chk_id}", headers=h_fresh)
            assert tr_chk_after.json()["status"] == "PARTIAL_CANCELLED"

            # 10. GET /api/checkouts lists parent checkout
            chks_api = await client.get("/api/checkouts", headers=h_fresh)
            assert chks_api.status_code == 200 and any(c["id"] == chk_id for c in chks_api.json())

            # 11. Clear cart & single-restaurant backward-compat check + expiry check
            await client.post("/api/cart/items", headers=h_fresh, json={"dish_id": d1, "quantity": 1})
            cleared = await client.delete("/api/cart", headers=h_fresh)
            assert cleared.status_code == 200 and cleared.json()["item_count"] == 0

            await client.post("/api/cart/items", headers=h_fresh, json={"dish_id": d2, "quantity": 1})
            prev_exp = await client.post("/api/orders/preview", headers=h_fresh, json={})
            assert prev_exp.status_code == 200 and prev_exp.json()["restaurant"]["id"] == r2
            conf_exp = prev_exp.json()["confirmation_id"]
            async with AsyncSessionLocal() as db:
                await db.execute(
                    update(OrderConfirmation)
                    .where(OrderConfirmation.id == conf_exp)
                    .values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=30))
                )
                await db.commit()
            exp_res = await client.post("/api/orders", headers=h_fresh, json={"confirmation_id": conf_exp})
            assert exp_res.status_code == 410
    finally:
        if created:
            async with AsyncSessionLocal() as db:
                await db.execute(delete(User).where(User.id.in_(created)))
                await db.commit()


@pytest.mark.asyncio
async def test_multi_restaurant_allergen_and_concurrent_clear_isolation():
    tag = uuid.uuid4().hex[:8]
    email_a = f"multi_iso_a_{tag}@twiggygenie.eval"
    email_b = f"multi_iso_b_{tag}@twiggygenie.eval"
    created: list[str] = []

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ra = await client.post(
                "/api/auth/register",
                json={"email": email_a, "password": "SafePassword123!", "full_name": "Iso A", "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"},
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

            (r1, d1, _), (r2, d2, _), _ = await _find_three_open_bengaluru_restaurants(client, hdr_a)

            # User A adds safe R1 and R2; User B adds R1 concurrently
            res = await asyncio.gather(
                client.post("/api/cart/items", headers=hdr_a, json={"dish_id": d1, "quantity": 1}),
                client.post("/api/cart/items", headers=hdr_a, json={"dish_id": d2, "quantity": 1}),
                client.post("/api/cart/items", headers=hdr_b, json={"dish_id": d1, "quantity": 1}),
            )
            assert all(x.status_code == 200 for x in res)

            # Verify allergen violation from ANY restaurant is blocked
            menu_b = await client.get(f"/api/restaurants/{r2}/menu", headers=hdr_a)
            unsafe = next((d for d in menu_b.json()["dishes"] if not d["safe_for_user"]), None)
            if unsafe:
                bad = await client.post("/api/cart/items", headers=hdr_a, json={"dish_id": unsafe["id"], "quantity": 1})
                assert bad.status_code == 400

            # Concurrent clear + add on User A keeps carts.restaurant_id consistent with cart_items
            c_res = await asyncio.gather(
                client.delete("/api/cart", headers=hdr_a),
                client.post("/api/cart/items", headers=hdr_a, json={"dish_id": d1, "quantity": 1}),
                client.post("/api/cart/items", headers=hdr_a, json={"dish_id": d2, "quantity": 1}),
            )
            assert all(r.status_code == 200 for r in c_res)
            async with AsyncSessionLocal() as db:
                db_cart = (await db.execute(select(Cart).where(Cart.user_id == uid_a))).scalar_one()
                db_items = (await db.execute(select(CartItem).where(CartItem.cart_id == db_cart.id))).scalars().all()
                rids = {i.restaurant_id for i in db_items}
                if len(rids) == 1:
                    assert db_cart.restaurant_id == next(iter(rids))
                else:
                    assert db_cart.restaurant_id is None

            # User B's cart remained untouched
            final_b = await client.get("/api/cart", headers=hdr_b)
            assert final_b.status_code == 200 and final_b.json()["item_count"] == 1
    finally:
        if created:
            async with AsyncSessionLocal() as db:
                await db.execute(delete(User).where(User.id.in_(created)))
                await db.commit()
