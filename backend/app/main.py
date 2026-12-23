"""Twiggy Genie Commerce API (FastAPI, port 8000)."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api import agent, auth, cart, catalog, eval as eval_api, groups, orders, profile
from app.config import get_settings
from app.database import DB_UNAVAILABLE_CODE, DB_UNAVAILABLE_MESSAGE, is_db_unavailable_error
from app.services.simulator import simulator_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    issues = settings.validate_llm_config()
    for issue in issues:
        logging.getLogger("twiggy.startup").warning("LLM config issue: %s", issue)
    logging.getLogger("twiggy.startup").info(
        "Active LLM provider: %s (model=%s, allow_fallback=%s)",
        settings.active_llm_provider,
        settings.GEMINI_MODEL if settings.active_llm_provider == "gemini" else "deterministic-local-v1",
        settings.GEMINI_ALLOW_FALLBACK_ON_ERROR,
    )
    stop_event = asyncio.Event()
    sim_task = None
    if settings.ENABLE_EMBEDDED_SIMULATOR:
        sim_task = asyncio.create_task(simulator_loop(stop_event))
    try:
        yield
    finally:
        if sim_task is not None:
            stop_event.set()
            try:
                await asyncio.wait_for(sim_task, timeout=5.0)
            except Exception:
                sim_task.cancel()


app = FastAPI(
    title="Twiggy Genie Commerce API",
    version="1.0.0",
    description="Authenticated food-ordering commerce backend powering Twiggy Genie and its remote MCP server.",
    lifespan=lifespan,
)


def _db_unavailable_response() -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": DB_UNAVAILABLE_CODE,
                "message": DB_UNAVAILABLE_MESSAGE,
            }
        },
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(_request: Request, exc: SQLAlchemyError):
    if is_db_unavailable_error(exc):
        logging.getLogger("twiggy.db").error("Database unavailable (%s)", type(exc).__name__)
        return _db_unavailable_response()
    raise exc


@app.exception_handler(OSError)
async def os_exception_handler(_request: Request, exc: OSError):
    if is_db_unavailable_error(exc):
        logging.getLogger("twiggy.db").error("Database connectivity error (%s)", type(exc).__name__)
        return _db_unavailable_response()
    raise exc


@app.exception_handler(Exception)
async def fallback_db_exception_handler(_request: Request, exc: Exception):
    # Catches asyncpg connection errors raised outside SQLAlchemy wrappers without
    # masking unrelated programming errors.
    if is_db_unavailable_error(exc):
        logging.getLogger("twiggy.db").error("Database outage (%s)", type(exc).__name__)
        return _db_unavailable_response()
    raise exc

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
async def health() -> dict[str, Any]:
    issues = settings.validate_llm_config()
    return {
        "status": "ok",
        "service": "twiggy-commerce-api",
        "llm_provider": settings.active_llm_provider,
        "llm_model": settings.GEMINI_MODEL if settings.active_llm_provider == "gemini" else "deterministic-local-v1",
        "llm_config_valid": len(issues) == 0,
        "llm_config_issues": issues,
        "mcp_server_url": settings.MCP_SERVER_URL,
        "embedded_simulator": settings.ENABLE_EMBEDDED_SIMULATOR,
    }


app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(catalog.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(groups.router)
app.include_router(agent.router)
app.include_router(eval_api.router)
