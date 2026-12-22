"""Capture clean UI screenshots of the running Twiggy Genie app via Chrome CDP."""
import asyncio
import base64
import json
import subprocess
from pathlib import Path

import httpx
import websockets

OUT_DIR = Path("/home/siddharth_s/Downloads/Dhaksin/Project /docs/screenshots")
OUT_DIR.mkdir(parents=True, exist_ok=True)
APP_URL = "http://127.0.0.1:5173"
CDP_PORT = 9222


class CDPClient:
    def __init__(self, ws_url: str):
        self.ws_url = ws_url
        self.ws = None
        self.msg_id = 0

    async def connect(self):
        self.ws = await websockets.connect(self.ws_url, max_size=50 * 1024 * 1024)

    async def close(self):
        if self.ws:
            await self.ws.close()

    async def send(self, method: str, params: dict | None = None):
        self.msg_id += 1
        cid = self.msg_id
        payload = {"id": cid, "method": method}
        if params:
            payload["params"] = params
        await self.ws.send(json.dumps(payload))
        while True:
            raw = await self.ws.recv()
            data = json.loads(raw)
            if data.get("id") == cid:
                if "error" in data:
                    raise RuntimeError(f"CDP error in {method}: {data['error']}")
                return data.get("result", {})

    async def eval_js(self, expr: str):
        res = await self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        return res.get("result", {}).get("value")

    async def screenshot(self, filename: str):
        res = await self.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        img = base64.b64decode(res["data"])
        path = OUT_DIR / filename
        path.write_bytes(img)
        print(f"Saved {filename} ({len(img)} bytes)")


async def click_button_text(cdp: CDPClient, label: str):
    js = f"""
    (() => {{
      const btns = Array.from(document.querySelectorAll('button'));
      const target = btns.find(b => b.innerText && b.innerText.includes({json.dumps(label)}));
      if (target) {{ target.click(); return true; }}
      return false;
    }})()
    """
    ok = await cdp.eval_js(js)
    if not ok:
        print(f"WARNING: button containing {label!r} not found")
    return ok


async def main():
    proc = subprocess.Popen(
        [
            "/usr/bin/google-chrome",
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            f"--remote-debugging-port={CDP_PORT}",
            "--window-size=1440,920",
            APP_URL,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        target_ws = None
        async with httpx.AsyncClient() as client:
            for _ in range(30):
                try:
                    r = await client.get(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=2.0)
                    pages = r.json()
                    page = next((p for p in pages if p.get("type") == "page"), None)
                    if page:
                        target_ws = page["webSocketDebuggerUrl"]
                        break
                except Exception:
                    pass
                await asyncio.sleep(0.5)
        if not target_ws:
            raise RuntimeError("Could not connect to Chrome CDP")

        cdp = CDPClient(target_ws)
        await cdp.connect()
        await cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 920, "deviceScaleFactor": 1, "mobile": False})
        await cdp.send("Page.enable")
        await asyncio.sleep(1.5)

        await click_button_text(cdp, "Sign In to Twiggy Genie")
        await asyncio.sleep(1.8)

        await click_button_text(cdp, "Chaat Hub 1")
        await asyncio.sleep(0.8)
        await cdp.screenshot("01_dashboard.png")

        # Genie AI -> high-value > ₹2,000 flow showcasing MCP trace + double-confirm gate
        await click_button_text(cdp, "Genie AI")
        await asyncio.sleep(0.6)
        await click_button_text(cdp, "order 10 paneer biryanis")
        await asyncio.sleep(2.5)
        await cdp.screenshot("02_genie_chat_and_mcp_trace.png")

        # Cart & Preview with live high-value double-confirmation gate
        await click_button_text(cdp, "Cart & Preview")
        await asyncio.sleep(0.8)
        await cdp.screenshot("03_cart_and_order_preview.png")

        # Place order with double-confirmation -> live Order Tracking (wait for simulator to advance to ACCEPTED!)
        await click_button_text(cdp, "Double-Confirm & Place Order")
        await asyncio.sleep(10.0)
        await cdp.screenshot("04_order_tracking.png")

        # Evaluation dashboard (after toast clears)
        await click_button_text(cdp, "Evaluation")
        await asyncio.sleep(0.8)
        await cdp.screenshot("05_eval_dashboard.png")

        await cdp.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    asyncio.run(main())
