"""Tests for LLM context compaction, deterministic budget boundaries, and rate-limit backoff."""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.context_compactor import compact_tool_result_for_llm
from app.agent.gemini_agent import compute_backoff_seconds, parse_retry_after_seconds
from app.database import AsyncSessionLocal
from app.main import app
from app.models import Address, Dish, Restaurant, User, UserProfile
from app.security import hash_password
from app.services import commerce
from app.services.eta import CITY_CENTERS


@pytest_asyncio.fixture(loop_scope="session")
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def _mint_eval(client: AsyncClient, email: str, diet="veg", allergens=None, city="Bengaluru", budget=None):
    r = await client.post(
        "/api/eval/token",
        json={
            "email": email,
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
            "reset_state": True,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


# =========================================================================
# 1. Context Compaction Size Reduction & Safety Preservation
# =========================================================================
@pytest.mark.asyncio(loop_scope="session")
async def test_context_compaction_reduces_size_and_preserves_safety_fields():
    user_id = str(uuid.uuid4())
    email = f"pytest_compact_{uuid.uuid4().hex[:8]}@twiggygenie.eval"
    lat, lng = CITY_CENTERS["Bengaluru"]

    async with AsyncSessionLocal() as db:
        try:
            db.add(
                User(
                    id=user_id,
                    email=email,
                    full_name="Compaction Test User",
                    password_hash=hash_password("pw"),
                    is_eval=True,
                )
            )
            await db.flush()
            db.add(
                UserProfile(
                    user_id=user_id,
                    diet="veg",
                    allergens=["peanut"],
                    default_budget=500,
                    preferred_city="Bengaluru",
                )
            )
            db.add(
                Address(
                    user_id=user_id,
                    label="Test Home",
                    line1="MG Road, Bengaluru",
                    city="Bengaluru",
                    lat=lat,
                    lng=lng,
                    is_default=True,
                )
            )
            await db.commit()

            sr = await commerce.search_restaurants(
                db, user_id, city="Bengaluru", diet="veg", exclude_allergens=["peanut"], limit=12
            )
            gm = await commerce.get_menu(db, user_id, restaurant_id="R001")
        finally:
            await db.execute(delete(User).where(User.id == user_id))
            await db.commit()

    sr_raw = json.dumps({"ok": True, "data": sr})
    sr_cmp = json.dumps(compact_tool_result_for_llm("search_restaurants", {"ok": True, "data": sr}))
    assert len(sr_cmp) < len(sr_raw) * 0.30, f"Expected >70% reduction on search_restaurants: {len(sr_raw)} -> {len(sr_cmp)}"
    sr_parsed = json.loads(sr_cmp)["data"]
    assert sr_parsed["restaurants"], "Expected at least one matching Bengaluru restaurant"
    assert all(
        "id" in r and "open" in r and "min_est_total" in r and "safe_dishes" in r
        for r in sr_parsed["restaurants"]
    )

    gm_raw = json.dumps({"ok": True, "data": gm})
    gm_cmp = json.dumps(compact_tool_result_for_llm("get_menu", {"ok": True, "data": gm}))
    assert len(gm_cmp) < len(gm_raw) * 0.35, f"Expected >65% reduction on get_menu: {len(gm_raw)} -> {len(gm_cmp)}"
    gm_parsed = json.loads(gm_cmp)["data"]
    assert gm_parsed["r_id"] == "R001"
    assert gm_parsed["dishes"], "Expected dishes for R001"
    assert all(
        "id" in d and "veg" in d and "jain" in d and "safe" in d and "est_total" in d
        for d in gm_parsed["dishes"]
    )


# =========================================================================
# 2. Rate-Limit Retry-After Parsing & Exponential Backoff
# =========================================================================
def test_rate_limit_backoff_and_retry_after():
    assert parse_retry_after_seconds("Please retry in 4.5s.") == 4.5
    assert parse_retry_after_seconds('{"retryDelay": "7s"}') == 7.0
    assert parse_retry_after_seconds("no hint here") is None

    d0 = compute_backoff_seconds(0, None)
    d1 = compute_backoff_seconds(1, None)
    d2 = compute_backoff_seconds(2, None)
    assert 0.7 <= d0 <= 1.6
    assert 1.5 <= d1 <= 3.1
    assert 3.0 <= d2 <= 6.1
    dh = compute_backoff_seconds(0, 5.0)
    assert 5.0 <= dh <= 5.6


# =========================================================================
# 3. Deterministic Budget Boundary Tests (All 5 Required Cases)
# =========================================================================
@pytest.mark.asyncio(loop_scope="session")
async def test_budget_boundaries_exact_plus1_qty_delivery_and_multi_edits(client: AsyncClient):
    u = await _mint_eval(client, "pytest_budget@twiggygenie.eval", diet="nonveg", city="Bengaluru")
    headers = {"Authorization": f"Bearer {u['access_token']}"}

    # First add D0001 with no budget cap to inspect its exact backend total (subtotal + delivery + tax)
    base_cart = await client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    assert base_cart.status_code == 200
    exact_total = base_cart.json()["total_amount"]
    delivery_fee = base_cart.json()["delivery_fee"]
    dish_price = base_cart.json()["subtotal"]
    assert delivery_fee > 0
    await client.delete("/api/cart", headers=headers)

    # Case A: Total EXACTLY EQUAL to budget -> ALLOWED
    r_exact = await client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1, "max_total": exact_total, "enforce_budget": True},
    )
    assert r_exact.status_code == 200, r_exact.text
    p_exact = await client.post(
        "/api/orders/preview",
        headers=headers,
        json={"max_total": exact_total, "enforce_budget": True},
    )
    assert p_exact.status_code == 200, p_exact.text

    # Case B: Total ONE RUPEE ABOVE budget -> BLOCKED with structured breakdown
    p_plus1 = await client.post(
        "/api/orders/preview",
        headers=headers,
        json={"max_total": exact_total - 1, "enforce_budget": True},
    )
    assert p_plus1.status_code == 400
    det = p_plus1.json()["detail"]
    assert det["code"] == "BUDGET_EXCEEDED"
    assert det["details"]["projected_total"] == exact_total
    assert det["details"]["budget_limit"] == exact_total - 1
    assert det["details"]["excess_inr"] == 1
    assert det["details"]["delivery_fee"] == delivery_fee

    # Case C: Quantity increase causing budget overflow -> BLOCKED
    r_qty = await client.patch(
        "/api/cart/items/D0001",
        headers=headers,
        json={"quantity": 2, "max_total": exact_total, "enforce_budget": True},
    )
    assert r_qty.status_code == 400
    assert r_qty.json()["detail"]["code"] == "BUDGET_EXCEEDED"

    # Case D: Delivery fee pushing cheap dish over budget -> BLOCKED (dish_price <= budget < dish_price + delivery + tax)
    await client.delete("/api/cart", headers=headers)
    r_deliv = await client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1, "max_total": dish_price, "enforce_budget": True},
    )
    assert r_deliv.status_code == 400
    assert r_deliv.json()["detail"]["code"] == "BUDGET_EXCEEDED"
    assert r_deliv.json()["detail"]["details"]["delivery_fee"] == delivery_fee

    # Case E: Multiple cart modifications stay consistent with budget
    r_add1 = await client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1, "max_total": exact_total + 1000, "enforce_budget": True},
    )
    assert r_add1.status_code == 200
    # Adding 2 more pushes past exact_total + 200 -> blocked and cart remains at qty=1
    r_add2 = await client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 2, "max_total": exact_total + 200, "enforce_budget": True},
    )
    assert r_add2.status_code == 400
    cur_cart = (await client.get("/api/cart", headers=headers)).json()
    assert cur_cart["item_count"] == 1

    # Case F: High-value > ₹2,000 safeguard remains INDEPENDENT of saved profile budget
    u_hv = await _mint_eval(client, "pytest_hv_indep@twiggygenie.eval", diet="nonveg", city="Bengaluru", budget=400)
    h_hv = {"Authorization": f"Bearer {u_hv['access_token']}"}
    await client.post("/api/cart/items", headers=h_hv, json={"dish_id": "D0001", "quantity": 10})
    # Default preview blocks because saved budget=400 is enforced automatically (H06)
    prev_blocked = await client.post("/api/orders/preview", headers=h_hv, json={})
    assert prev_blocked.status_code == 400
    assert prev_blocked.json()["detail"]["code"] == "BUDGET_EXCEEDED"
    assert prev_blocked.json()["detail"]["details"]["requires_high_value_confirm"] is True
    # Even when user explicitly approves allow_over_budget=True, > ₹2,000 double confirm STILL triggers
    prev_hv = await client.post("/api/orders/preview", headers=h_hv, json={"allow_over_budget": True})
    assert prev_hv.status_code == 200
    assert prev_hv.json()["requires_high_value_confirm"] is True
    assert prev_hv.json()["budget_warning"] is not None
    # Cannot place without second confirmation
    r_blk = await client.post("/api/orders", headers=h_hv, json={"confirmation_id": prev_hv.json()["confirmation_id"], "high_value_confirmed": False})
    assert r_blk.status_code == 400
    assert r_blk.json()["detail"]["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"
