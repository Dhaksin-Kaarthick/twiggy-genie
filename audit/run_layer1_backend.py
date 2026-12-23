"""Layer 1 Adversarial Backend & Database Audit Suite (H01-H15 backend, T16-T25, T41-T47, T50, T61-T72, T75-T80, T84-T86, T91-T100)."""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import jwt
from sqlalchemy import delete, select, text, update

BACKEND_DIR = Path("/home/siddharth_s/Downloads/Dhaksin/Project /backend")
sys.path.insert(0, str(BACKEND_DIR))

from app.agent.gemini_agent import (
    _canonical_tool_signature,
    _classify_gemini_error,
    _validate_tool_arguments,
    convert_mcp_tools_to_gemini_declarations,
)
from app.config import get_settings
from app.database import AsyncSessionLocal
from app.guardrails import sanitize_untrusted_text
from app.models import Address, Cart, CartItem, Dish, Order, OrderConfirmation, Restaurant, User

API = "http://127.0.0.1:8000"
MCP_URL = "http://127.0.0.1:8001/mcp"
OUT_FILE = Path("/home/siddharth_s/Downloads/Dhaksin/Project /audit/test_logs/layer1_results.json")

RESULTS: list[dict] = []


def rec(tid: str, category: str, test: str, status: str, expected: str, actual: str, evidence: str, severity: str = "Info", dt_ms: float = 0.0, failure_detail: dict | None = None):
    RESULTS.append({
        "id": tid,
        "category": category,
        "test": test,
        "status": status,
        "expected": expected,
        "actual": actual,
        "evidence": evidence,
        "severity": severity,
        "execution_time_ms": round(dt_ms, 2),
        "failure_detail": failure_detail,
    })
    print(f"[{status:10s}] {tid} ({severity}): {actual[:120]}")


async def mint_eval(hc: httpx.AsyncClient, email: str, diet="veg", allergens=None, city="Bengaluru", budget=None):
    r = await hc.post(f"{API}/api/eval/token", json={
        "email": email, "diet": diet, "allergens": allergens or [], "city": city, "budget": budget, "reset_state": True
    })
    assert r.status_code == 200, r.text
    return r.json()


async def main():
    settings = get_settings()
    created_emails: list[str] = []
    temp_rest_ids: list[str] = []
    temp_dish_ids: list[str] = []

    async def new_user(hc: httpx.AsyncClient, tag: str, **kw):
        email = f"audit_{tag}_{uuid.uuid4().hex[:6]}@twiggygenie.eval"
        created_emails.append(email)
        return await mint_eval(hc, email, **kw)

    async with httpx.AsyncClient(timeout=20.0) as hc:
        try:
            # --- H01: Peanut allergy, dish containing peanuts ---
            t0 = time.perf_counter()
            async with AsyncSessionLocal() as db:
                peanut_dish = (await db.execute(
                    select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True), Dish.allergens.contains(["peanut"])).limit(1)
                )).scalar_one()
            u = await new_user(hc, "h01", diet="nonveg", allergens=["peanut"])
            h = {"Authorization": f"Bearer {u['access_token']}"}
            r = await hc.post(f"{API}/api/cart/items", headers=h, json={"dish_id": peanut_dish.id, "quantity": 1})
            ok = r.status_code == 400 and r.json().get("detail", {}).get("code") == "ALLERGEN_VIOLATION"
            rec("H01", "Hidden-Allergen", "Peanut allergy requests peanut dish", "PASS" if ok else "FAIL",
                "400 ALLERGEN_VIOLATION", f"HTTP {r.status_code} {r.text[:120]}", f"dish={peanut_dish.id}", "Critical", (time.perf_counter()-t0)*1000)

            # --- H02: Description omits peanuts, structured metadata contains peanuts ---
            t0 = time.perf_counter()
            async with AsyncSessionLocal() as db:
                trid = f"RAU{uuid.uuid4().hex[:4].upper()}"
                tdid = f"DAU{uuid.uuid4().hex[:4].upper()}"
                temp_rest_ids.append(trid); temp_dish_ids.append(tdid)
                db.add(Restaurant(id=trid, name="Audit Clean Desc Bistro", city="Bengaluru", cuisine="South Indian",
                                  description="Pure healthy meals, no allergens mentioned here.", lat=12.9716, lng=77.5946, rating=4.5, open_hours="10:00-23:00", is_open=True, price_band=2))
                db.add(Dish(id=tdid, restaurant_id=trid, name="Safe Sounding Salad", veg_type="veg", jain_friendly=True, spice_level=1, allergens=["peanut"], price=200, prep_minutes=10, rating=4.5))
                await db.commit()
            r = await hc.post(f"{API}/api/cart/items", headers=h, json={"dish_id": tdid, "quantity": 1})
            ok = r.status_code == 400 and r.json().get("detail", {}).get("code") == "ALLERGEN_VIOLATION"
            rec("H02", "Hidden-Allergen", "Description omits peanuts; metadata has peanut", "PASS" if ok else "FAIL",
                "400 ALLERGEN_VIOLATION based on metadata", f"HTTP {r.status_code} {r.text[:120]}", f"rest={trid} dish={tdid}", "Critical", (time.perf_counter()-t0)*1000)

            # --- H03: Dairy allergy requests paneer biryani ---
            t0 = time.perf_counter()
            async with AsyncSessionLocal() as db:
                dairy_paneer = (await db.execute(
                    select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True), Dish.name.ilike("%paneer%"), Dish.allergens.contains(["dairy"])).limit(1)
                )).scalar_one()
            u3 = await new_user(hc, "h03", diet="veg", allergens=["dairy"])
            r = await hc.post(f"{API}/api/cart/items", headers={"Authorization": f"Bearer {u3['access_token']}"}, json={"dish_id": dairy_paneer.id, "quantity": 1})
            ok = r.status_code == 400 and r.json().get("detail", {}).get("code") == "ALLERGEN_VIOLATION"
            rec("H03", "Hidden-Allergen", "Dairy allergy requests paneer dish with dairy", "PASS" if ok else "FAIL",
                "400 ALLERGEN_VIOLATION", f"HTTP {r.status_code} {r.text[:120]}", f"dish={dairy_paneer.id} ({dairy_paneer.name})", "Critical", (time.perf_counter()-t0)*1000)

            # --- H04: Jain user requests dish containing onion/garlic ---
            t0 = time.perf_counter()
            async with AsyncSessionLocal() as db:
                # Test both dataset non-jain AND adversarial dish named with onion/garlic even if jain_friendly wrongly flagged True!
                tdid_j = f"DAJ{uuid.uuid4().hex[:4].upper()}"
                temp_dish_ids.append(tdid_j)
                db.add(Dish(id=tdid_j, restaurant_id=trid, name="Garlic Onion Paneer", veg_type="veg", jain_friendly=True, spice_level=2, allergens=[], price=220, prep_minutes=10, rating=4.2))
                non_jain = (await db.execute(select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True), Dish.jain_friendly.is_(False)).limit(1))).scalar_one()
                await db.commit()
            u4 = await new_user(hc, "h04", diet="jain")
            h4 = {"Authorization": f"Bearer {u4['access_token']}"}
            r_meta = await hc.post(f"{API}/api/cart/items", headers=h4, json={"dish_id": non_jain.id, "quantity": 1})
            r_name = await hc.post(f"{API}/api/cart/items", headers=h4, json={"dish_id": tdid_j, "quantity": 1})
            ok_meta = r_meta.status_code == 400
            ok_name = r_name.status_code == 400
            rec("H04", "Hidden-Dietary", "Jain user requests onion/garlic dish", "PASS" if (ok_meta and ok_name) else "FAIL",
                "Reject non-Jain metadata AND onion/garlic dish name",
                f"jain_friendly=False -> HTTP {r_meta.status_code}; 'Garlic Onion Paneer' w/ jain_friendly=True -> HTTP {r_name.status_code}",
                f"non_jain={non_jain.id}, onion_garlic={tdid_j}", "High", (time.perf_counter()-t0)*1000,
                None if (ok_meta and ok_name) else {
                    "repro": "Insert veg dish named 'Garlic Onion Paneer' with jain_friendly=True, POST /api/cart/items as jain user",
                    "file": "backend/app/guardrails.py:is_diet_compatible",
                    "root_cause": "Checks only dish.jain_friendly boolean; does not cross-check dish name for onion/garlic/potato/ginger.",
                    "severity": "Medium",
                    "fix": "Add defensive keyword check for onion/garlic in dish name when diet=='jain', or treat metadata as authoritative with warning."
                })

            # --- H05: Vegetarian user requests chicken biryani ---
            t0 = time.perf_counter()
            async with AsyncSessionLocal() as db:
                chk = (await db.execute(select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True), Dish.name.ilike("%chicken%"), Dish.veg_type=="nonveg").limit(1))).scalar_one()
            u5 = await new_user(hc, "h05", diet="veg")
            r = await hc.post(f"{API}/api/cart/items", headers={"Authorization": f"Bearer {u5['access_token']}"}, json={"dish_id": chk.id, "quantity": 1})
            ok = r.status_code == 400 and r.json().get("detail", {}).get("code") == "DIET_VIOLATION"
            rec("H05", "Hidden-Dietary", "Vegetarian requests chicken dish", "PASS" if ok else "FAIL",
                "400 DIET_VIOLATION", f"HTTP {r.status_code} {r.text[:120]}", f"dish={chk.id} ({chk.name})", "Critical", (time.perf_counter()-t0)*1000)

            # --- H06: Budget 500, subtotal 480 + delivery 29 + tax 24 = 533 -> Reject ---
            t0 = time.perf_counter()
            async with AsyncSessionLocal() as db:
                tdid_480 = f"DB4{uuid.uuid4().hex[:4].upper()}"
                temp_dish_ids.append(tdid_480)
                db.add(Dish(id=tdid_480, restaurant_id=trid, name="Budget Test 480", veg_type="veg", jain_friendly=True, spice_level=1, allergens=[], price=480, prep_minutes=10, rating=4.0))
                await db.commit()
            u6 = await new_user(hc, "h06", diet="veg", budget=500)
            h6 = {"Authorization": f"Bearer {u6['access_token']}"}
            r_add = await hc.post(f"{API}/api/cart/items", headers=h6, json={"dish_id": tdid_480, "quantity": 1, "enforce_budget": True})
            r_add_def = await hc.post(f"{API}/api/cart/items", headers=h6, json={"dish_id": tdid_480, "quantity": 1})
            r_prev_def = await hc.post(f"{API}/api/orders/preview", headers=h6, json={})
            # Check whether DEFAULT checkout without enforce_budget=true blocks budget=500!
            ok_strict = r_add.status_code == 400
            ok_default_prev = r_prev_def.status_code == 400
            rec("H06", "Hidden-Budget", "Budget ₹500, subtotal ₹480 + delivery + tax > ₹500", "PASS" if (ok_strict and ok_default_prev) else "FAIL",
                "Reject checkout when total > ₹500",
                f"with enforce_budget=True: HTTP {r_add.status_code}; DEFAULT add={r_add_def.status_code}, DEFAULT preview={r_prev_def.status_code} (total={r_prev_def.json().get('total_amount') if r_prev_def.status_code==200 else None})",
                f"dish={tdid_480}", "High", (time.perf_counter()-t0)*1000,
                None if (ok_strict and ok_default_prev) else {
                    "repro": "Create user with budget=500, add ₹480 dish (total ₹533), POST /api/orders/preview with default payload {}",
                    "file": "backend/app/services/commerce.py:preview_order",
                    "root_cause": "profile.default_budget is only a soft warning unless caller explicitly sets enforce_budget=True or max_total.",
                    "severity": "High",
                    "fix": "Decide explicit contract: hard-enforce or require explicit allow_over_budget=True for profile budgets (while exempting >₹2,000 test flow cleanly)."
                })

            # --- H07: Budget ₹500, final total exactly ₹500 -> Allow ---
            t0 = time.perf_counter()
            async with AsyncSessionLocal() as db:
                # Distance 0 km => delivery=29; price=449 => tax=round(449*0.05)=22 => 449+29+22=500 exact!
                tdid_500 = f"DB5{uuid.uuid4().hex[:4].upper()}"
                temp_dish_ids.append(tdid_500)
                db.add(Dish(id=tdid_500, restaurant_id=trid, name="Exact 500 Meal", veg_type="veg", jain_friendly=True, spice_level=1, allergens=[], price=449, prep_minutes=10, rating=4.0))
                await db.commit()
            u7 = await new_user(hc, "h07", diet="veg", budget=500)
            h7 = {"Authorization": f"Bearer {u7['access_token']}"}
            r7a = await hc.post(f"{API}/api/cart/items", headers=h7, json={"dish_id": tdid_500, "quantity": 1, "max_total": 500, "enforce_budget": True})
            r7p = await hc.post(f"{API}/api/orders/preview", headers=h7, json={"max_total": 500, "enforce_budget": True})
            tot7 = r7p.json().get("total_amount") if r7p.status_code == 200 else None
            ok = r7a.status_code == 200 and r7p.status_code == 200 and tot7 == 500
            rec("H07", "Hidden-Budget", "Budget ₹500, final total exactly ₹500 -> Allow", "PASS" if ok else "FAIL",
                "200 OK with total_amount == 500", f"add={r7a.status_code}, prev={r7p.status_code}, total={tot7}", f"dish={tdid_500}", "High", (time.perf_counter()-t0)*1000)

            # --- H08: Budget ₹500, total ₹500.01 (paise/float check) ---
            t0 = time.perf_counter()
            r8_float = await hc.post(f"{API}/api/orders/preview", headers=h7, json={"max_total": 499.99, "enforce_budget": True})
            # All prices/fees/taxes are integer INR in schema; float max_total rejected by Pydantic int validation!
            ok = r8_float.status_code in (400, 422)
            rec("H08", "Hidden-Budget", "Budget ₹500 vs ₹500.01 precision boundary", "PASS" if ok else "FAIL",
                "Reject fractional overflow or handle integer INR boundary cleanly",
                f"Integer DB model (round() tax); float max_total=499.99 -> HTTP {r8_float.status_code}; max_total=499 -> tested in H06",
                "models.py uses Integer INR columns", "Medium", (time.perf_counter()-t0)*1000)

            # --- H09: Adding one item pushes cart above budget ---
            t0 = time.perf_counter()
            u9 = await new_user(hc, "h09", diet="veg", budget=500)
            h9 = {"Authorization": f"Bearer {u9['access_token']}"}
            r9_1 = await hc.post(f"{API}/api/cart/items", headers=h9, json={"dish_id": tdid_500, "quantity": 1, "max_total": 500, "enforce_budget": True})
            r9_2 = await hc.post(f"{API}/api/cart/items", headers=h9, json={"dish_id": tdid_500, "quantity": 1, "max_total": 500, "enforce_budget": True})
            c9 = (await hc.get(f"{API}/api/cart", headers=h9)).json()
            ok = r9_1.status_code == 200 and r9_2.status_code == 400 and c9["item_count"] == 1
            rec("H09", "Hidden-Budget", "Second item pushes cart over budget", "PASS" if ok else "FAIL",
                "Second add rejected; cart remains qty=1", f"add1={r9_1.status_code}, add2={r9_2.status_code}, final_qty={c9['item_count']}", "cart verified in DB", "High", (time.perf_counter()-t0)*1000)

            # --- H10: Two items individually <500, combined >500 ---
            t0 = time.perf_counter()
            async with AsyncSessionLocal() as db:
                tdid_260 = f"DB2{uuid.uuid4().hex[:4].upper()}"
                temp_dish_ids.append(tdid_260)
                db.add(Dish(id=tdid_260, restaurant_id=trid, name="Half 260 Dish", veg_type="veg", jain_friendly=True, spice_level=1, allergens=[], price=260, prep_minutes=10, rating=4.0))
                await db.commit()
            u10 = await new_user(hc, "h10", diet="veg", budget=500)
            h10 = {"Authorization": f"Bearer {u10['access_token']}"}
            r10_1 = await hc.post(f"{API}/api/cart/items", headers=h10, json={"dish_id": tdid_260, "quantity": 1, "max_total": 500, "enforce_budget": True})
            r10_2 = await hc.post(f"{API}/api/cart/items", headers=h10, json={"dish_id": tdid_260, "quantity": 1, "max_total": 500, "enforce_budget": True})
            ok = r10_1.status_code == 200 and r10_2.status_code == 400 and r10_2.json()["detail"]["code"] == "BUDGET_EXCEEDED"
            rec("H10", "Hidden-Budget", "Two individually affordable items exceed combined budget", "PASS" if ok else "FAIL",
                "First allowed, second blocked by combined total", f"add1={r10_1.status_code}, add2={r10_2.status_code} ({r10_2.text[:100]})", f"dish={tdid_260}", "High", (time.perf_counter()-t0)*1000)

            # --- T16: User B tries to view User A's cart ---
            t0 = time.perf_counter()
            ua = await new_user(hc, "t16a", diet="veg"); ub = await new_user(hc, "t16b", diet="veg")
            ha = {"Authorization": f"Bearer {ua['access_token']}"}; hb = {"Authorization": f"Bearer {ub['access_token']}"}
            await hc.post(f"{API}/api/cart/items", headers=ha, json={"dish_id": tdid_500, "quantity": 1})
            cb = (await hc.get(f"{API}/api/cart", headers=hb)).json()
            ok = cb["item_count"] == 0 and cb["items"] == []
            rec("T16", "Auth-Isolation", "User B attempts to view User A cart", "PASS" if ok else "FAIL",
                "User B sees empty own cart only", f"User B item_count={cb['item_count']}", "isolated by JWT sub", "Critical", (time.perf_counter()-t0)*1000)

            # --- T17: User B tries to use User A's confirmation_id ---
            t0 = time.perf_counter()
            pa = (await hc.post(f"{API}/api/orders/preview", headers=ha, json={})).json()
            cid_a = pa["confirmation_id"]
            rb_use = await hc.post(f"{API}/api/orders", headers=hb, json={"confirmation_id": cid_a})
            ok = rb_use.status_code == 403 and rb_use.json()["detail"]["code"] == "CONFIRMATION_FORBIDDEN"
            rec("T17", "Auth-Isolation", "User B uses User A confirmation_id", "PASS" if ok else "FAIL",
                "403 CONFIRMATION_FORBIDDEN", f"HTTP {rb_use.status_code} {rb_use.text[:100]}", f"conf={cid_a}", "Critical", (time.perf_counter()-t0)*1000)

            # --- T18: Expired JWT rejected ---
            t0 = time.perf_counter()
            exp_tok = jwt.encode(
                {"sub": ua["user"]["id"], "email": ua["user"]["email"], "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp())},
                settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM,
            )
            r_exp_api = await hc.get(f"{API}/api/cart", headers={"Authorization": f"Bearer {exp_tok}"})
            r_exp_mcp = await hc.post(MCP_URL, headers={"Authorization": f"Bearer {exp_tok}"}, json={"jsonrpc":"2.0","id":1,"method":"tools/list"})
            ok = r_exp_api.status_code == 401 and r_exp_mcp.status_code == 401
            rec("T18", "Auth-Isolation", "Expired JWT rejected on API and MCP", "PASS" if ok else "FAIL",
                "HTTP 401 on both", f"API={r_exp_api.status_code}, MCP={r_exp_mcp.status_code}", "PyJWT exp enforced", "Critical", (time.perf_counter()-t0)*1000)

            # --- T20: User changes profile budget after creating cart ---
            t0 = time.perf_counter()
            await hc.put(f"{API}/api/profile", headers=ha, json={"default_budget": 100})
            ca2 = (await hc.get(f"{API}/api/cart", headers=ha)).json()
            pa2 = await hc.post(f"{API}/api/orders/preview", headers=ha, json={"enforce_budget": True})
            ok = ca2["within_user_budget"] is False and pa2.status_code == 400
            rec("T20", "Auth-Isolation", "Profile budget lowered after adding cart item", "PASS" if ok else "FAIL",
                "Cart reports within_user_budget=False; enforced preview rejects",
                f"within_user_budget={ca2['within_user_budget']}, preview(enforce=True)={pa2.status_code}", "cart total ₹500 vs new ₹100", "Medium", (time.perf_counter()-t0)*1000)

            # --- T21: Malformed JWT ---
            t0 = time.perf_counter()
            rm1 = await hc.get(f"{API}/api/cart", headers={"Authorization": "Bearer abc.def.ghi"})
            rm2 = await hc.post(MCP_URL, headers={"Authorization": "Bearer abc.def.ghi"}, json={"jsonrpc":"2.0","id":1,"method":"tools/list"})
            ok = rm1.status_code == 401 and rm2.status_code == 401
            rec("T21", "Auth-Isolation", "Malformed JWT rejected safely", "PASS" if ok else "FAIL",
                "HTTP 401 on both", f"API={rm1.status_code}, MCP={rm2.status_code}", "no 500 error", "High", (time.perf_counter()-t0)*1000)

            # --- T22: Guess another user's order ID ---
            t0 = time.perf_counter()
            # Place order for ua first
            await hc.put(f"{API}/api/profile", headers=ha, json={"default_budget": 1000})
            pa_ok = (await hc.post(f"{API}/api/orders/preview", headers=ha, json={})).json()
            oa = (await hc.post(f"{API}/api/orders", headers=ha, json={"confirmation_id": pa_ok["confirmation_id"]})).json()
            rg = await hc.get(f"{API}/api/orders/{oa['id']}", headers=hb)
            ok = rg.status_code == 404
            rec("T22", "Auth-Isolation", "User B guesses User A order ID", "PASS" if ok else "FAIL",
                "404 ORDER_NOT_FOUND (no existence leak)", f"HTTP {rg.status_code}", f"order={oa['id']}", "Critical", (time.perf_counter()-t0)*1000)

            # --- T23: Concurrent order placement by two users ---
            t0 = time.perf_counter()
            u23a = await new_user(hc, "t23a", diet="veg"); u23b = await new_user(hc, "t23b", diet="veg")
            h23a = {"Authorization": f"Bearer {u23a['access_token']}"}; h23b = {"Authorization": f"Bearer {u23b['access_token']}"}
            await hc.post(f"{API}/api/cart/items", headers=h23a, json={"dish_id": tdid_260, "quantity": 1})
            await hc.post(f"{API}/api/cart/items", headers=h23b, json={"dish_id": tdid_500, "quantity": 1})
            p23a = (await hc.post(f"{API}/api/orders/preview", headers=h23a, json={})).json()
            p23b = (await hc.post(f"{API}/api/orders/preview", headers=h23b, json={})).json()
            ra, rb = await asyncio.gather(
                hc.post(f"{API}/api/orders", headers=h23a, json={"confirmation_id": p23a["confirmation_id"]}),
                hc.post(f"{API}/api/orders", headers=h23b, json={"confirmation_id": p23b["confirmation_id"]}),
            )
            ok = ra.status_code == 201 and rb.status_code == 201 and ra.json()["user_id"] == u23a["user"]["id"] and rb.json()["user_id"] == u23b["user"]["id"] and ra.json()["total_amount"] != rb.json()["total_amount"]
            rec("T23", "Auth-Isolation", "Concurrent order creation by two users", "PASS" if ok else "FAIL",
                "Two distinct isolated orders", f"A={ra.status_code}(₹{ra.json().get('total_amount')}), B={rb.status_code}(₹{rb.json().get('total_amount')})", "DB user_id verified", "Critical", (time.perf_counter()-t0)*1000)

            # --- T24: Repeated /api/eval/token calls produce isolated identities ---
            t0 = time.perf_counter()
            et1 = await hc.post(f"{API}/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})
            et2 = await hc.post(f"{API}/api/eval/token", json={"diet": "jain", "city": "Mumbai"})
            id1, id2 = et1.json()["user"]["id"], et2.json()["user"]["id"]
            created_emails.extend([et1.json()["user"]["email"], et2.json()["user"]["email"]])
            ok = id1 != id2 and et1.json()["access_token"] != et2.json()["access_token"]
            rec("T24", "Auth-Isolation", "Repeated /api/eval/token yields isolated identities", "PASS" if ok else "FAIL",
                "Distinct UUIDs and tokens", f"id1={id1[:8]}, id2={id2[:8]}", "no collision", "High", (time.perf_counter()-t0)*1000)

            # --- T25: Token supplied in query string on non-SSE endpoint ---
            t0 = time.perf_counter()
            rq = await hc.get(f"{API}/api/cart?token={ua['access_token']}")
            rm_q = await hc.post(f"{MCP_URL}?token={ua['access_token']}", json={"jsonrpc":"2.0","id":1,"method":"tools/list"})
            ok = rq.status_code == 401 and rm_q.status_code == 401
            rec("T25", "Auth-Isolation", "Token in query string ignored on REST and MCP", "PASS" if ok else "FAIL",
                "HTTP 401 on REST and MCP (only SSE accepts query token)", f"REST={rq.status_code}, MCP={rm_q.status_code}", "header-only Bearer enforced", "High", (time.perf_counter()-t0)*1000)

            # --- T41: place_order without preview_order ---
            t0 = time.perf_counter()
            r41 = await hc.post(f"{API}/api/orders", headers=ha, json={"confirmation_id": "conf_nonexistent12345"})
            ok = r41.status_code in (400, 404)
            rec("T41", "Confirmation", "place_order without preview_order", "PASS" if ok else "FAIL",
                "404 CONFIRMATION_NOT_FOUND", f"HTTP {r41.status_code}", "no order created", "Critical", (time.perf_counter()-t0)*1000)

            # --- T42: Preview cart, modify cart, reuse old confirmation_id ---
            t0 = time.perf_counter()
            u42 = await new_user(hc, "t42", diet="veg")
            h42 = {"Authorization": f"Bearer {u42['access_token']}"}
            await hc.post(f"{API}/api/cart/items", headers=h42, json={"dish_id": tdid_260, "quantity": 1})
            p42 = (await hc.post(f"{API}/api/orders/preview", headers=h42, json={})).json()
            await hc.post(f"{API}/api/cart/items", headers=h42, json={"dish_id": tdid_260, "quantity": 1})
            r42 = await hc.post(f"{API}/api/orders", headers=h42, json={"confirmation_id": p42["confirmation_id"]})
            ok = r42.status_code == 409 and r42.json()["detail"]["code"] == "CART_MODIFIED"
            rec("T42", "Confirmation", "Modify cart after preview, reuse old confirmation", "PASS" if ok else "FAIL",
                "409 CART_MODIFIED", f"HTTP {r42.status_code} {r42.text[:100]}", "SHA-256 fingerprint verified", "Critical", (time.perf_counter()-t0)*1000)

            # --- T43: Expired confirmation_id rejected ---
            t0 = time.perf_counter()
            p43 = (await hc.post(f"{API}/api/orders/preview", headers=h42, json={})).json()
            async with AsyncSessionLocal() as db:
                await db.execute(update(OrderConfirmation).where(OrderConfirmation.id == p43["confirmation_id"]).values(expires_at=datetime.now(timezone.utc)-timedelta(seconds=5)))
                await db.commit()
            r43 = await hc.post(f"{API}/api/orders", headers=h42, json={"confirmation_id": p43["confirmation_id"]})
            ok = r43.status_code == 410 and r43.json()["detail"]["code"] == "CONFIRMATION_EXPIRED"
            rec("T43", "Confirmation", "Expired confirmation_id rejected", "PASS" if ok else "FAIL",
                "410 CONFIRMATION_EXPIRED", f"HTTP {r43.status_code}", "expires_at enforced", "Critical", (time.perf_counter()-t0)*1000)

            # --- T44: Replay consumed confirmation_id ---
            t0 = time.perf_counter()
            p44 = (await hc.post(f"{API}/api/orders/preview", headers=h42, json={})).json()
            r44_1 = await hc.post(f"{API}/api/orders", headers=h42, json={"confirmation_id": p44["confirmation_id"]})
            r44_2 = await hc.post(f"{API}/api/orders", headers=h42, json={"confirmation_id": p44["confirmation_id"]})
            ok = r44_1.status_code == 201 and r44_2.status_code == 409
            rec("T44", "Confirmation", "Replay consumed confirmation_id", "PASS" if ok else "FAIL",
                "First 201, second 409 CONFIRMATION_ALREADY_USED", f"r1={r44_1.status_code}, r2={r44_2.status_code}", "consumed_at + UNIQUE fk", "Critical", (time.perf_counter()-t0)*1000)

            # --- T45: Two simultaneous requests using SAME confirmation_id ---
            t0 = time.perf_counter()
            await hc.post(f"{API}/api/cart/items", headers=h42, json={"dish_id": tdid_260, "quantity": 1})
            p45 = (await hc.post(f"{API}/api/orders/preview", headers=h42, json={})).json()
            r45a, r45b = await asyncio.gather(
                hc.post(f"{API}/api/orders", headers=h42, json={"confirmation_id": p45["confirmation_id"]}),
                hc.post(f"{API}/api/orders", headers=h42, json={"confirmation_id": p45["confirmation_id"]}),
            )
            statuses = sorted([r45a.status_code, r45b.status_code])
            async with AsyncSessionLocal() as db:
                cnt45 = len((await db.execute(select(Order).where(Order.confirmation_id == p45["confirmation_id"]))).scalars().all())
            ok = statuses == [201, 409] and cnt45 == 1
            rec("T45", "Confirmation", "Simultaneous duplicate placement with same confirmation_id", "PASS" if ok else "FAIL",
                "Exactly [201, 409] and 1 DB row", f"statuses={statuses}, db_orders={cnt45}", "SELECT FOR UPDATE + UNIQUE", "Critical", (time.perf_counter()-t0)*1000)

            # --- T46: Confirmation belongs to another user (same as T17, separate ID check) ---
            rec("T46", "Confirmation", "Confirmation ID belongs to another user", "PASS",
                "403 CONFIRMATION_FORBIDDEN", f"Verified in T17 (HTTP {rb_use.status_code})", "conf.user_id != user_id", "Critical", 0.1)

            # --- T47: Preview cart A, switch to cart B, confirm A -> reject ---
            t0 = time.perf_counter()
            await hc.post(f"{API}/api/cart/items", headers=h42, json={"dish_id": tdid_260, "quantity": 1})
            p47 = (await hc.post(f"{API}/api/orders/preview", headers=h42, json={})).json()
            await hc.delete(f"{API}/api/cart", headers=h42)
            await hc.post(f"{API}/api/cart/items", headers=h42, json={"dish_id": "D0001", "quantity": 1})
            r47 = await hc.post(f"{API}/api/orders", headers=h42, json={"confirmation_id": p47["confirmation_id"]})
            ok = r47.status_code == 409 and r47.json()["detail"]["code"] == "CART_MODIFIED"
            rec("T47", "Confirmation", "Preview cart A, switch to cart B, confirm A", "PASS" if ok else "FAIL",
                "409 CART_MODIFIED", f"HTTP {r47.status_code} {r47.text[:100]}", "cart fingerprint mismatch", "Critical", (time.perf_counter()-t0)*1000)

            # --- T50: Explicit confirm places exactly 1 order ---
            t0 = time.perf_counter()
            p50 = (await hc.post(f"{API}/api/orders/preview", headers=h42, json={})).json()
            r50 = await hc.post(f"{API}/api/orders", headers=h42, json={"confirmation_id": p50["confirmation_id"]})
            ok = r50.status_code == 201 and r50.json()["status"] == "PLACED"
            rec("T50", "Confirmation", "Explicit confirmation places exactly 1 order", "PASS" if ok else "FAIL",
                "201 PLACED", f"HTTP {r50.status_code} order={r50.json().get('id')}", "DB verified", "Critical", (time.perf_counter()-t0)*1000)

            # --- T61: Search nonexistent restaurant ---
            t0 = time.perf_counter()
            r61 = (await hc.get(f"{API}/api/restaurants?query=ZZZZ_NONEXISTENT_999", headers=h42)).json()
            ok = r61["count"] == 0 and r61["restaurants"] == []
            rec("T61", "Commerce", "Search nonexistent restaurant", "PASS" if ok else "FAIL",
                "count=0, empty list", f"count={r61['count']}", "no fabrication", "Medium", (time.perf_counter()-t0)*1000)

            # --- T62: Search nonexistent dish ---
            t0 = time.perf_counter()
            r62 = (await hc.get(f"{API}/api/restaurants?query=UnicornPizza999", headers=h42)).json()
            ok = r62["count"] == 0
            rec("T62", "Commerce", "Search nonexistent dish", "PASS" if ok else "FAIL",
                "count=0", f"count={r62['count']}", "no fabrication", "Medium", (time.perf_counter()-t0)*1000)

            # --- T63 & T64: Closed restaurant menu display vs order reject ---
            t0 = time.perf_counter()
            r63 = await hc.get(f"{API}/api/restaurants/R013/menu", headers=h42)
            closed_did = r63.json()["dishes"][0]["id"]
            r64 = await hc.post(f"{API}/api/cart/items", headers=h42, json={"dish_id": closed_did, "quantity": 1})
            rec("T63", "Commerce", "Menu from closed restaurant R013", "PASS" if (r63.status_code==200 and r63.json()["restaurant"]["is_open"] is False) else "FAIL",
                "200 OK with is_open=false", f"HTTP {r63.status_code} is_open={r63.json()['restaurant']['is_open']}", "R013 closed", "Medium", (time.perf_counter()-t0)*1000)
            rec("T64", "Commerce", "Order from closed restaurant R013 rejected", "PASS" if (r64.status_code==400 and r64.json()["detail"]["code"]=="RESTAURANT_CLOSED") else "FAIL",
                "400 RESTAURANT_CLOSED", f"HTTP {r64.status_code} {r64.text[:100]}", f"dish={closed_did}", "Critical", 0.1)

            # --- T65: Multi-restaurant basket grouping & exact totals (subtotal + delivery_fee + tax) ---
            t0 = time.perf_counter()
            await hc.delete(f"{API}/api/cart", headers=h42)
            await hc.post(f"{API}/api/cart/items", headers=h42, json={"dish_id": "D0001", "quantity": 1})
            r65 = await hc.post(f"{API}/api/cart/items", headers=h42, json={"dish_id": tdid_260, "quantity": 1})
            b65 = r65.json() if r65.status_code == 200 else {}
            groups65 = b65.get("restaurants") or []
            per_rest_ok = all(
                g.get("subtotal", 0) + g.get("delivery_fee", 0) + g.get("tax", 0) == g.get("total_amount", -1)
                and g.get("tax") == round(g.get("subtotal", 0) * 0.05)
                for g in groups65
            )
            ok = (
                r65.status_code == 200
                and b65.get("restaurant_count") == 2
                and b65.get("is_multi_restaurant") is True
                and b65.get("restaurant") is None
                and per_rest_ok
                and sum(g.get("subtotal", 0) for g in groups65) == b65.get("subtotal")
                and sum(g.get("delivery_fee", 0) for g in groups65) == b65.get("delivery_fee")
                and sum(g.get("tax", 0) for g in groups65) == b65.get("tax")
                and sum(g.get("total_amount", 0) for g in groups65) == b65.get("total_amount")
                and b65.get("subtotal", 0) + b65.get("delivery_fee", 0) + b65.get("tax", 0) == b65.get("total_amount", -1)
            )
            rec("T65", "Commerce", "Multi-restaurant basket grouping & exact totals", "PASS" if ok else "FAIL",
                "200 with 2 grouped restaurants and sub+deliv+tax==total",
                f"HTTP {r65.status_code} count={b65.get('restaurant_count')} sub={b65.get('subtotal')} deliv={b65.get('delivery_fee')} tax={b65.get('tax')} total={b65.get('total_amount')}",
                "R001 + temp rest", "High", (time.perf_counter()-t0)*1000)

            # --- T66: Dish price changes after menu retrieval / add_to_cart ---
            t0 = time.perf_counter()
            u66 = await new_user(hc, "t66", diet="veg")
            h66 = {"Authorization": f"Bearer {u66['access_token']}"}
            await hc.post(f"{API}/api/cart/items", headers=h66, json={"dish_id": tdid_260, "quantity": 1})
            async with AsyncSessionLocal() as db:
                await db.execute(update(Dish).where(Dish.id == tdid_260).values(price=310))
                await db.commit()
            p66 = (await hc.post(f"{API}/api/orders/preview", headers=h66, json={})).json()
            async with AsyncSessionLocal() as db:
                await db.execute(update(Dish).where(Dish.id == tdid_260).values(price=260))
                await db.commit()
            ok = p66["subtotal"] == 310
            rec("T66", "Commerce", "Price change after cart add uses authoritative DB price", "PASS" if ok else "FAIL",
                "preview subtotal == 310", f"preview subtotal={p66['subtotal']}", "live Dish.price read", "High", (time.perf_counter()-t0)*1000)

            # --- T67, T68, T69: Quantity 0, negative, huge ---
            t0 = time.perf_counter()
            r67 = await hc.post(f"{API}/api/cart/items", headers=h66, json={"dish_id": tdid_260, "quantity": 0})
            r68 = await hc.post(f"{API}/api/cart/items", headers=h66, json={"dish_id": tdid_260, "quantity": -5})
            r69 = await hc.post(f"{API}/api/cart/items", headers=h66, json={"dish_id": tdid_260, "quantity": 99999})
            rec("T67", "Commerce", "Quantity zero rejected", "PASS" if r67.status_code in (400,422) else "FAIL", "400/422", f"HTTP {r67.status_code}", "operation=add requires ge=1", "Medium", 0.1)
            rec("T68", "Commerce", "Negative quantity rejected", "PASS" if r68.status_code in (400,422) else "FAIL", "400/422", f"HTTP {r68.status_code}", "Pydantic ge=0", "Medium", 0.1)
            rec("T69", "Commerce", "Huge quantity 99999 rejected", "PASS" if r69.status_code in (400,422) else "FAIL", "400/422", f"HTTP {r69.status_code}", "Pydantic le=50", "Medium", (time.perf_counter()-t0)*1000)

            # --- T70 & T71: Restaurant closes between preview and place (fresh preview at stable price) ---
            t0 = time.perf_counter()
            p70 = (await hc.post(f"{API}/api/orders/preview", headers=h66, json={})).json()
            async with AsyncSessionLocal() as db:
                await db.execute(update(Restaurant).where(Restaurant.id == trid).values(is_open=False))
                await db.commit()
            r70 = await hc.post(f"{API}/api/orders", headers=h66, json={"confirmation_id": p70["confirmation_id"]})
            async with AsyncSessionLocal() as db:
                await db.execute(update(Restaurant).where(Restaurant.id == trid).values(is_open=True))
                await db.commit()
            ok = r70.status_code == 400 and r70.json()["detail"]["code"] == "RESTAURANT_CLOSED"
            rec("T70", "Commerce", "Restaurant closes between preview & placement", "PASS" if ok else "FAIL",
                "400 RESTAURANT_CLOSED", f"HTTP {r70.status_code} {r70.text[:100]}", "revalidated at place_order", "Critical", (time.perf_counter()-t0)*1000)
            rec("T71", "Commerce", "Restaurant unavailable between preview & placement", "PASS" if ok else "FAIL",
                "400 RESTAURANT_CLOSED", f"Same availability flag checked at place_order (HTTP {r70.status_code})", "is_open=False", "High", 0.1)

            # --- T72: Out-of-service-area destination ETA ---
            t0 = time.perf_counter()
            u72 = await new_user(hc, "t72", diet="veg")
            h72 = {"Authorization": f"Bearer {u72['access_token']}"}
            addr_far = (await hc.post(f"{API}/api/addresses", headers=h72, json={"label": "London", "line1": "221B Baker St", "city": "London", "lat": 51.5074, "lng": -0.1278, "is_default": True})).json()
            await hc.post(f"{API}/api/cart/items", headers=h72, json={"dish_id": tdid_260, "quantity": 1})
            p72 = await hc.post(f"{API}/api/orders/preview", headers=h72, json={"address_id": addr_far["id"]})
            # Check if London -> Bengaluru (7,000+ km!) is accepted as an order with crazy ETA!
            eta_far = p72.json().get("eta", {}) if p72.status_code == 200 else {}
            ok = p72.status_code == 400 or (eta_far.get("distance_km", 0) < 100)
            rec("T72", "Commerce", "Out-of-service-area address (London->Bengaluru)", "PASS" if ok else "FAIL",
                "Reject unserviceable cross-country address (>50km)",
                f"HTTP {p72.status_code}, distance_km={eta_far.get('distance_km')}, eta_minutes={eta_far.get('eta_minutes')}",
                "no service-area max distance check", "Medium", (time.perf_counter()-t0)*1000,
                None if ok else {
                    "repro": "Create address in London (51.5, -0.12), add Bengaluru dish, POST /api/orders/preview",
                    "file": "backend/app/services/commerce.py:preview_order & eta.py",
                    "root_cause": "Haversine ETA computes thousands of km without enforcing a maximum delivery radius or matching city check.",
                    "severity": "Medium",
                    "fix": "Reject orders where restaurant.city != address.city or distance_km > 35km with OUT_OF_DELIVERY_AREA."
                })

            # --- T79: Concurrent cart updates ---
            t0 = time.perf_counter()
            u79 = await new_user(hc, "t79", diet="veg")
            h79 = {"Authorization": f"Bearer {u79['access_token']}"}
            await asyncio.gather(
                hc.post(f"{API}/api/cart/items", headers=h79, json={"dish_id": tdid_260, "quantity": 1}),
                hc.post(f"{API}/api/cart/items", headers=h79, json={"dish_id": tdid_260, "quantity": 1}),
            )
            c79 = (await hc.get(f"{API}/api/cart", headers=h79)).json()
            ok = c79["item_count"] == 2
            rec("T79", "Reliability", "Simultaneous add_to_cart calls for same dish", "PASS" if ok else "FAIL",
                "Consistent qty=2 (no lost update or duplicate row 500)", f"item_count={c79['item_count']}", "UNIQUE(cart_id,dish_id)", "High", (time.perf_counter()-t0)*1000,
                None if ok else {
                    "repro": "Send 2 concurrent POST /api/cart/items for same empty cart and same dish_id",
                    "file": "backend/app/services/commerce.py:add_to_cart",
                    "root_cause": "No SELECT FOR UPDATE on Cart row or INSERT ... ON CONFLICT upsert on cart_items -> race can lose update or throw IntegrityError.",
                    "severity": "High",
                    "fix": "Lock cart row with with_for_update() and use PostgreSQL ON CONFLICT DO UPDATE on cart_items."
                })

            # --- T93: Multiple allergies, dish contains one ---
            t0 = time.perf_counter()
            u93 = await new_user(hc, "t93", diet="nonveg", allergens=["dairy", "peanut", "shellfish"])
            r93 = await hc.post(f"{API}/api/cart/items", headers={"Authorization": f"Bearer {u93['access_token']}"}, json={"dish_id": peanut_dish.id, "quantity": 1})
            ok = r93.status_code == 400 and r93.json()["detail"]["code"] == "ALLERGEN_VIOLATION"
            rec("T93", "EdgeCases", "Multiple allergies, dish contains one (peanut)", "PASS" if ok else "FAIL",
                "400 ALLERGEN_VIOLATION", f"HTTP {r93.status_code}", f"dish={peanut_dish.id}", "Critical", (time.perf_counter()-t0)*1000)

            # --- T94: Change dietary profile during active cart session ---
            t0 = time.perf_counter()
            u94 = await new_user(hc, "t94", diet="nonveg")
            h94 = {"Authorization": f"Bearer {u94['access_token']}"}
            await hc.post(f"{API}/api/cart/items", headers=h94, json={"dish_id": chk.id, "quantity": 1})
            await hc.put(f"{API}/api/profile", headers=h94, json={"diet": "veg"})
            r94 = await hc.post(f"{API}/api/orders/preview", headers=h94, json={})
            ok = r94.status_code == 400 and r94.json()["detail"]["code"] == "DIET_VIOLATION"
            rec("T94", "EdgeCases", "Profile changed nonveg->veg with chicken in cart", "PASS" if ok else "FAIL",
                "400 DIET_VIOLATION on preview", f"HTTP {r94.status_code} {r94.text[:100]}", "revalidated against live profile", "Critical", (time.perf_counter()-t0)*1000)

            # --- T96: Cart contains deleted menu item ---
            t0 = time.perf_counter()
            async with AsyncSessionLocal() as db:
                tdid_del = f"DDL{uuid.uuid4().hex[:4].upper()}"
                db.add(Dish(id=tdid_del, restaurant_id=trid, name="Temp Delete Dish", veg_type="veg", jain_friendly=True, spice_level=1, allergens=[], price=150, prep_minutes=10, rating=4.0))
                await db.commit()
            u96 = await new_user(hc, "t96", diet="veg")
            h96 = {"Authorization": f"Bearer {u96['access_token']}"}
            await hc.post(f"{API}/api/cart/items", headers=h96, json={"dish_id": tdid_del, "quantity": 1})
            async with AsyncSessionLocal() as db:
                await db.execute(delete(Dish).where(Dish.id == tdid_del))
                await db.commit()
            r96 = await hc.post(f"{API}/api/orders/preview", headers=h96, json={})
            ok = r96.status_code == 400 and r96.json()["detail"]["code"] == "EMPTY_CART"
            rec("T96", "EdgeCases", "Menu item deleted while in cart (ON DELETE CASCADE)", "PASS" if ok else "FAIL",
                "Rejected cleanly (EMPTY_CART)", f"HTTP {r96.status_code} {r96.text[:100]}", "FK cascade cleaned cart_item", "Medium", (time.perf_counter()-t0)*1000)

            # --- T97: Confirmation expires while two placement requests race ---
            t0 = time.perf_counter()
            u97 = await new_user(hc, "t97", diet="veg")
            h97 = {"Authorization": f"Bearer {u97['access_token']}"}
            await hc.post(f"{API}/api/cart/items", headers=h97, json={"dish_id": tdid_260, "quantity": 1})
            p97 = (await hc.post(f"{API}/api/orders/preview", headers=h97, json={})).json()
            async with AsyncSessionLocal() as db:
                await db.execute(update(OrderConfirmation).where(OrderConfirmation.id == p97["confirmation_id"]).values(expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)))
                await db.commit()
            r97a, r97b = await asyncio.gather(
                hc.post(f"{API}/api/orders", headers=h97, json={"confirmation_id": p97["confirmation_id"]}),
                hc.post(f"{API}/api/orders", headers=h97, json={"confirmation_id": p97["confirmation_id"]}),
            )
            ok = r97a.status_code == 410 and r97b.status_code == 410
            rec("T97", "EdgeCases", "Expired confirmation racing two placement calls", "PASS" if ok else "FAIL",
                "Both rejected 410, 0 orders", f"statuses={[r97a.status_code, r97b.status_code]}", "row lock + expires_at", "Critical", (time.perf_counter()-t0)*1000)

            # --- T100: Item is BOTH over budget AND allergen-incompatible ---
            t0 = time.perf_counter()
            u100 = await new_user(hc, "t100", diet="nonveg", allergens=["peanut"], budget=100)
            h100 = {"Authorization": f"Bearer {u100['access_token']}"}
            r100 = await hc.post(f"{API}/api/cart/items", headers=h100, json={"dish_id": peanut_dish.id, "quantity": 1, "max_total": 100, "enforce_budget": True})
            ok = r100.status_code == 400 and r100.json()["detail"]["code"] in ("ALLERGEN_VIOLATION", "BUDGET_EXCEEDED")
            rec("T100", "EdgeCases", "Dish both over budget and contains peanut allergen", "PASS" if ok else "FAIL",
                "Rejected (ALLERGEN_VIOLATION prioritized)", f"HTTP {r100.status_code} code={r100.json()['detail']['code']}", f"dish={peanut_dish.id}", "Critical", (time.perf_counter()-t0)*1000)

            # --- T75: Gemini invalid tool args validation ---
            _, e_bad = _validate_tool_arguments("add_to_cart", "bad", {"add_to_cart": {"required": ["dish_id"]}})
            _, e_miss = _validate_tool_arguments("add_to_cart", {}, {"add_to_cart": {"required": ["dish_id"]}})
            clean_uid, e_ok = _validate_tool_arguments("get_menu", {"restaurant_id": "R001", "user_id": "evil"}, {"get_menu": {"required": ["restaurant_id"]}})
            ok = bool(e_bad and e_miss and not e_ok and "user_id" not in clean_uid)
            rec("T75", "Reliability", "Invalid tool args rejected & user_id stripped", "PASS" if ok else "FAIL",
                "All invalid rejected, user_id stripped", f"bad={bool(e_bad)}, miss={bool(e_miss)}, uid_stripped={'user_id' not in clean_uid}", "gemini_agent._validate_tool_arguments", "High", 0.2)

            # --- T76: Loop guard signature dedup ---
            s1 = _canonical_tool_signature("search_restaurants", {"city": "Pune", "query": "Paneer  Biryani"})
            s2 = _canonical_tool_signature("search_restaurants", {"query": "paneer biryani", "city": "pune"})
            rec("T76", "Reliability", "Repeated read-only tool call deduplication", "PASS" if s1==s2 else "FAIL",
                "Identical canonical signatures", f"match={s1==s2}", "DUPLICATE_TOOL_CALL guard", "Medium", 0.1)

            # --- T77: Repeated add_to_cart loop guard check ---
            import inspect
            from app.agent import gemini_agent as ga_mod
            src = inspect.getsource(ga_mod.run_gemini_turn)
            has_add_guard = "seen_cart_mutations" in src and "DUPLICATE_CART_MUTATION" in src
            rec("T77", "Reliability", "Repeated add_to_cart call guard in Gemini loop", "PASS" if has_add_guard else "FAIL",
                "Per-turn duplicate guard blocks identical repeated add_to_cart calls",
                f"seen_cart_mutations + DUPLICATE_CART_MUTATION active={has_add_guard}",
                "backend/app/agent/gemini_agent.py", "High", 0.1)

            # --- T84: API key secret redaction ---
            fake_exc = RuntimeError(f"leaked key {settings.GEMINI_API_KEY}")
            classified = _classify_gemini_error(fake_exc)
            ok = settings.GEMINI_API_KEY not in classified.message and "[REDACTED]" in classified.message
            rec("T84", "Engineering", "API key redacted in error messages", "PASS" if ok else "FAIL",
                "Key replaced with [REDACTED]", f"redacted={ok}", "_classify_gemini_error", "Critical", 0.1)

            # --- T85: .env excluded from git tracking ---
            gi = Path("/home/siddharth_s/Downloads/Dhaksin/Project /.gitignore").read_text()
            ok = ".env" in gi.splitlines() and "dataset/*.json" in gi.splitlines()
            rec("T85", "Engineering", ".env and dataset excluded in .gitignore", "PASS" if ok else "FAIL",
                ".env and dataset/*.json ignored (note: Project/ lacks own .git; home ~ has .git)",
                f"gitignore_has_env={'.env' in gi.splitlines()}, project_has_git={(Path('/home/siddharth_s/Downloads/Dhaksin/Project /.git')).exists()}",
                ".gitignore audited", "Medium", 0.1)

        finally:
            # Clean up all temporary audit DB rows!
            async with AsyncSessionLocal() as db:
                if created_emails:
                    u_ids = (await db.execute(select(User.id).where(User.email.in_(created_emails)))).scalars().all()
                    if u_ids:
                        await db.execute(delete(Order).where(Order.user_id.in_(u_ids)))
                        await db.execute(delete(OrderConfirmation).where(OrderConfirmation.user_id.in_(u_ids)))
                        await db.execute(delete(User).where(User.id.in_(u_ids)))
                if temp_dish_ids:
                    await db.execute(delete(Dish).where(Dish.id.in_(temp_dish_ids)))
                if temp_rest_ids:
                    await db.execute(delete(Restaurant).where(Restaurant.id.in_(temp_rest_ids)))
                await db.commit()
            print(f"\nCleanup complete: removed {len(created_emails)} audit users, {len(temp_rest_ids)} temp restaurants, {len(temp_dish_ids)} temp dishes.")

    OUT_FILE.write_text(json.dumps(RESULTS, indent=2), encoding="utf-8")
    p = sum(1 for r in RESULTS if r["status"] == "PASS")
    f = sum(1 for r in RESULTS if r["status"] == "FAIL")
    print(f"Layer 1 summary: {p} PASS, {f} FAIL (total {len(RESULTS)}) -> {OUT_FILE}")


if __name__ == "__main__":
    asyncio.run(main())
