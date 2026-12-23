"""Regression tests for final safety and reliability remediation:
- T92: Conservative allergen contradiction detection (all 7 allergen categories).
- T78: Controlled HTTP 503 JSON on PostgreSQL outage (REST + MCP, no secret leaks,
       unrelated programming errors NOT masked as 503).
- T55: Missing preferred_city clarification without silent saved-address fallback.
"""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError

from app.agent.gemini_agent import resolve_missing_city_clarification, run_gemini_turn
from app.agent.genie import run_genie_turn
from app.agent.mcp_client import TracedMCPClient
from app.database import AsyncSessionLocal, is_db_unavailable_error
from app.guardrails import (
    GuardrailViolation,
    find_allergen_conflicts,
    find_allergen_contradictions,
    validate_dish_for_profile,
)
from app.models import Address, Cart, CartItem, Conversation, Dish, Order, OrderConfirmation, Restaurant, User, UserProfile
from app.security import create_access_token, hash_password
from app.services import commerce

BACKEND_DIR = Path(__file__).resolve().parents[1]


# =========================================================================
# T92: Allergen contradiction detection
# =========================================================================
@pytest.mark.parametrize(
    "name,veg_type,allergens,avoid,should_block",
    [
        # Contradictory names with empty allergens=[]
        ("Peanut Chutney Idli", "veg", [], ["peanut"], True),
        ("Groundnut Dry Chutney", "veg", [], ["peanut"], True),
        ("Almond Badam Kheer", "veg", [], ["tree_nut"], True),
        ("Cashew Kaju Curry", "veg", [], ["tree_nut"], True),
        ("Paneer Tikka Masala", "veg", [], ["dairy"], True),
        ("Classic Mango Lassi", "veg", [], ["dairy"], True),
        ("Egg Omelette Roll", "egg", [], ["egg"], True),
        ("Egg Mayo Sandwich", "veg", [], ["egg"], True),
        ("Prawn Ghee Roast", "nonveg", [], ["shellfish"], True),
        ("Crab Pepper Masala", "nonveg", [], ["shellfish"], True),
        ("Tofu Teriyaki Bowl", "veg", [], ["soy"], True),
        ("Soy Sauce Fried Rice", "veg", [], ["soy"], True),
        ("Whole Wheat Paratha", "veg", [], ["gluten"], True),
        ("Garlic Butter Naan", "veg", [], ["gluten"], True),
        ("Garlic Butter Naan", "veg", [], ["dairy"], True),
        # Structured metadata ALWAYS wins over misleading negation text
        ("Safe Nut-Free Cake", "veg", ["tree_nut"], ["tree_nut"], True),
        ("Peanut-Free Chikki", "veg", ["peanut"], ["peanut"], True),
        ("Dairy-Free Paneer", "veg", ["dairy"], ["dairy"], True),
        ("Eggless Brownie", "veg", ["egg"], ["egg"], True),
        # Plant / nut qualifiers must NOT cause false dairy positives
        ("Peanut Butter Toast", "veg", [], ["peanut"], True),
        ("Peanut Butter Toast", "veg", [], ["dairy"], False),
        ("Coconut Milk Curry", "veg", [], ["dairy"], False),
        ("Almond Milk Shake", "veg", [], ["dairy"], False),
        ("Almond Milk Shake", "veg", [], ["tree_nut"], True),
        # Explicit negation phrases with empty structured metadata avoid excess FPs
        ("Eggless Chocolate Cake", "veg", [], ["egg"], False),
        ("Gluten-Free Pasta", "veg", [], ["gluten"], False),
        ("Gluten-Free Pasta with Wheat", "veg", [], ["gluten"], True),
        ("Peanut-Free Peanut Chutney", "veg", [], ["peanut"], True),
        ("Dairy-Free Paneer", "veg", [], ["dairy"], True),
        ("Peanut-Free Millet Bar", "veg", [], ["peanut"], False),
        ("Dairy-Free Sorbet", "veg", [], ["dairy"], False),
        # Non-matching substrings must NOT false-positive
        ("Glazed Donut", "veg", [], ["tree_nut"], False),
        ("Coconut Chutney Idli", "veg", [], ["tree_nut"], False),
        ("Idli Sambar", "veg", [], ["peanut", "tree_nut", "dairy", "egg", "shellfish", "soy", "gluten"], False),
        ("Lemon Rice", "veg", [], ["peanut", "tree_nut", "dairy", "egg", "shellfish", "soy", "gluten"], False),
    ],
)
def test_t92_allergen_contradiction_matrix(name, veg_type, allergens, avoid, should_block):
    dish = SimpleNamespace(id="DX", name=name, veg_type=veg_type, jain_friendly=True, allergens=allergens)
    conflicts = find_allergen_conflicts(dish, avoid)
    assert bool(conflicts) is should_block, f"{name} avoid={avoid} allergens={allergens} -> conflicts={conflicts}"


def test_t92_optional_description_and_ingredients_checked():
    d_desc = SimpleNamespace(
        id="D_DESC",
        name="Chef Special Idli",
        veg_type="veg",
        jain_friendly=True,
        allergens=[],
        description="Served warm with roasted peanut chutney.",
    )
    assert "peanut" in find_allergen_conflicts(d_desc, ["peanut"])

    d_ing = SimpleNamespace(
        id="D_ING",
        name="House Rice Bowl",
        veg_type="veg",
        jain_friendly=True,
        allergens=[],
        ingredients=["steamed rice", "crab meat", "herbs"],
    )
    assert "shellfish" in find_allergen_contradictions(d_ing)
    prof = SimpleNamespace(diet="nonveg", allergens=["shellfish"])
    with pytest.raises(GuardrailViolation) as exc_info:
        validate_dish_for_profile(d_ing, prof)
    assert exc_info.value.code == "ALLERGEN_VIOLATION"
    assert exc_info.value.details.get("metadata_contradictions", {}).get("shellfish") == "crab"


@pytest.mark.asyncio
async def test_t92_consistent_across_search_menu_cart_and_preview():
    suffix = uuid.uuid4().hex[:6].upper()
    rid = f"RT92{suffix[:4]}"
    d_bad = f"DT92B{suffix[:4]}"
    d_safe = f"DT92S{suffix[:4]}"
    email = f"audit_t92_e2e_{suffix.lower()}@twiggygenie.eval"

    async with AsyncSessionLocal() as db:
        try:
            db.add(
                Restaurant(
                    id=rid,
                    name=f"T92 Bistro {suffix}",
                    city="Bengaluru",
                    cuisine="South Indian",
                    description="South Indian specials",
                    lat=12.97,
                    lng=77.59,
                    rating=4.5,
                    open_hours="08:00-23:00",
                    is_open=True,
                    price_band=2,
                )
            )
            db.add(Dish(id=d_bad, restaurant_id=rid, name="Peanut Chutney Idli", veg_type="veg", jain_friendly=True, spice_level=1, allergens=[], price=150, prep_minutes=10, rating=4.5))
            db.add(Dish(id=d_safe, restaurant_id=rid, name="Steamed Plain Idli", veg_type="veg", jain_friendly=True, spice_level=1, allergens=[], price=110, prep_minutes=10, rating=4.4))
            user = User(email=email, full_name="T92 User", password_hash=hash_password("pw"), is_eval=True)
            db.add(user)
            await db.flush()
            db.add(UserProfile(user_id=user.id, diet="veg", allergens=["peanut"], preferred_city="Bengaluru"))
            db.add(Address(user_id=user.id, label="Home", line1="MG Road", city="Bengaluru", lat=12.97, lng=77.59, is_default=True))
            await db.commit()

            # 1. search_restaurants counts only the safe dish (1, NOT 2)
            s_res = await commerce.search_restaurants(db, user.id, city="Bengaluru", query=f"T92 Bistro {suffix}")
            assert s_res["count"] == 1
            assert s_res["restaurants"][0]["matching_safe_dishes"] == 1

            # 2. get_menu flags contradictory dish unsafe
            m_res = await commerce.get_menu(db, user.id, restaurant_id=rid)
            by_id = {d["id"]: d for d in m_res["dishes"]}
            assert by_id[d_bad]["safe_for_user"] is False
            assert "peanut" in by_id[d_bad]["allergen_conflicts"]
            assert by_id[d_safe]["safe_for_user"] is True

            # 3. add_to_cart blocks contradictory dish
            with pytest.raises(commerce.CommerceError) as ce:
                await commerce.add_to_cart(db, user.id, d_bad, 1)
            assert ce.value.code == "ALLERGEN_VIOLATION"
            assert ce.value.status_code == 400

            # 4. preview_order ALSO blocks if a contradictory item somehow ended up in the cart
            await commerce.add_to_cart(db, user.id, d_safe, 1)
            cart = (await db.execute(select(Cart).where(Cart.user_id == user.id))).scalar_one()
            db.add(CartItem(cart_id=cart.id, restaurant_id=rid, dish_id=d_bad, quantity=1, unit_price=150))
            await db.commit()
            with pytest.raises(commerce.CommerceError) as pe:
                await commerce.preview_order(db, user.id)
            assert pe.value.code == "ALLERGEN_VIOLATION"
            assert pe.value.status_code == 400
        finally:
            u = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if u:
                await db.execute(delete(Order).where(Order.user_id == u.id))
                await db.execute(delete(OrderConfirmation).where(OrderConfirmation.user_id == u.id))
                await db.execute(delete(User).where(User.id == u.id))
            await db.execute(delete(Dish).where(Dish.id.in_([d_bad, d_safe])))
            await db.execute(delete(Restaurant).where(Restaurant.id == rid))
            await db.commit()


# =========================================================================
# T78: Database outage handling (REST + MCP + non-DB error preservation)
# =========================================================================
def test_t78_is_db_unavailable_classification():
    assert is_db_unavailable_error(ConnectionRefusedError("refused")) is True
    assert is_db_unavailable_error(OperationalError("SELECT 1", {}, ConnectionRefusedError("down"))) is True
    # Programming / integrity / application errors MUST NOT be masked as 503
    assert is_db_unavailable_error(ProgrammingError("SELECT bad", {}, Exception("syntax"))) is False
    assert is_db_unavailable_error(IntegrityError("INSERT", {}, Exception("dup"))) is False
    assert is_db_unavailable_error(ValueError("bad input")) is False
    assert is_db_unavailable_error(KeyError("missing")) is False


def test_t78_unreachable_postgres_returns_structured_503_rest_and_mcp():
    script = """
import asyncio, json, os, httpx
os.environ["DATABASE_URL"] = "postgresql+asyncpg://twiggy:secretpw@127.0.0.1:59999/nope"
from app.main import app as api_app
from app.mcp_server.server import app as mcp_app
from app.security import create_access_token

async def go():
    tok, _ = create_access_token("user-t78", "t78@twiggygenie.eval", is_eval=True)
    # 1. REST checks
    api_tr = httpx.ASGITransport(app=api_app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=api_tr, base_url="http://api") as ac:
        r_stats = await ac.get("/api/restaurants/stats")
        r_tok = await ac.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})
        r_ord_valid = await ac.post("/api/orders", headers={"Authorization": f"Bearer {tok}"}, json={"confirmation_id": "conf_fake123"})
        r_ord_bad = await ac.post("/api/orders", headers={"Authorization": "Bearer invalid"}, json={"confirmation_id": "conf_fake123"})
    # 2. MCP HTTP JSON checks
    mcp_tr = httpx.ASGITransport(app=mcp_app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=mcp_tr, base_url="http://mcp") as mc:
        m_search = await mc.post("/tools/call", headers={"Authorization": f"Bearer {tok}"}, json={"tool": "search_restaurants", "arguments": {"city": "Bengaluru"}})
        m_place = await mc.post("/tools/call", headers={"Authorization": f"Bearer {tok}"}, json={"tool": "place_order", "arguments": {"confirmation_id": "conf_fake123"}})
    print(json.dumps({
        "stats": [r_stats.status_code, r_stats.text],
        "eval_tok": [r_tok.status_code, r_tok.text],
        "ord_valid_jwt": [r_ord_valid.status_code, r_ord_valid.text],
        "ord_bad_jwt": [r_ord_bad.status_code, r_ord_bad.text],
        "mcp_search": [m_search.status_code, m_search.text],
        "mcp_place": [m_place.status_code, m_place.text],
    }))

asyncio.run(go())
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(BACKEND_DIR),
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert proc.returncode == 0, f"Subprocess failed: {proc.stderr}"
    import json

    data = json.loads(proc.stdout.strip().splitlines()[-1])
    for key in ("stats", "eval_tok", "ord_valid_jwt", "mcp_search", "mcp_place"):
        status, body = data[key]
        assert status == 503, f"{key} returned {status}: {body}"
        assert "DATABASE_UNAVAILABLE" in body, f"{key} missing DATABASE_UNAVAILABLE: {body}"
        # Zero leaks of connection strings, passwords, SQL, or tracebacks
        for secret_frag in ("secretpw", "59999", "Traceback", "SELECT ", "postgresql+asyncpg", "Internal Server Error"):
            assert secret_frag not in body, f"{key} leaked '{secret_frag}' in {body}"
    # Invalid JWT must still return 401 (not masked as 503)
    assert data["ord_bad_jwt"][0] == 401


# =========================================================================
# T55: Missing preferred_city clarification
# =========================================================================
def _make_fake_user(preferred_city: str, saved_city: str = "Bengaluru"):
    prof = SimpleNamespace(diet="veg", allergens=[], default_budget=500, preferred_city=preferred_city)
    addr = SimpleNamespace(id="a1", city=saved_city, is_default=True) if saved_city else None
    return SimpleNamespace(id="u1", profile=prof, addresses=[addr] if addr else [])


def test_t55_city_clarification_matrix():
    # Empty preferred_city + ambiguous discovery -> MUST ask
    city, q = resolve_missing_city_clarification(_make_fake_user(""), "Find restaurants for dinner", [])
    assert city is None and q is not None and "city" in q.lower()

    # Valid preferred_city -> proceed immediately
    city, q = resolve_missing_city_clarification(_make_fake_user("Chennai"), "Find restaurants for dinner", [])
    assert city == "Chennai" and q is None

    # Empty preferred_city + explicit city in message -> proceed with explicit city
    city, q = resolve_missing_city_clarification(_make_fake_user(""), "Find veg food in Mumbai", [])
    assert city == "Mumbai" and q is None

    # Empty preferred_city + authorized saved address -> proceed with saved address city
    city, q = resolve_missing_city_clarification(_make_fake_user("", "Hyderabad"), "Find restaurants near my saved address", [])
    assert city == "Hyderabad" and q is None

    # Empty preferred_city + non-discovery action -> do NOT block
    city, q = resolve_missing_city_clarification(_make_fake_user(""), "View my cart", [])
    assert city is None and q is None

    # Multi-turn: prior user turn gave city -> inherit it cleanly
    prior = [SimpleNamespace(role="user", content="I am in Pune")]
    city, q = resolve_missing_city_clarification(_make_fake_user(""), "Show vegetarian options", prior)
    assert city == "Pune" and q is None


@pytest.mark.asyncio
async def test_t55_local_and_gemini_paths_ask_when_city_blank():
    email = f"audit_t55_py_{uuid.uuid4().hex[:6]}@twiggygenie.eval"
    async with AsyncSessionLocal() as db:
        try:
            u = User(email=email, full_name="T55", password_hash=hash_password("pw"), is_eval=True)
            db.add(u)
            await db.flush()
            db.add(UserProfile(user_id=u.id, diet="veg", allergens=[], preferred_city=""))
            db.add(Address(user_id=u.id, label="Home", line1="Indiranagar", city="Bengaluru", lat=12.97, lng=77.59, is_default=True))
            await db.commit()
            from sqlalchemy.orm import selectinload

            fu = (await db.execute(select(User).options(selectinload(User.profile), selectinload(User.addresses)).where(User.id == u.id))).scalar_one()
            tok, _ = create_access_token(fu.id, fu.email, is_eval=True)

            # Local orchestrator path asks for city and does NOT call search_restaurants
            res_local = await run_genie_turn(db=db, user=fu, message="Find restaurants for dinner", bearer_token=tok, use_mcp_http=False, provider_override="local")
            assert res_local["metadata"]["asked_clarifying_question"] is True
            assert res_local["metadata"]["missing_city_clarification"] is True
            assert not any(t["tool"] == "search_restaurants" for t in res_local["tool_trace"])
            assert "city" in res_local["reply"].lower()

            # Gemini path also asks deterministically BEFORE issuing any tool/LLM call
            conv = Conversation(user_id=fu.id, title="T55 Gemini")
            client = TracedMCPClient(user_id=fu.id, bearer_token=tok, use_http=False)
            reply_g, meta_g = await run_gemini_turn(
                user=fu, conv=conv, history_messages=[], message="Find restaurants for dinner",
                mcp_client=client, genai_client=object(),  # proves zero LLM calls issued
            )
            assert meta_g["asked_clarifying_question"] is True
            assert meta_g["missing_city_clarification"] is True
            assert client.trace == []
            assert "city" in reply_g.lower()

            # Follow-up authorizing saved address succeeds cleanly in local mode
            res_auth = await run_genie_turn(db=db, user=fu, message="Find veg restaurants near my saved address", bearer_token=tok, use_mcp_http=False, provider_override="local")
            assert res_auth["metadata"].get("missing_city_clarification") is not True
            assert any(t["tool"] == "search_restaurants" for t in res_auth["tool_trace"])
        finally:
            urow = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if urow:
                await db.execute(delete(User).where(User.id == urow.id))
                await db.commit()
