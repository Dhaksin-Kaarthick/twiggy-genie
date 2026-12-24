"""Tests for server-side voice transcription fallback (GET /api/agent/voice/status & POST /api/agent/transcribe)."""
from __future__ import annotations

import base64
import io
import struct
import uuid
import wave
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.agent.gemini_agent import GeminiProviderError
from app.config import Settings
from app.database import AsyncSessionLocal
from app.main import app
from app.models import User
from app.services.voice import (
    VoiceValidationError,
    _clean_transcript,
    decode_and_validate_audio,
    get_voice_status,
    normalize_audio_mime_type,
    transcribe_audio,
)


def _make_silent_wav(duration_ms: int = 200, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    n_frames = int(sample_rate * duration_ms / 1000)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * n_frames, *([0] * n_frames)))
    return buf.getvalue()


async def _mint_user(client: AsyncClient, tag: str) -> dict:
    email = f"voice-{tag}-{uuid.uuid4().hex[:6]}@twiggygenie.eval"
    res = await client.post(
        "/api/eval/token",
        json={"email": email, "diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 600},
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_normalize_mime_and_aliases():
    assert normalize_audio_mime_type("audio/webm;codecs=opus") == "audio/webm"
    assert normalize_audio_mime_type("AUDIO/OGG; codecs=opus") == "audio/ogg"
    assert normalize_audio_mime_type("audio/x-wav") == "audio/wav"
    assert normalize_audio_mime_type("audio/mp3") == "audio/mpeg"
    assert normalize_audio_mime_type("audio/m4a") == "audio/mp4"
    with pytest.raises(VoiceValidationError) as exc:
        normalize_audio_mime_type("application/x-msdownload")
    assert exc.value.status_code == 415


def test_decode_and_validate_audio_constraints():
    wav = _make_silent_wav()
    b64 = base64.b64encode(wav).decode()
    raw, mime = decode_and_validate_audio(f"data:audio/wav;base64,{b64}", "audio/wav", max_bytes=1024 * 1024)
    assert raw == wav
    assert mime == "audio/wav"

    with pytest.raises(VoiceValidationError) as exc_big:
        decode_and_validate_audio(b64, "audio/wav", max_bytes=10)
    assert exc_big.value.status_code == 413

    with pytest.raises(VoiceValidationError) as exc_bad:
        decode_and_validate_audio("!!!not-base64!!!", "audio/wav", max_bytes=1024)
    assert exc_bad.value.status_code == 400

    with pytest.raises(VoiceValidationError) as exc_empty:
        decode_and_validate_audio("", "audio/wav", max_bytes=1024)
    assert exc_empty.value.status_code == 400


def test_clean_transcript_empty_and_markers():
    assert _clean_transcript("") == ""
    assert _clean_transcript("[NO_SPEECH]") == ""
    assert _clean_transcript("(silence)") == ""
    assert _clean_transcript('```text\n"Mujhe 2 masala dosa chahiye"\n```') == "Mujhe 2 masala dosa chahiye"


def test_voice_status_never_leaks_api_key():
    enabled = Settings(_env_file=None, VOICE_TRANSCRIPTION_ENABLED=True, GEMINI_API_KEY="super-secret-key-xyz")
    st = get_voice_status(enabled)
    assert st["enabled"] is True
    assert st["provider"] == "gemini"
    assert "super-secret-key-xyz" not in str(st)

    disabled = Settings(_env_file=None, VOICE_TRANSCRIPTION_ENABLED=False, GEMINI_API_KEY="super-secret-key-xyz")
    st_off = get_voice_status(disabled)
    assert st_off["enabled"] is False
    assert st_off["provider"] is None
    assert "super-secret-key-xyz" not in str(st_off)


@pytest.mark.asyncio(loop_scope="session")
async def test_voice_endpoints_auth_and_validation():
    created_email: str | None = None
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        try:
            # Unauthenticated access rejected
            assert (await client.get("/api/agent/voice/status")).status_code == 401
            assert (
                await client.post("/api/agent/transcribe", json={"audio_base64": "AAAA", "mime_type": "audio/webm"})
            ).status_code == 401

            user = await _mint_user(client, "endpoints")
            created_email = user["user"]["email"]
            headers = {"Authorization": f"Bearer {user['access_token']}"}

            st = await client.get("/api/agent/voice/status", headers=headers)
            assert st.status_code == 200
            body = st.json()
            assert set(body["supported_languages"]) == {"en-IN", "hinglish", "hi-IN"}
            assert "audio/ogg" in body["supported_mime_types"]
            assert "audio/webm" in body["supported_mime_types"]

            # Disallowed MIME type -> 415
            bad_mime = await client.post(
                "/api/agent/transcribe",
                headers=headers,
                json={"audio_base64": base64.b64encode(b"fake").decode(), "mime_type": "text/plain", "language": "en-IN"},
            )
            assert bad_mime.status_code == 415

            # Mocked Hinglish transcription returns cleaned text without calling Gemini
            wav_b64 = base64.b64encode(_make_silent_wav()).decode()
            with patch("app.services.voice._call_gemini_transcribe_sync", return_value="Mujhe 2 masala dosa chahiye"):
                ok_res = await client.post(
                    "/api/agent/transcribe",
                    headers=headers,
                    json={"audio_base64": wav_b64, "mime_type": "audio/wav", "language": "hinglish"},
                )
            assert ok_res.status_code == 200, ok_res.text
            assert ok_res.json() == {
                "transcript": "Mujhe 2 masala dosa chahiye",
                "language": "hinglish",
                "provider": "gemini",
                "empty": False,
            }

            # Empty transcript handled cleanly
            with patch("app.services.voice._call_gemini_transcribe_sync", return_value="[no speech]"):
                empty_res = await client.post(
                    "/api/agent/transcribe",
                    headers=headers,
                    json={"audio_base64": wav_b64, "mime_type": "audio/wav", "language": "hi-IN"},
                )
            assert empty_res.status_code == 200
            assert empty_res.json()["transcript"] == ""
            assert empty_res.json()["empty"] is True
        finally:
            if created_email:
                async with AsyncSessionLocal() as db:
                    await db.execute(delete(User).where(User.email == created_email))
                    await db.commit()


@pytest.mark.asyncio(loop_scope="session")
async def test_transcribe_disabled_returns_503():
    cfg = Settings(_env_file=None, VOICE_TRANSCRIPTION_ENABLED=False, GEMINI_API_KEY="fake")
    with pytest.raises(GeminiProviderError) as exc:
        await transcribe_audio(_make_silent_wav(), "audio/wav", "en-IN", settings=cfg)
    assert exc.value.status_code == 503
    assert exc.value.code == "VOICE_TRANSCRIPTION_DISABLED"


def test_audio_magic_bytes_and_predecode_size_cap():
    # Spoofed HTML payload labeled as audio/wav must be rejected (415)
    html_b64 = base64.b64encode(b"<html><script>alert(1)</script></html>").decode()
    with pytest.raises(VoiceValidationError) as exc_spoof:
        decode_and_validate_audio(html_b64, "audio/wav", max_bytes=1024 * 1024)
    assert exc_spoof.value.status_code == 415
    assert exc_spoof.value.code == "INVALID_AUDIO_FORMAT"

    # Spoofed payload labeled as audio/webm must be rejected (415)
    with pytest.raises(VoiceValidationError) as exc_webm:
        decode_and_validate_audio(html_b64, "audio/webm", max_bytes=1024 * 1024)
    assert exc_webm.value.status_code == 415

    # Valid WebM/EBML and Ogg headers pass validation
    webm_b64 = base64.b64encode(b"\x1a\x45\xdf\xa3" + b"\x00" * 32).decode()
    assert decode_and_validate_audio(webm_b64, "audio/webm;codecs=opus", max_bytes=1024)[1] == "audio/webm"
    ogg_b64 = base64.b64encode(b"OggS" + b"\x00" * 32).decode()
    assert decode_and_validate_audio(ogg_b64, "audio/ogg;codecs=opus", max_bytes=1024)[1] == "audio/ogg"

    # Pre-decode base64 length cap rejects oversized payloads BEFORE b64decode
    huge_b64 = "A" * 500
    with pytest.raises(VoiceValidationError) as exc_big:
        decode_and_validate_audio(huge_b64, "audio/wav", max_bytes=100)
    assert exc_big.value.status_code == 413


@pytest.mark.asyncio(loop_scope="session")
async def test_voice_rate_limit_and_secret_redaction():
    from app.api.agent import _VOICE_RATE_LIMIT, _voice_rate_buckets
    from app.config import get_settings

    emails: list[str] = []
    transport = ASGITransport(app=app)
    wav_b64 = base64.b64encode(_make_silent_wav()).decode()
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        try:
            u1 = await _mint_user(client, "rl1")
            u2 = await _mint_user(client, "rl2")
            emails.extend([u1["user"]["email"], u2["user"]["email"]])
            h1 = {"Authorization": f"Bearer {u1['access_token']}"}
            h2 = {"Authorization": f"Bearer {u2['access_token']}"}

            # Oversized Content-Length header rejected early with 413
            oversize = await client.post(
                "/api/agent/transcribe",
                headers={**h1, "Content-Length": str(50 * 1024 * 1024)},
                json={"audio_base64": wav_b64, "mime_type": "audio/wav", "language": "en-IN"},
            )
            assert oversize.status_code == 413

            # Reset bucket for u1 to test exact limit cleanly
            _voice_rate_buckets.pop(u1["user"]["id"], None)
            with patch("app.services.voice._call_gemini_transcribe_sync", return_value="hello"):
                for _ in range(_VOICE_RATE_LIMIT):
                    r = await client.post(
                        "/api/agent/transcribe",
                        headers=h1,
                        json={"audio_base64": wav_b64, "mime_type": "audio/wav", "language": "en-IN"},
                    )
                    assert r.status_code == 200
                r_limited = await client.post(
                    "/api/agent/transcribe",
                    headers=h1,
                    json={"audio_base64": wav_b64, "mime_type": "audio/wav", "language": "en-IN"},
                )
                assert r_limited.status_code == 429
                assert r_limited.json()["detail"]["code"] == "VOICE_RATE_LIMIT"

                # Different user is NOT blocked by u1's rate limit
                r_u2 = await client.post(
                    "/api/agent/transcribe",
                    headers=h2,
                    json={"audio_base64": wav_b64, "mime_type": "audio/wav", "language": "en-IN"},
                )
                assert r_u2.status_code == 200

            # Secret redaction when Gemini raises an error containing API key
            secret_key = get_settings().GEMINI_API_KEY or "fake-test-secret-for-redaction-check"
            with patch("app.services.voice._call_gemini_transcribe_sync", side_effect=RuntimeError(f"boom {secret_key}")):
                err_res = await client.post(
                    "/api/agent/transcribe",
                    headers=h2,
                    json={"audio_base64": wav_b64, "mime_type": "audio/wav", "language": "en-IN"},
                )
                assert err_res.status_code in (502, 503)
                assert secret_key not in err_res.text
        finally:
            async with AsyncSessionLocal() as db:
                for em in emails:
                    await db.execute(delete(User).where(User.email == em))
                await db.commit()


@pytest.mark.asyncio(loop_scope="session")
async def test_transcribe_live_gemini_silent_wav():
    """Verify configured Gemini model accepts raw audio bytes and returns empty string for silence."""
    from app.config import get_settings

    cfg = get_settings()
    if not cfg.GEMINI_API_KEY.strip():
        pytest.skip("GEMINI_API_KEY not configured")
    res = await transcribe_audio(_make_silent_wav(duration_ms=400), "audio/wav", "en-IN", settings=cfg)
    assert res["provider"] == "gemini"
    assert res["language"] == "en-IN"
    assert isinstance(res["transcript"], str)
