"""Tests for Hinglish language detection, multi-turn agent handling, and voice safety."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.agent.gemini_agent import detect_user_language
from app.agent.genie import _parse_intent, run_genie_turn
from app.database import AsyncSessionLocal
from app.main import app
from app.models import Order, User


def test_detect_user_language():
    assert detect_user_language("Find vegetarian food under 300") == "english"
    assert detect_user_language("Mujhe kuch spicy vegetarian food chahiye under 300 rupees.") == "hinglish"
    assert detect_user_language("Cart dikhao") == "hinglish"
    assert detect_user_language("Ek aur masala dosa add kar do") == "hinglish"
    assert detect_user_language("मुझे पनीर दोसा चाहिए") == "hindi"


def test_parse_hinglish_intents():
    p1 = _parse_intent("Mujhe kuch spicy vegetarian food chahiye under 300 rupees.", "nonveg", [], "Bengaluru", None)
    assert p1["language"] == "hinglish"
    assert p1["diet"] == "veg"
    assert p1["min_spice"] == 3
    assert p1["max_total"] == 300

    p2 = _parse_intent("Cart dikhao.", "veg", [], "Bengaluru", None)
    assert p2["is_view_cart"] is True

    p3 = _parse_intent("Ek aur masala dosa add kar do.", "veg", [], "Bengaluru", None)
    assert p3["is_increment_existing"] is True
    assert p3["query"] == "dosa"

    p4 = _parse_intent("Order place kar do.", "veg", [], "Bengaluru", None)
    assert p4["is_preview"] is True

    p5 = _parse_intent("Biryani hata do", "veg", [], "Bengaluru", None)
    assert p5["is_remove_item"] is True
    assert p5["query"] == "biryani"

    p6 = _parse_intent("Cart clear kar do", "veg", [], "Bengaluru", None)
    assert p6["is_clear_cart"] is True


@pytest.mark.asyncio
async def test_hinglish_multiturn_and_voice_confirmation_safety():
    tag = uuid.uuid4().hex[:8]
    email = f"hinglish_{tag}@twiggygenie.eval"
    uid: str | None = None

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            reg = await client.post(
                "/api/auth/register",
                json={
                    "email": email,
                    "password": "SafePassword123!",
                    "full_name": "Hinglish Tester",
                    "diet": "veg",
                    "allergens": ["peanut"],
                    "city": "Bengaluru",
                    "default_budget": 1000,
                },
            )
            assert reg.status_code == 201
            uid = reg.json()["user"]["id"]

        async with AsyncSessionLocal() as db:
            user = (await db.execute(select(User).where(User.id == uid))).scalar_one()
            # Re-load with profile & addresses via ORM
            from sqlalchemy.orm import selectinload
            user = (
                await db.execute(
                    select(User).options(selectinload(User.profile), selectinload(User.addresses)).where(User.id == uid)
                )
            ).scalar_one()

            # 1. Voice safety: casual "yes" / "haan" with NO pending preview MUST NOT place an order
            t0 = await run_genie_turn(db, user, "haan", use_mcp_http=False, provider_override="local")
            assert t0["metadata"]["order"] is None
            assert t0["pending_confirmation_id"] is None

            # 2. Hinglish discovery + veg + peanut-free + budget preview (never auto-places!)
            t1 = await run_genie_turn(
                db, user, "Mujhe vegetarian dosa chahiye under 500 rupees.", use_mcp_http=False, provider_override="local"
            )
            conv_id = t1["conversation_id"]
            assert t1["metadata"]["language"] == "hinglish"
            assert t1["metadata"]["order"] is None
            assert t1["pending_confirmation_id"] is not None

            # 3. "Cart dikhao." responds in Hinglish with live cart
            t2 = await run_genie_turn(db, user, "Cart dikhao.", conversation_id=conv_id, use_mcp_http=False, provider_override="local")
            assert "cart" in t2["reply"].lower()

            # 4. "Order place kar do." previews again instead of blindly placing
            t3 = await run_genie_turn(db, user, "Order place kar do.", conversation_id=conv_id, use_mcp_http=False, provider_override="local")
            assert t3["metadata"]["order"] is None
            assert t3["pending_confirmation_id"] is not None

            # 5. "Cart clear kar do." empties cart safely
            t4 = await run_genie_turn(db, user, "Cart clear kar do.", conversation_id=conv_id, use_mcp_http=False, provider_override="local")
            assert "clear" in t4["reply"].lower()
            assert t4["pending_confirmation_id"] is None

            # Confirm zero accidental orders created
            ords = (await db.execute(select(Order).where(Order.user_id == uid))).scalars().all()
            assert ords == []
    finally:
        if uid:
            async with AsyncSessionLocal() as db:
                await db.execute(delete(User).where(User.id == uid))
                await db.commit()
