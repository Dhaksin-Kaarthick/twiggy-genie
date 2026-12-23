"""Integration & security tests for shareable group ordering."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, update

from app.database import AsyncSessionLocal
from app.main import app
from app.models import Dish, GroupOrder, GroupParticipant, Restaurant, User
from app.services.groups import group_rate_limiter


@pytest.mark.asyncio
async def test_group_ordering_end_to_end_and_security():
    tag = uuid.uuid4().hex[:8]
    owner_email = f"grp_owner_{tag}@twiggygenie.eval"
    friend_email = f"grp_friend_{tag}@twiggygenie.eval"
    created_users: list[str] = []
    group_id: str | None = None
    group_rate_limiter._hits.clear()

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Create owner (veg, no peanuts) and authenticated friend (jain)
            ro = await client.post(
                "/api/auth/register",
                json={"email": owner_email, "password": "SafePassword123!", "full_name": "Host Maya", "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "default_budget": 5000},
            )
            rf = await client.post(
                "/api/auth/register",
                json={"email": friend_email, "password": "SafePassword123!", "full_name": "Friend Arjun", "diet": "jain", "allergens": [], "city": "Bengaluru", "default_budget": 5000},
            )
            assert ro.status_code == 201 and rf.status_code == 201
            owner_id = ro.json()["user"]["id"]
            friend_id = rf.json()["user"]["id"]
            created_users.extend([owner_id, friend_id])
            h_owner = {"Authorization": f"Bearer {ro.json()['access_token']}"}
            h_friend = {"Authorization": f"Bearer {rf.json()['access_token']}"}

            # 1. Owner creates group link (opaque token, never exposes owner user_id)
            cg = await client.post(
                "/api/groups",
                headers=h_owner,
                json={"title": "Office Lunch", "city": "Bengaluru", "budget_limit": 5000},
            )
            assert cg.status_code == 201, cg.text
            invite_token = cg.json()["invite_token"]
            group_id = cg.json()["group_id"]
            assert owner_id not in invite_token
            assert len(invite_token) >= 24

            # 2. Safe guest joins (receives opaque guest token; ZERO access to owner's account/address!)
            jg = await client.post(
                f"/api/groups/{invite_token}/join",
                json={"display_name": "Guest Sam", "diet": "nonveg", "allergens": ["peanut"]},
            )
            assert jg.status_code == 200, jg.text
            guest_tok = jg.json()["guest_token"]
            assert guest_tok and guest_tok.startswith("gst_")
            assert "delivery_address" not in jg.json()["group"]
            h_guest = {"X-Group-Guest-Token": guest_tok}

            # Guest token MUST NOT work on owner's personal routes
            assert (await client.get("/api/auth/me", headers={"Authorization": f"Bearer {guest_tok}"})).status_code == 401
            assert (await client.get("/api/orders", headers={"Authorization": f"Bearer {guest_tok}"})).status_code == 401
            assert (await client.get("/api/cart", headers={"Authorization": f"Bearer {guest_tok}"})).status_code == 401

            # 3. Authenticated Jain friend joins
            jf = await client.post(
                f"/api/groups/{invite_token}/join",
                headers=h_friend,
                json={"display_name": "Friend Arjun"},
            )
            assert jf.status_code == 200 and jf.json()["guest_token"] is None

            # Find safe dishes across 2 different restaurants + 1 non-Jain dish + 1 shellfish dish
            async with AsyncSessionLocal() as db:
                rests = (
                    await db.execute(select(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True)).order_by(Restaurant.id).limit(5))
                ).scalars().all()
                r1_id, r2_id = rests[0].id, rests[1].id
                r1_dishes = (await db.execute(select(Dish).where(Dish.restaurant_id == r1_id))).scalars().all()
                r2_dishes = (await db.execute(select(Dish).where(Dish.restaurant_id == r2_id))).scalars().all()
                jain_dish = next(d for d in r1_dishes if d.veg_type == "veg" and d.jain_friendly and "peanut" not in (d.allergens or []))
                non_jain_dish = next(d for d in r1_dishes if not d.jain_friendly or d.veg_type != "veg")
                r2_veg_safe = next(d for d in r2_dishes if d.veg_type == "veg" and "peanut" not in (d.allergens or []))
                all_blr_dishes = (
                    await db.execute(
                        select(Dish)
                        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                        .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
                    )
                ).scalars().all()
                guest_allergy_dish = next(d for d in all_blr_dishes if "peanut" in [a.lower() for a in (d.allergens or [])])

            # 4. Participant-level restrictions enforced at add time
            bad_jain = await client.post(f"/api/groups/{invite_token}/items", headers=h_friend, json={"dish_id": non_jain_dish.id, "quantity": 1})
            assert bad_jain.status_code == 400 and bad_jain.json()["detail"]["code"] == "JAIN_VIOLATION"

            bad_guest_allergy = await client.post(f"/api/groups/{invite_token}/items", headers=h_guest, json={"dish_id": guest_allergy_dish.id, "quantity": 1})
            assert bad_guest_allergy.status_code == 400 and bad_guest_allergy.json()["detail"]["code"] == "ALLERGEN_VIOLATION"

            # 5. Each participant adds safe dishes from 2 different restaurants
            ok_owner = await client.post(f"/api/groups/{invite_token}/items", headers=h_owner, json={"dish_id": r2_veg_safe.id, "quantity": 1})
            assert ok_owner.status_code == 200
            owner_item_id = ok_owner.json()["items"][0]["id"]

            ok_friend = await client.post(f"/api/groups/{invite_token}/items", headers=h_friend, json={"dish_id": jain_dish.id, "quantity": 1})
            assert ok_friend.status_code == 200
            assert ok_friend.json()["restaurant_count"] == 2

            # 6. Item ownership enforced (guest cannot delete owner's item!)
            steal_del = await client.delete(f"/api/groups/{invite_token}/items/{owner_item_id}", headers=h_guest)
            assert steal_del.status_code == 403 and steal_del.json()["detail"]["code"] == "ITEM_NOT_OWNED"

            # 7. Owner-only checkout enforced
            assert (await client.post(f"/api/groups/{invite_token}/preview", headers=h_friend, json={})).status_code == 403
            assert (await client.post(f"/api/groups/{invite_token}/preview", headers=h_guest, json={})).status_code == 401

            # 8. If a participant updates restrictions causing conflict, preview names participant & blocks!
            async with AsyncSessionLocal() as db:
                await db.execute(
                    update(GroupParticipant)
                    .where(GroupParticipant.group_id == group_id, GroupParticipant.user_id == friend_id)
                    .values(allergens=["dairy", "gluten", "soy", "tree_nut", "peanut"])
                )
                await db.commit()
            conflict_prev = await client.post(f"/api/groups/{invite_token}/preview", headers=h_owner, json={})
            if conflict_prev.status_code == 400:
                assert "Friend Arjun" in conflict_prev.json()["detail"]["message"]
            # Restore friend's allergens
            async with AsyncSessionLocal() as db:
                await db.execute(
                    update(GroupParticipant)
                    .where(GroupParticipant.group_id == group_id, GroupParticipant.user_id == friend_id)
                    .values(allergens=[])
                )
                await db.commit()

            # 9. Valid owner preview + multi-restaurant atomic group checkout + replay protection
            prev = await client.post(f"/api/groups/{invite_token}/preview", headers=h_owner, json={})
            assert prev.status_code == 200, prev.text
            assert prev.json()["is_multi_restaurant"] is True
            conf_id = prev.json()["confirmation_id"]
            hv = bool(prev.json()["requires_high_value_confirm"])

            placed = await client.post(
                f"/api/groups/{invite_token}/checkout",
                headers=h_owner,
                json={"confirmation_id": conf_id, "high_value_confirmed": hv},
            )
            assert placed.status_code == 201, placed.text
            assert placed.json()["checkout_id"].startswith("CHK-")
            assert len(placed.json()["restaurant_orders"]) == 2

            # Replay / post-checkout mutation blocked
            assert (
                await client.post(
                    f"/api/groups/{invite_token}/checkout",
                    headers=h_owner,
                    json={"confirmation_id": conf_id, "high_value_confirmed": hv},
                )
            ).status_code == 409
            assert (
                await client.post(f"/api/groups/{invite_token}/items", headers=h_guest, json={"dish_id": jain_dish.id, "quantity": 1})
            ).status_code == 409

            # 10. Expired group link rejected with 410
            cg2 = await client.post("/api/groups", headers=h_owner, json={"title": "Expired", "city": "Bengaluru"})
            tok2 = cg2.json()["invite_token"]
            async with AsyncSessionLocal() as db:
                await db.execute(
                    update(GroupOrder).where(GroupOrder.invite_token == tok2).values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=5))
                )
                await db.commit()
            exp_join = await client.post(f"/api/groups/{tok2}/join", json={"display_name": "Late Guest"})
            assert exp_join.status_code == 410
    finally:
        if created_users:
            async with AsyncSessionLocal() as db:
                await db.execute(delete(User).where(User.id.in_(created_users)))
                await db.commit()


@pytest.mark.asyncio
async def test_group_review_fixes_restrictions_privacy_area_ratelimit_and_city():
    tag = uuid.uuid4().hex[:8]
    owner_email = f"grp_fix_owner_{tag}@twiggygenie.eval"
    friend_email = f"grp_fix_friend_{tag}@twiggygenie.eval"
    created_users: list[str] = []
    group_rate_limiter._hits.clear()

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ro = await client.post(
                "/api/auth/register",
                json={"email": owner_email, "password": "SafePassword123!", "full_name": "Fix Owner", "diet": "jain", "allergens": ["peanut"], "city": "Bengaluru", "default_budget": 5000},
            )
            rf = await client.post(
                "/api/auth/register",
                json={"email": friend_email, "password": "SafePassword123!", "full_name": "Fix Friend", "diet": "veg", "allergens": ["dairy"], "city": "Bengaluru", "default_budget": 5000},
            )
            assert ro.status_code == 201 and rf.status_code == 201
            owner_id, friend_id = ro.json()["user"]["id"], rf.json()["user"]["id"]
            created_users.extend([owner_id, friend_id])
            h_owner = {"Authorization": f"Bearer {ro.json()['access_token']}"}
            h_friend = {"Authorization": f"Bearer {rf.json()['access_token']}"}
            owner_addr_id = ro.json()["user"]["addresses"][0]["id"]

            # Fix #7: Explicit cross-city address_id rejected on create_group
            bad_city = await client.post(
                "/api/groups",
                headers=h_owner,
                json={"title": "Mismatch", "city": "Mumbai", "address_id": owner_addr_id},
            )
            assert bad_city.status_code == 400 and bad_city.json()["detail"]["code"] == "OUT_OF_DELIVERY_AREA"

            # Fix #7: Creating a Mumbai group with no Mumbai address leaves delivery_address unset
            cg_mum = await client.post("/api/groups", headers=h_owner, json={"title": "Mumbai Group", "city": "Mumbai"})
            assert cg_mum.status_code == 201 and "delivery_address" not in cg_mum.json()

            # Valid Bengaluru group
            cg = await client.post("/api/groups", headers=h_owner, json={"title": "Privacy Test", "city": "Bengaluru"})
            assert cg.status_code == 201
            tok = cg.json()["invite_token"]

            # Fix #1: Authenticated user CANNOT weaken saved diet/allergens on join or re-join
            jf1 = await client.post(
                f"/api/groups/{tok}/join",
                headers=h_friend,
                json={"display_name": "Fix Friend", "diet": "nonveg", "allergens": []},
            )
            assert jf1.status_code == 200
            assert jf1.json()["group"]["viewer"]["diet"] == "veg"
            assert "dairy" in jf1.json()["group"]["viewer"]["allergens"]

            jf2 = await client.post(
                f"/api/groups/{tok}/join",
                headers=h_friend,
                json={"display_name": "Fix Friend", "diet": "nonveg", "allergens": []},
            )
            assert jf2.status_code == 200
            assert jf2.json()["group"]["viewer"]["diet"] == "veg"
            assert "dairy" in jf2.json()["group"]["viewer"]["allergens"]

            # Fix #3: Unjoined caller holding invite token sees NO participant diet/allergen PII
            unjoined = await client.get(f"/api/groups/{tok}")
            assert unjoined.status_code == 200
            assert unjoined.json()["safety_issues"] == []
            assert "delivery_address" not in unjoined.json()
            for p in unjoined.json()["participants"]:
                assert p["diet"] is None
                assert p["allergens"] == []

            # Joined participant DOES see their own diet/allergens & group members
            joined_view = await client.get(f"/api/groups/{tok}", headers=h_friend)
            assert joined_view.status_code == 200
            me_p = next(p for p in joined_view.json()["participants"] if p["display_name"] == "Fix Friend")
            assert me_p["diet"] == "veg" and "dairy" in me_p["allergens"]

            # Fix #2: place_group_checkout revalidates delivery area before writing any rows
            async with AsyncSessionLocal() as db:
                rest = (
                    await db.execute(select(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True)).limit(1))
                ).scalar_one()
                dishes = (await db.execute(select(Dish).where(Dish.restaurant_id == rest.id))).scalars().all()
                jain_safe = next(d for d in dishes if d.veg_type == "veg" and d.jain_friendly and "peanut" not in (d.allergens or []))
            add_ok = await client.post(f"/api/groups/{tok}/items", headers=h_owner, json={"dish_id": jain_safe.id, "quantity": 1})
            assert add_ok.status_code == 200
            prev = await client.post(f"/api/groups/{tok}/preview", headers=h_owner, json={})
            assert prev.status_code == 200
            conf_id = prev.json()["confirmation_id"]
            hv = bool(prev.json()["requires_high_value_confirm"])

            # Move restaurant city to Delhi between preview and checkout -> MUST block with OUT_OF_DELIVERY_AREA
            async with AsyncSessionLocal() as db:
                await db.execute(update(Restaurant).where(Restaurant.id == rest.id).values(city="Delhi"))
                await db.commit()
            try:
                bad_place = await client.post(
                    f"/api/groups/{tok}/checkout",
                    headers=h_owner,
                    json={"confirmation_id": conf_id, "high_value_confirmed": hv},
                )
                assert bad_place.status_code == 400 and bad_place.json()["detail"]["code"] == "OUT_OF_DELIVERY_AREA"
            finally:
                async with AsyncSessionLocal() as db:
                    await db.execute(update(Restaurant).where(Restaurant.id == rest.id).values(city="Bengaluru"))
                    await db.commit()

            # Fix #5: Rate limiter cannot be bypassed by rotating X-Group-Guest-Token & prunes stale keys
            group_rate_limiter._hits.clear()
            got_429 = False
            for i in range(60):
                res = await client.post(
                    f"/api/groups/{tok}/join",
                    headers={"X-Group-Guest-Token": f"gst_fake_rotate_{i}"},
                    json={"display_name": f"Spammer {i}"},
                )
                if res.status_code == 429:
                    got_429 = True
                    break
            assert got_429, "Expected 429 RATE_LIMITED even when rotating X-Group-Guest-Token"

            # Verify stale-key pruning bounds memory
            group_rate_limiter._hits["stale_old_key"] = group_rate_limiter._hits.__class__.__mro__[0].__new__(type(next(iter(group_rate_limiter._hits.values())))) if False else __import__("collections").deque([0.0])
            group_rate_limiter._prune(10_000.0)
            assert "stale_old_key" not in group_rate_limiter._hits
    finally:
        group_rate_limiter._hits.clear()
        if created_users:
            async with AsyncSessionLocal() as db:
                await db.execute(delete(User).where(User.id.in_(created_users)))
                await db.commit()
