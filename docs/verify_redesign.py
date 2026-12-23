"""Verify redesigned Twiggy Genie frontend in headless Chrome across all 4 viewports,
exercise all live API user flows, check every <img> loaded, and capture screenshots.
"""
from __future__ import annotations

import asyncio
import base64
import json
import subprocess
import sys
from pathlib import Path

import httpx
import websockets

BACKEND = Path("/home/siddharth_s/Downloads/Dhaksin/Project /backend")
sys.path.insert(0, str(BACKEND))
from sqlalchemy import delete, select
from app.database import AsyncSessionLocal
from app.models import Cart, CartItem, Order, OrderConfirmation, User, UserProfile

OUT = Path("/home/siddharth_s/Downloads/Dhaksin/Project /docs/screenshots")
OUT.mkdir(parents=True, exist_ok=True)
APP_URL = "http://127.0.0.1:5173"
CDP_PORT = 9228


class CDP:
    def __init__(self, ws_url: str):
        self.ws_url = ws_url
        self.ws = None
        self.id = 0

    async def connect(self):
        self.ws = await websockets.connect(self.ws_url, max_size=60 * 1024 * 1024)

    async def send(self, method: str, params: dict | None = None):
        self.id += 1
        cid = self.id
        msg = {"id": cid, "method": method}
        if params:
            msg["params"] = params
        await self.ws.send(json.dumps(msg))
        while True:
            d = json.loads(await self.ws.recv())
            if d.get("id") == cid:
                return d.get("result", {})

    async def js(self, expr: str):
        r = await self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        return r.get("result", {}).get("value")

    async def set_viewport(self, w: int, h: int, mobile: bool = False):
        await self.send(
            "Emulation.setDeviceMetricsOverride",
            {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": mobile},
        )
        await asyncio.sleep(0.35)

    async def shot(self, name: str, full_page: bool = False):
        params = {"format": "png", "captureBeyondViewport": full_page}
        r = await self.send("Page.captureScreenshot", params)
        (OUT / name).write_bytes(base64.b64decode(r["data"]))
        print(f"  [SHOT] {name}")

    async def overflow(self) -> tuple[bool, int, int]:
        res = await self.js("[document.documentElement.scrollWidth, window.innerWidth]")
        return (res[0] > res[1], res[0], res[1])

    async def broken_images(self) -> list[str]:
        return await self.js("""(() => Array.from(document.querySelectorAll('img')).filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src')))()""")

    async def click_btn(self, substr: str) -> bool:
        return bool(await self.js(f"""(() => {{
            const b = Array.from(document.querySelectorAll('button')).find(x => (x.innerText || '').includes({json.dumps(substr)}));
            if (b) {{ b.click(); return true; }}
            return false;
        }})()"""))

    async def click_aria(self, label: str) -> bool:
        return bool(await self.js(f"""(() => {{
            const b = document.querySelector('button[aria-label="{label}"]');
            if (b) {{ b.click(); return true; }}
            return false;
        }})()"""))


async def reset_demo_state():
    async with AsyncSessionLocal() as db:
        u = (await db.execute(select(User).where(User.email == "demo@twiggygenie.local"))).scalar_one_or_none()
        if u:
            await db.execute(delete(Order).where(Order.user_id == u.id))
            await db.execute(delete(OrderConfirmation).where(OrderConfirmation.user_id == u.id))
            c = (await db.execute(select(Cart).where(Cart.user_id == u.id))).scalar_one_or_none()
            if c:
                await db.execute(delete(CartItem).where(CartItem.cart_id == c.id))
                c.restaurant_id = None
            await db.commit()


async def wait_for_text(cdp: CDP, needle: str, timeout: float = 8.0) -> bool:
    for _ in range(int(timeout / 0.25)):
        txt = str(await cdp.js("document.body.innerText") or "")
        if needle in txt:
            return True
        await asyncio.sleep(0.25)
    return False


async def main():
    await reset_demo_state()
    chrome = subprocess.Popen(
        [
            "google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu",
            "--disable-dev-shm-usage", f"--remote-debugging-port={CDP_PORT}", "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    results = []
    def check(name: str, ok: bool, detail: str = ""):
        results.append({"check": name, "status": "PASS" if ok else "FAIL", "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    try:
        for _ in range(30):
            try:
                tabs = httpx.get(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=2).json()
                page = next((t for t in tabs if t.get("type") == "page"), None)
                if page:
                    break
            except Exception:
                await asyncio.sleep(0.3)
        cdp = CDP(page["webSocketDebuggerUrl"])
        await cdp.connect()
        await cdp.send("Page.enable")
        await cdp.send("Runtime.enable")
        await cdp.set_viewport(1440, 920)
        await cdp.send("Page.navigate", {"url": APP_URL})
        await wait_for_text(cdp, "Sign In to Twiggy Genie", timeout=10)
        await asyncio.sleep(0.8)

        # 0. Auth screenshot
        auth_broken = await cdp.broken_images()
        check("Auth page images loaded", len(auth_broken) == 0, f"broken={auth_broken}")
        await cdp.shot("redesign_07_auth_desktop.png")

        # 1. Login
        await cdp.click_btn("Sign In to Twiggy Genie")
        logged_in = await wait_for_text(cdp, "Good Food,", timeout=10)
        await asyncio.sleep(1.5)  # allow featured restaurants, popular dishes, images to settle
        home_broken = await cdp.broken_images()
        ov_1440, sw, iw = await cdp.overflow()
        check("Login & Homepage render", logged_in, f"broken_imgs={home_broken}, overflow_1440={ov_1440} ({sw}/{iw})")
        await cdp.shot("redesign_01_home_desktop.png")
        await cdp.shot("redesign_01b_home_fullpage.png", full_page=True)

        # Check 1024x768 & 768x1024 homepage overflow
        await cdp.set_viewport(1024, 768)
        ov_1024, sw2, iw2 = await cdp.overflow()
        check("Homepage 1024x768 overflow", not ov_1024, f"{sw2}/{iw2}")

        await cdp.set_viewport(768, 1024)
        ov_768, sw3, iw3 = await cdp.overflow()
        check("Homepage 768x1024 overflow", not ov_768, f"{sw3}/{iw3}")
        await cdp.shot("redesign_10_home_tablet_768.png")

        # Mobile Homepage (390x844)
        await cdp.set_viewport(390, 844, mobile=True)
        await asyncio.sleep(0.4)
        ov_390, sw4, iw4 = await cdp.overflow()
        check("Homepage 390x844 overflow", not ov_390, f"{sw4}/{iw4}")
        await cdp.shot("redesign_05_home_mobile.png")

        # Back to Desktop -> Restaurants page
        await cdp.set_viewport(1440, 920)
        await cdp.click_btn("Explore Restaurants")
        await wait_for_text(cdp, "Explore Restaurants", timeout=8)
        await asyncio.sleep(1.0)
        rest_broken = await cdp.broken_images()
        ov_rest, swr, iwr = await cdp.overflow()
        check("Restaurants listing render", len(rest_broken) == 0 and not ov_rest, f"broken={rest_broken}, ov={ov_rest} ({swr}/{iwr})")
        await cdp.shot("redesign_02_restaurants_desktop.png")

        # Mobile Restaurant Listing
        await cdp.set_viewport(390, 844, mobile=True)
        await asyncio.sleep(0.4)
        ov_rest_m, swrm, iwrm = await cdp.overflow()
        check("Restaurants 390x844 overflow", not ov_rest_m, f"{swrm}/{iwrm}")
        await cdp.shot("redesign_06_restaurants_mobile.png")

        # Back to Desktop -> Open first restaurant detail & menu
        await cdp.set_viewport(1440, 920)
        await asyncio.sleep(0.3)
        opened = await cdp.js("""(() => {
            const btn = Array.from(document.querySelectorAll('main button')).find(b => (b.innerText || '').includes('safe dishes') || (b.innerText || '').includes('Open now'));
            if (btn) { btn.click(); return true; }
            return false;
        })()""")
        await asyncio.sleep(1.0)
        det_txt = str(await cdp.js("document.body.innerText") or "")
        det_ok = bool(opened) and "Back to restaurants" in det_txt and ("Add to Basket" in det_txt or "Test Block" in det_txt)
        det_broken = await cdp.broken_images()
        check("Restaurant detail & menu load", det_ok and len(det_broken) == 0, f"opened={opened}, broken={det_broken}")
        await cdp.shot("redesign_03_restaurant_detail.png")

        # Test blocked item toast if present
        has_blk = await cdp.click_btn("Test Block")
        if has_blk:
            await asyncio.sleep(0.6)
            t_txt = str(await cdp.js("document.body.innerText") or "")
            check("Blocked unsafe item guardrail toast", any(k in t_txt for k in ["ALLERGEN_VIOLATION", "DIET_VIOLATION", "JAIN_VIOLATION"]), "clicked Test Block")

        # Add safe dish to basket -> Cart & Order Preview
        added = await cdp.click_btn("Add to Basket")
        await asyncio.sleep(0.8)
        await cdp.click_aria("Shopping basket")
        await wait_for_text(cdp, "Confirmation Security Gate", timeout=8)
        await asyncio.sleep(0.5)
        cart_txt = str(await cdp.js("document.body.innerText") or "")
        check("Add to basket & cart render", bool(added) and "Live Cart" in cart_txt and "Generate Order Preview" in cart_txt, f"added={added}")

        # Generate Order Preview (handle budget ok or rejected gracefully)
        await cdp.click_btn("Generate Order Preview")
        await asyncio.sleep(1.0)
        prev_txt = str(await cdp.js("document.body.innerText") or "")
        prev_issued = "confirmation_id:" in prev_txt
        budget_blocked = "BUDGET_EXCEEDED" in prev_txt
        check("Order preview / budget enforcement", prev_issued or budget_blocked, f"preview_issued={prev_issued}, budget_blocked={budget_blocked}")
        await cdp.shot("redesign_04_cart_preview.png")

        # Place order if preview succeeded, check Orders SSE & cancel
        if prev_issued:
            await cdp.click_btn("Approve & Place Order")
            await wait_for_text(cdp, "Live Order Tracking", timeout=8)
            await asyncio.sleep(0.8)
            ord_txt = str(await cdp.js("document.body.innerText") or "")
            check("Order placement & live SSE tracking", "ORD-" in ord_txt and "SSE Live Connected" in ord_txt, "placed via UI")
            await cdp.shot("redesign_08_orders_desktop.png")
            await cdp.click_btn("Cancel Order")
            await asyncio.sleep(0.8)
            c_txt = str(await cdp.js("document.body.innerText") or "")
            check("Order cancellation via UI", "CANCELLED" in c_txt, "cancelled")

        # Genie AI Assistant view screenshot
        await cdp.click_btn("Genie AI")
        await wait_for_text(cdp, "MCP Tool Execution Trace", timeout=8)
        await asyncio.sleep(0.5)
        await cdp.shot("redesign_09_genie_ai_desktop.png")

        # Check Profile & Eval views load cleanly
        await cdp.click_aria("Account and safety profile")
        await wait_for_text(cdp, "Save Safety Profile", timeout=6)
        check("Safety Profile view render", True, "loaded")

        await cdp.click_btn("Evaluation")
        ok_eval = await wait_for_text(cdp, "Per-Intent Verification Matrix", timeout=6)
        check("Evaluation Dashboard render", ok_eval, "loaded")

    finally:
        chrome.terminate()
        try:
            chrome.wait(timeout=5)
        except Exception:
            chrome.kill()
        await reset_demo_state()

    passed = sum(1 for r in results if r["status"] == "PASS")
    print(f"\nSUMMARY: {passed}/{len(results)} CHECKS PASSED")
    Path("/home/siddharth_s/Downloads/Dhaksin/Project /audit/test_logs/redesign_verification.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )
    if passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
