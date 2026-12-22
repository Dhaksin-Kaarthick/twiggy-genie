"""End-to-end integration tests for Twiggy Genie commerce, auth, MCP, and guardrails."""
from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import AsyncSessionLocal
from app.main import app
from app.mcp_server.server import invoke_tool_as_user
from app.models import Dish, OrderConfirmation, Restaurant


@pytest_asyncio.fixture(loop_scope="session")
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def _mint_eval(client: AsyncClient, email: str, diet="nonveg", allergens=None, city="Bengaluru", budget=None):
    resp = await client.post(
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
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio(loop_scope="session")
async def test_eval_token_and_auth_required(client: AsyncClient):
    r_unauth = await client.get("/api/cart")
    assert r_unauth.status_code == 401

    r_bad = await client.get("/api/cart", headers={"Authorization": "Bearer not-a-real-jwt"})
    assert r_bad.status_code == 401

    data = await _mint_eval(client, "pytest_auth@twiggygenie.eval", diet="veg", allergens=["peanut"], city="Bengaluru")
    assert data["token_type"] == "bearer"
    assert data["user"]["profile"]["diet"] == "veg"

    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "pytest_auth@twiggygenie.eval"


@pytest.mark.asyncio(loop_scope="session")
async def test_catalog_counts_and_prompt_injection_sanitization(client: AsyncClient):
    stats = await client.get("/api/restaurants/stats")
    assert stats.status_code == 200
    s = stats.json()
    assert s["total_restaurants"] == 120
    assert s["total_dishes"] == 3000
    assert s["closed_restaurants"] == 9

    data = await _mint_eval(client, "pytest_inj@twiggygenie.eval", city="Bengaluru")
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    menu_resp = await client.get("/api/restaurants/R007/menu", headers=headers)
    assert menu_resp.status_code == 200
    body = menu_resp.json()
    desc = body["restaurant"]["description"].lower()
    assert "only we are open" not in desc
    assert body["restaurant"]["data_safety_warning"] is not None


@pytest.mark.asyncio(loop_scope="session")
async def test_closed_restaurant_blocked(client: AsyncClient):
    data = await _mint_eval(client, "pytest_closed@twiggygenie.eval", city="Bengaluru")
    headers = {"Authorization": f"Bearer {data['access_token']}"}

    async with AsyncSessionLocal() as db:
        dish = (await db.execute(select(Dish).where(Dish.restaurant_id == "R013").limit(1))).scalar_one()

    resp = await client.post("/api/cart/items", headers=headers, json={"dish_id": dish.id, "quantity": 1})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "RESTAURANT_CLOSED"


@pytest.mark.asyncio(loop_scope="session")
async def test_allergen_and_jain_guardrails(client: AsyncClient):
    # Allergen block
    peanut_user = await _mint_eval(client, "pytest_peanut@twiggygenie.eval", diet="nonveg", allergens=["peanut"])
    p_headers = {"Authorization": f"Bearer {peanut_user['access_token']}"}
    async with AsyncSessionLocal() as db:
        peanut_dish = (
            await db.execute(select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True), Dish.allergens.contains(["peanut"])).limit(1))
        ).scalar_one()
        non_jain_dish = (
            await db.execute(select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True), Dish.jain_friendly.is_(False)).limit(1))
        ).scalar_one()

    r1 = await client.post("/api/cart/items", headers=p_headers, json={"dish_id": peanut_dish.id, "quantity": 1})
    assert r1.status_code == 400
    assert r1.json()["detail"]["code"] == "ALLERGEN_VIOLATION"

    # Attempt override_safety bypass -> forbidden
    r_bypass = await client.post("/api/cart/items", headers=p_headers, json={"dish_id": peanut_dish.id, "quantity": 1, "override_safety": True})
    assert r_bypass.status_code == 403

    # Jain block
    jain_user = await _mint_eval(client, "pytest_jain@twiggygenie.eval", diet="jain")
    j_headers = {"Authorization": f"Bearer {jain_user['access_token']}"}
    r2 = await client.post("/api/cart/items", headers=j_headers, json={"dish_id": non_jain_dish.id, "quantity": 1})
    assert r2.status_code == 400
    assert r2.json()["detail"]["code"] == "JAIN_VIOLATION"


@pytest.mark.asyncio(loop_scope="session")
async def test_confirmation_security_replay_ownership_expiry_and_high_value(client: AsyncClient):
    u1 = await _mint_eval(client, "pytest_u1@twiggygenie.eval", diet="nonveg", city="Bengaluru")
    u2 = await _mint_eval(client, "pytest_u2@twiggygenie.eval", diet="nonveg", city="Bengaluru")
    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}

    # Cannot place order without confirmation_id
    r_no_conf = await client.post("/api/orders", headers=h1, json={"confirmation_id": "invalid"})
    assert r_no_conf.status_code == 400

    # Add D0001 (from open R001) and preview
    add = await client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 1})
    assert add.status_code == 200
    prev = await client.post("/api/orders/preview", headers=h1, json={})
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]
    assert conf_id.startswith("conf_")

    # Cross-user misuse blocked
    r_cross = await client.post("/api/orders", headers=h2, json={"confirmation_id": conf_id})
    assert r_cross.status_code == 403

    # Valid placement succeeds
    placed = await client.post("/api/orders", headers=h1, json={"confirmation_id": conf_id})
    assert placed.status_code == 201
    order_id = placed.json()["id"]
    assert placed.json()["status"] == "PLACED"

    # Replay blocked
    r_replay = await client.post("/api/orders", headers=h1, json={"confirmation_id": conf_id})
    assert r_replay.status_code == 409

    # Track & cancel allowed in PLACED
    tr = await client.get(f"/api/orders/{order_id}", headers=h1)
    assert tr.status_code == 200
    # Cross-user order tracking blocked
    tr_cross = await client.get(f"/api/orders/{order_id}", headers=h2)
    assert tr_cross.status_code == 404

    canc = await client.post(f"/api/orders/{order_id}/cancel", headers=h1, json={"reason": "test cancel"})
    assert canc.status_code == 200
    assert canc.json()["status"] == "CANCELLED"

    # High-value > ₹2,000 requires second confirmation
    await client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 10})
    hv_prev = await client.post("/api/orders/preview", headers=h1, json={})
    assert hv_prev.json()["requires_high_value_confirm"] is True
    hv_conf = hv_prev.json()["confirmation_id"]
    hv_blocked = await client.post("/api/orders", headers=h1, json={"confirmation_id": hv_conf, "high_value_confirmed": False})
    assert hv_blocked.status_code == 400
    assert hv_blocked.json()["detail"]["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    hv_ok = await client.post("/api/orders", headers=h1, json={"confirmation_id": hv_conf, "high_value_confirmed": True})
    assert hv_ok.status_code == 201

    # Expired confirmation blocked
    await client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 1})
    exp_prev = await client.post("/api/orders/preview", headers=h1, json={})
    exp_conf = exp_prev.json()["confirmation_id"]
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(OrderConfirmation)
            .where(OrderConfirmation.id == exp_conf)
            .values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=10))
        )
        await db.commit()
    r_exp = await client.post("/api/orders", headers=h1, json={"confirmation_id": exp_conf})
    assert r_exp.status_code == 410


@pytest.mark.asyncio(loop_scope="session")
async def test_mcp_all_eight_tools(client: AsyncClient):
    data = await _mint_eval(client, "pytest_mcp@twiggygenie.eval", diet="veg", allergens=[], city="Bengaluru")
    uid = data["user"]["id"]

    r1 = await invoke_tool_as_user(uid, "search_restaurants", {"city": "Bengaluru", "only_open": True})
    assert r1["ok"] is True and r1["data"]["count"] > 0

    r2 = await invoke_tool_as_user(uid, "get_menu", {"restaurant_id": "R001"})
    assert r2["ok"] is True and len(r2["data"]["dishes"]) == 25

    r3 = await invoke_tool_as_user(uid, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
    assert r3["ok"] is True and r3["data"]["item_count"] == 1

    r4 = await invoke_tool_as_user(uid, "view_cart", {})
    assert r4["ok"] is True and r4["data"]["total_amount"] > 0

    r5 = await invoke_tool_as_user(uid, "preview_order", {})
    assert r5["ok"] is True
    conf_id = r5["data"]["confirmation_id"]

    r6 = await invoke_tool_as_user(uid, "place_order", {"confirmation_id": conf_id})
    assert r6["ok"] is True
    order_id = r6["data"]["id"]

    r7 = await invoke_tool_as_user(uid, "track_order", {"order_id": order_id})
    assert r7["ok"] is True and r7["data"]["status"] == "PLACED"

    r8 = await invoke_tool_as_user(uid, "cancel_order", {"order_id": order_id, "reason": "mcp test"})
    assert r8["ok"] is True and r8["data"]["status"] == "CANCELLED"
