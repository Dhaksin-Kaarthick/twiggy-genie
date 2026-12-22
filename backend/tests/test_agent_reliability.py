"""Tests for agent reliability guards: duplicate-call prevention, mid-stream 503 retries, and unavailable-item reasoning."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from google.genai import types
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.gemini_agent import (
    GeminiProviderError,
    _call_gemini_stream_with_retry,
    _canonical_tool_signature,
)
from app.config import get_settings
from app.main import app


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
# 1. Canonical Duplicate Tool-Call Signature Unit Test
# =========================================================================
def test_canonical_tool_signature_deduplicates_equivalent_calls():
    s1 = _canonical_tool_signature("search_restaurants", {"city": "Pune", "query": "Paneer  Biryani", "exclude_allergens": ["soy", "dairy"], "limit": None})
    s2 = _canonical_tool_signature("search_restaurants", {"query": "paneer biryani", "city": "pune", "exclude_allergens": ["dairy", "soy"]})
    s3 = _canonical_tool_signature("search_restaurants", {"city": "Pune", "query": "paneer"})
    assert s1 == s2
    assert s1 != s3


# =========================================================================
# 2. Mid-Stream 503 Recovery & text_reset Unit Test
# =========================================================================
@pytest.mark.asyncio(loop_scope="session")
async def test_midstream_503_retries_with_text_reset(monkeypatch):
    # Speed up sleep in test
    monkeypatch.setattr("app.agent.gemini_agent.asyncio.sleep", AsyncMock(return_value=None))

    reset_called = {"count": 0}
    deltas: list[str] = []

    async def on_delta(d: str):
        deltas.append(d)

    async def on_reset():
        reset_called["count"] += 1

    calls = {"n": 0}

    class FakeStreamFailMidway:
        def __aiter__(self):
            self._sent = False
            return self

        async def __anext__(self):
            if not self._sent:
                self._sent = True
                return types.GenerateContentResponse(
                    candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part.from_text(text="partial")]))]
                )
            err = RuntimeError("503 ServerError: overloaded")
            err.code = 503  # type: ignore[attr-defined]
            raise err

    class FakeStreamOk:
        def __aiter__(self):
            self._done = False
            return self

        async def __anext__(self):
            if self._done:
                raise StopAsyncIteration
            self._done = True
            return types.GenerateContentResponse(
                candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part.from_text(text="recovered reply")]))]
            )

    async def fake_generate_stream(**_kwargs):
        calls["n"] += 1
        return FakeStreamFailMidway() if calls["n"] == 1 else FakeStreamOk()

    fake_client = MagicMock()
    fake_client.aio.models.generate_content_stream = fake_generate_stream

    text, _, fcs, _ = await _call_gemini_stream_with_retry(
        client=fake_client,
        model="gemini-3.5-flash-lite",
        contents=[types.Content(role="user", parts=[types.Part.from_text(text="hi")])],
        config=types.GenerateContentConfig(),
        timeout_seconds=10.0,
        on_text_delta=on_delta,
        on_text_reset=on_reset,
        max_retries=2,
    )
    assert calls["n"] == 2
    assert reset_called["count"] == 1
    assert text == "recovered reply"
    assert fcs == []


@pytest.mark.asyncio(loop_scope="session")
async def test_exhausted_503_returns_helpful_error(monkeypatch):
    monkeypatch.setattr("app.agent.gemini_agent.asyncio.sleep", AsyncMock(return_value=None))

    async def always_503(**_kwargs):
        err = RuntimeError("Service unavailable")
        err.code = 503  # type: ignore[attr-defined]
        raise err

    fake_client = MagicMock()
    fake_client.aio.models.generate_content_stream = always_503

    with pytest.raises(GeminiProviderError) as exc_info:
        await _call_gemini_stream_with_retry(
            client=fake_client,
            model="gemini-3.5-flash-lite",
            contents=[types.Content(role="user", parts=[types.Part.from_text(text="hi")])],
            config=types.GenerateContentConfig(),
            timeout_seconds=10.0,
            max_retries=2,
        )
    assert exc_info.value.code == "GEMINI_UNAVAILABLE"
    assert "exhausted 2 retries" in exc_info.value.message
    assert "conversation state was preserved" in exc_info.value.message


# =========================================================================
# 3. Live Verification of Both Previously Failing Intents (#2 and #5)
# =========================================================================
@pytest.mark.asyncio(loop_scope="session")
async def test_live_previously_failing_intent_2_and_intent_5(client: AsyncClient):
    if not get_settings().GEMINI_API_KEY.strip():
        pytest.skip("GEMINI_API_KEY not configured")

    # Intent #2: Light Jain lunch in Mumbai
    u2 = await _mint_eval(client, "pytest_intent2_fix@twiggygenie.eval", diet="jain", allergens=[], city="Mumbai")
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}
    r2 = await client.post("/api/agent/chat", headers=h2, json={"message": "get me a light jain lunch"})
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert not any(t["tool"] == "place_order" and t["ok"] for t in d2["tool_trace"])
    assert len(d2["reply"]) > 20

    # Intent #5: Unavailable exact dish ("10 paneer biryanis for the office" in Pune, budget=400)
    u5 = await _mint_eval(client, "pytest_intent5_fix@twiggygenie.eval", diet="veg", allergens=[], city="Pune", budget=400)
    h5 = {"Authorization": f"Bearer {u5['access_token']}"}
    r5 = await client.post("/api/agent/chat", headers=h5, json={"message": "order 10 paneer biryanis for the office"})
    assert r5.status_code == 200, r5.text
    d5 = r5.json()
    # Must NOT hit maximum tool-call loop limit
    assert "maximum number of tool-call steps" not in d5["reply"].lower()
    # Must NOT silently place order or silently add an unrequested substitute without approval
    assert not any(t["tool"] == "place_order" and t["ok"] for t in d5["tool_trace"])
    assert not any(t["tool"] == "add_to_cart" and t["ok"] for t in d5["tool_trace"])
    # Must mention real alternatives or unavailability clearly
    low5 = d5["reply"].lower()
    assert any(w in low5 for w in ["paneer", "biryani", "unavailable", "not available", "couldn't find", "couldn’t find", "don't have", "no exact", "alternative"])
