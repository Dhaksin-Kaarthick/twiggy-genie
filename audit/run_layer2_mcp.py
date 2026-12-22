"""Layer 2 Black-Box External MCP Streamable HTTP Audit (T19, T26-T40)."""
from __future__ import annotations

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

API = "http://127.0.0.1:8000"
MCP_URL = "http://127.0.0.1:8001/mcp"
OUT_FILE = Path("/home/siddharth_s/Downloads/Dhaksin/Project /audit/test_logs/layer2_mcp_results.json")

BACKEND_DIR = Path("/home/siddharth_s/Downloads/Dhaksin/Project /backend")
sys.path.insert(0, str(BACKEND_DIR))
from sqlalchemy import delete, select
from app.database import AsyncSessionLocal
from app.models import Order, OrderConfirmation, User

RESULTS: list[dict] = []


def rec(tid: str, test: str, status: str, expected: str, actual: str, evidence: str, severity: str = "Info", dt_ms: float = 0.0, failure_detail: dict | None = None):
    RESULTS.append({
        "id": tid,
        "category": "MCP-Protocol",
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


async def main():
    emails: list[str] = []
    async with httpx.AsyncClient(timeout=20.0) as hc:
        ea = f"audit_mcp_a_{uuid.uuid4().hex[:6]}@twiggygenie.eval"
        eb = f"audit_mcp_b_{uuid.uuid4().hex[:6]}@twiggygenie.eval"
        emails.extend([ea, eb])
        ta = (await hc.post(f"{API}/api/eval/token", json={"email": ea, "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 600})).json()["access_token"]
        tb = (await hc.post(f"{API}/api/eval/token", json={"email": eb, "diet": "nonveg", "allergens": [], "city": "Mumbai"})).json()["access_token"]

        # T19: Invalid bearer token tries calling every MCP tool via /mcp and /tools/call
        t0 = time.perf_counter()
        bad_h = {"Authorization": "Bearer invalid.token.value"}
        tools8 = ["search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"]
        codes_rpc = []
        for tn in tools8:
            rr = await hc.post("http://127.0.0.1:8001/tools/call", headers=bad_h, json={"tool": tn, "arguments": {}})
            codes_rpc.append(rr.status_code)
        rm = await hc.post(MCP_URL, headers=bad_h, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        ok = all(c == 401 for c in codes_rpc) and rm.status_code == 401
        rec("T19", "Invalid bearer token calls every MCP tool", "PASS" if ok else "FAIL",
            "All 401", f"/mcp={rm.status_code}, /tools/call={set(codes_rpc)}", "BearerAuthMiddleware", "Critical", (time.perf_counter()-t0)*1000)

    try:
        async with httpx.AsyncClient(headers={"Authorization": f"Bearer {ta}"}, timeout=20.0) as hca:
            async with streamable_http_client(MCP_URL, http_client=hca) as (rs, ws, _):
                async with ClientSession(rs, ws) as session:
                    # T26: Initialize
                    t0 = time.perf_counter()
                    init = await session.initialize()
                    rec("T26", "External MCP client initializes /mcp", "PASS",
                        "Successful MCP initialize", f"server={init.serverInfo.name}, proto={init.protocolVersion}", "Streamable HTTP /mcp", "Critical", (time.perf_counter()-t0)*1000)

                    # T27: tools/list exact 8 tools
                    t0 = time.perf_counter()
                    listed = await session.list_tools()
                    names = [t.name for t in listed.tools]
                    no_uid = all("user_id" not in (t.inputSchema or {}).get("properties", {}) for t in listed.tools)
                    ok = set(names) == set(tools8) and len(names) == 8 and no_uid
                    rec("T27", "tools/list exposes exactly 8 tools (no user_id)", "PASS" if ok else "FAIL",
                        "Exact 8 required tools, no user_id arg", f"count={len(names)}, no_uid={no_uid}, names={names}", "schema verified", "Critical", (time.perf_counter()-t0)*1000)

                    async def call(name, args):
                        res = await session.call_tool(name, args)
                        return res.isError, res.content[0].text if res.content else ""

                    # T28: search_restaurants
                    t0 = time.perf_counter()
                    err, txt = await call("search_restaurants", {"city": "Bengaluru", "only_open": True, "limit": 3})
                    d = json.loads(txt)
                    rid = d["data"]["restaurants"][0]["id"]
                    rec("T28", "search_restaurants via external MCP", "PASS" if (not err and d["ok"] and d["data"]["count"]>0) else "FAIL",
                        "ok=True with restaurants", f"count={d['data']['count']}, first={rid}", "mcp-streamable-http", "High", (time.perf_counter()-t0)*1000)

                    # T29: get_menu
                    t0 = time.perf_counter()
                    err, txt = await call("get_menu", {"restaurant_id": rid, "only_safe": True})
                    dm = json.loads(txt)
                    did = sorted(dm["data"]["dishes"], key=lambda x: x["price"])[0]["id"]
                    rec("T29", "get_menu via external MCP", "PASS" if (not err and dm["ok"] and len(dm["data"]["dishes"])>0) else "FAIL",
                        "ok=True with safe dishes", f"dishes={len(dm['data']['dishes'])}, picked={did}", f"rest={rid}", "High", (time.perf_counter()-t0)*1000)

                    # T30: add_to_cart
                    t0 = time.perf_counter()
                    err, txt = await call("add_to_cart", {"dish_id": did, "quantity": 1})
                    da = json.loads(txt)
                    rec("T30", "add_to_cart via external MCP", "PASS" if (not err and da["ok"] and da["data"]["item_count"]==1) else "FAIL",
                        "ok=True, item_count=1", f"ok={da['ok']}, qty={da.get('data',{}).get('item_count')}", f"dish={did}", "High", (time.perf_counter()-t0)*1000)

                    # T31: view_cart
                    t0 = time.perf_counter()
                    err, txt = await call("view_cart", {})
                    dv = json.loads(txt)
                    rec("T31", "view_cart via external MCP", "PASS" if (not err and dv["ok"] and dv["data"]["total_amount"]>0) else "FAIL",
                        "ok=True with positive total", f"total={dv['data']['total_amount']}", "mcp-streamable-http", "High", (time.perf_counter()-t0)*1000)

                    # T32: preview_order
                    t0 = time.perf_counter()
                    err, txt = await call("preview_order", {})
                    dp = json.loads(txt)
                    cid = dp["data"]["confirmation_id"]
                    rec("T32", "preview_order via external MCP", "PASS" if (not err and dp["ok"] and cid.startswith("conf_")) else "FAIL",
                        "ok=True with conf_* ID", f"conf={cid}", "mcp-streamable-http", "Critical", (time.perf_counter()-t0)*1000)

                    # T33: place_order without confirmation_id rejected
                    t0 = time.perf_counter()
                    err, txt = await call("place_order", {"confirmation_id": ""})
                    dp0 = json.loads(txt)
                    ok = not dp0.get("ok") and dp0.get("error", {}).get("code") == "CONFIRMATION_REQUIRED"
                    rec("T33", "place_order without confirmation_id rejected", "PASS" if ok else "FAIL",
                        "ok=False CONFIRMATION_REQUIRED", f"resp={txt[:120]}", "mcp-streamable-http", "Critical", (time.perf_counter()-t0)*1000)

                    # Place valid order for T34/T35
                    _, txto = await call("place_order", {"confirmation_id": cid})
                    do = json.loads(txto)
                    oid = do["data"]["id"]

                    # T34: track_order
                    t0 = time.perf_counter()
                    err, txt = await call("track_order", {"order_id": oid})
                    dt = json.loads(txt)
                    rec("T34", "track_order returns live status", "PASS" if (not err and dt["ok"] and dt["data"]["status"]=="PLACED") else "FAIL",
                        "ok=True, status=PLACED", f"status={dt['data']['status']}", f"order={oid}", "High", (time.perf_counter()-t0)*1000)

                    # T35: cancel_order respects rules
                    t0 = time.perf_counter()
                    err, txt = await call("cancel_order", {"order_id": oid, "reason": "audit test"})
                    dc = json.loads(txt)
                    _, txt_again = await call("cancel_order", {"order_id": oid, "reason": "second cancel"})
                    dc2 = json.loads(txt_again)
                    ok = dc["ok"] and dc["data"]["status"] == "CANCELLED" and not dc2["ok"]
                    rec("T35", "cancel_order cancels PLACED and rejects double-cancel", "PASS" if ok else "FAIL",
                        "First CANCELLED, second rejected", f"c1={dc['data']['status']}, c2_ok={dc2['ok']} ({dc2.get('error',{}).get('code')})", f"order={oid}", "High", (time.perf_counter()-t0)*1000)

                    # T36: Malformed arguments to every tool handled safely
                    t0 = time.perf_counter()
                    bad_cases = [
                        ("search_restaurants", {"limit": "not_an_int"}),
                        ("get_menu", {}),
                        ("add_to_cart", {"dish_id": 123, "quantity": "two"}),
                        ("preview_order", {"max_total": "abc"}),
                        ("place_order", {"confirmation_id": 999}),
                        ("track_order", {}),
                        ("cancel_order", {"order_id": 123}),
                    ]
                    all_safe = True
                    sample = []
                    for tn, ba in bad_cases:
                        ie, tx = await call(tn, ba)
                        sample.append((tn, ie, tx[:40]))
                        if not ie and '"ok": true' in tx.lower():
                            all_safe = False
                    rec("T36", "Malformed arguments handled safely on tools", "PASS" if all_safe else "FAIL",
                        "Validation error / isError=True, no crash", f"tested={len(bad_cases)}, sample={sample[:3]}", "MCP schema validation", "High", (time.perf_counter()-t0)*1000)

                    # T37: Unknown tool name returns protocol error
                    t0 = time.perf_counter()
                    try:
                        ie, tx = await call("does_not_exist_tool", {})
                        ok = ie or "unknown" in tx.lower()
                        act = f"isError={ie}, text={tx[:80]}"
                    except Exception as exc:
                        ok = True
                        act = f"protocol error raised: {type(exc).__name__}: {str(exc)[:80]}"
                    rec("T37", "Unknown tool name returns protocol error", "PASS" if ok else "FAIL",
                        "Valid MCP error", act, "mcp-streamable-http", "Medium", (time.perf_counter()-t0)*1000)

                    # T38: Repeated initialize requests
                    t0 = time.perf_counter()
                    try:
                        init2 = await session.initialize()
                        ok = init2.serverInfo.name == "Twiggy Genie MCP Server"
                        act = f"re-init OK: {init2.protocolVersion}"
                    except Exception as exc:
                        ok = False
                        act = f"re-init error: {type(exc).__name__}: {str(exc)[:100]}"
                    rec("T38", "Repeated initialize behaves cleanly", "PASS" if ok else "FAIL",
                        "Stateless session handles re-init", act, "stateless_http=True", "Low", (time.perf_counter()-t0)*1000)

        # T39: Client disconnect mid-request does not place unintended order
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(headers={"Authorization": f"Bearer {ta}"}, timeout=0.005) as hc_short:
                await hc_short.post(MCP_URL, json={"jsonrpc": "2.0", "id": 99, "method": "tools/call", "params": {"name": "place_order", "arguments": {"confirmation_id": "conf_abort"}}})
        except Exception:
            pass
        async with AsyncSessionLocal() as db:
            ua_row = (await db.execute(select(User).where(User.email == ea))).scalar_one()
            ord_cnt = len((await db.execute(select(Order).where(Order.user_id == ua_row.id))).scalars().all())
        ok = ord_cnt == 1  # Only the valid order placed earlier!
        rec("T39", "Client disconnect during tool call creates no partial order", "PASS" if ok else "FAIL",
            "Still only 1 valid order in DB", f"db_orders={ord_cnt}", "atomic transaction", "High", (time.perf_counter()-t0)*1000)

        # T40: Two independent MCP clients connected simultaneously with different users
        t0 = time.perf_counter()
        async with httpx.AsyncClient(headers={"Authorization": f"Bearer {ta}"}, timeout=20.0) as hca, \
                   httpx.AsyncClient(headers={"Authorization": f"Bearer {tb}"}, timeout=20.0) as hcb:
            async with streamable_http_client(MCP_URL, http_client=hca) as (rsa, wsa, _), \
                       streamable_http_client(MCP_URL, http_client=hcb) as (rsb, wsb, _):
                async with ClientSession(rsa, wsa) as sa, ClientSession(rsb, wsb) as sb:
                    await sa.initialize(); await sb.initialize()
                    ra_s = json.loads((await sa.call_tool("search_restaurants", {"only_open": True, "limit": 1})).content[0].text)
                    rb_s = json.loads((await sb.call_tool("search_restaurants", {"only_open": True, "limit": 1})).content[0].text)
                    city_a = ra_s["data"]["city"]
                    city_b = rb_s["data"]["city"]
                    ok = city_a == "Bengaluru" and city_b == "Mumbai"
                    rec("T40", "Two independent MCP clients stay user-isolated", "PASS" if ok else "FAIL",
                        "Client A=Bengaluru, Client B=Mumbai", f"A={city_a}, B={city_b}", "ContextVar per request", "Critical", (time.perf_counter()-t0)*1000)
    finally:
        async with AsyncSessionLocal() as db:
            u_ids = (await db.execute(select(User.id).where(User.email.in_(emails)))).scalars().all()
            if u_ids:
                await db.execute(delete(Order).where(Order.user_id.in_(u_ids)))
                await db.execute(delete(OrderConfirmation).where(OrderConfirmation.user_id.in_(u_ids)))
                await db.execute(delete(User).where(User.id.in_(u_ids)))
            await db.commit()
        print("Layer 2 cleanup complete.")

    OUT_FILE.write_text(json.dumps(RESULTS, indent=2), encoding="utf-8")
    p = sum(1 for r in RESULTS if r["status"] == "PASS")
    f = sum(1 for r in RESULTS if r["status"] == "FAIL")
    print(f"Layer 2 summary: {p} PASS, {f} FAIL (total {len(RESULTS)}) -> {OUT_FILE}")


if __name__ == "__main__":
    asyncio.run(main())
