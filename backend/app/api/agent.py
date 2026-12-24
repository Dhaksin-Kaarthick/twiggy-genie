from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict, deque
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agent.gemini_agent import GeminiProviderError
from app.agent.genie import run_genie_turn
from app.config import get_settings
from app.database import AsyncSessionLocal, DB_UNAVAILABLE_CODE, DB_UNAVAILABLE_MESSAGE, get_db, is_db_unavailable_error
from app.models import Conversation, User
from app.schemas import AgentChatRequest, VoiceTranscribeRequest
from app.security import bearer_scheme, get_current_user
from app.services.voice import (
    VoiceValidationError,
    decode_and_validate_audio,
    get_voice_status,
    max_request_body_bytes,
    transcribe_audio,
)

router = APIRouter(prefix="/api", tags=["agent"])

_VOICE_RATE_LIMIT = 20
_VOICE_RATE_WINDOW_SECONDS = 60.0
_VOICE_MAX_TRACKED_USERS = 2000
_voice_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


def _check_voice_rate_limit(user_id: str) -> None:
    now = time.monotonic()
    cutoff = now - _VOICE_RATE_WINDOW_SECONDS
    if len(_voice_rate_buckets) > _VOICE_MAX_TRACKED_USERS:
        stale = [uid for uid, q in _voice_rate_buckets.items() if not q or q[-1] < cutoff]
        for uid in stale:
            _voice_rate_buckets.pop(uid, None)
    bucket = _voice_rate_buckets[user_id]
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= _VOICE_RATE_LIMIT:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "VOICE_RATE_LIMIT",
                "message": "Too many voice transcription requests. Please wait a moment and try again.",
                "retryable": True,
            },
        )
    bucket.append(now)


@router.get("/agent/voice/status")
async def voice_status(
    _current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Report whether server-side STT fallback is configured (exposes no secrets)."""
    return get_voice_status()


@router.post("/agent/transcribe")
async def agent_transcribe(
    request: Request,
    payload: VoiceTranscribeRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Transcribe recorded audio for browsers without native Web Speech API.

    Strictly returns text only — never executes tools or places orders.
    """
    _check_voice_rate_limit(current_user.id)
    settings = get_settings()
    cl_header = request.headers.get("content-length")
    if cl_header:
        try:
            content_length = int(cl_header)
        except ValueError:
            content_length = 0
        if content_length > max_request_body_bytes(settings.VOICE_MAX_AUDIO_BYTES):
            max_mb = round(settings.VOICE_MAX_AUDIO_BYTES / (1024 * 1024), 1)
            raise HTTPException(
                status_code=413,
                detail={
                    "code": "AUDIO_TOO_LARGE",
                    "message": f"Audio request exceeds maximum allowed size ({max_mb} MB).",
                    "retryable": False,
                },
            )
    try:
        audio_bytes, norm_mime = decode_and_validate_audio(
            payload.audio_base64,
            payload.mime_type,
            settings.VOICE_MAX_AUDIO_BYTES,
        )
        return await transcribe_audio(
            audio_bytes=audio_bytes,
            mime_type=norm_mime,
            language=payload.language,
            settings=settings,
        )
    except VoiceValidationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "retryable": False},
        )
    except GeminiProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "retryable": exc.retryable},
        )


@router.post("/agent/chat")
async def agent_chat(
    payload: AgentChatRequest,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    # Reload user with profile and addresses
    res = await db.execute(
        select(User)
        .options(selectinload(User.profile), selectinload(User.addresses))
        .where(User.id == current_user.id)
    )
    full_user = res.scalar_one()
    raw_token = credentials.credentials if credentials else None

    try:
        return await run_genie_turn(
            db=db,
            user=full_user,
            message=payload.message,
            conversation_id=payload.conversation_id,
            bearer_token=raw_token,
            confirmation_id=payload.confirmation_id,
            high_value_confirmed=payload.high_value_confirmed,
            use_mcp_http=True,
        )
    except GeminiProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "retryable": exc.retryable},
        )


@router.post("/agent/chat/stream")
async def agent_chat_stream(
    payload: AgentChatRequest,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
):
    """Stream real MCP tool execution events and Gemini text deltas over SSE."""
    raw_token = credentials.credentials if credentials else None
    user_id = current_user.id
    queue: asyncio.Queue[Optional[dict[str, Any]]] = asyncio.Queue()

    async def on_event(evt: dict[str, Any]) -> None:
        await queue.put(evt)

    async def worker() -> None:
        try:
            async with AsyncSessionLocal() as db:
                res = await db.execute(
                    select(User)
                    .options(selectinload(User.profile), selectinload(User.addresses))
                    .where(User.id == user_id)
                )
                full_user = res.scalar_one()
                result = await run_genie_turn(
                    db=db,
                    user=full_user,
                    message=payload.message,
                    conversation_id=payload.conversation_id,
                    bearer_token=raw_token,
                    confirmation_id=payload.confirmation_id,
                    high_value_confirmed=payload.high_value_confirmed,
                    use_mcp_http=True,
                    on_event=on_event,
                )
                await queue.put({"type": "done", "payload": result})
        except GeminiProviderError as exc:
            await queue.put({
                "type": "error",
                "code": exc.code,
                "message": exc.message,
                "retryable": exc.retryable,
            })
        except Exception as exc:
            if is_db_unavailable_error(exc):
                await queue.put({
                    "type": "error",
                    "code": DB_UNAVAILABLE_CODE,
                    "message": DB_UNAVAILABLE_MESSAGE,
                    "retryable": True,
                })
            else:
                await queue.put({
                    "type": "error",
                    "code": "AGENT_ERROR",
                    "message": "An unexpected error occurred while processing your request.",
                    "retryable": False,
                })
        finally:
            await queue.put(None)

    async def event_gen():
        task = asyncio.create_task(worker())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations")
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(30)
    )
    return [
        {
            "id": c.id,
            "title": c.title,
            "pending_confirmation_id": c.pending_confirmation_id,
            "awaiting_high_value_confirm": c.awaiting_high_value_confirm,
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        }
        for c in res.scalars().all()
    ]


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
    )
    conv = res.scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {
        "id": conv.id,
        "title": conv.title,
        "pending_confirmation_id": conv.pending_confirmation_id,
        "awaiting_high_value_confirm": conv.awaiting_high_value_confirm,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tool_trace": list(m.tool_trace or []),
                "metadata": dict(m.extra_metadata or {}),
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in conv.messages
        ],
    }


@router.delete("/conversations/{conversation_id}", status_code=204, response_class=Response)
async def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    res = await db.execute(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
    )
    conv = res.scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    await db.delete(conv)
    await db.commit()
    return Response(status_code=204)
