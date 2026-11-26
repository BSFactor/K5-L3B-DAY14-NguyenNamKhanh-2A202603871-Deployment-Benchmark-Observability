"""
Production AI Agent — Part 6 Final Project
"""
import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.auth import verify_api_key
from app.config import settings
from app.cost_guard import check_budget, record_cost
from app.rate_limiter import check_rate_limit
from app.redis_client import redis_healthy
from utils.mock_llm import ask as llm_ask


class JsonFormatter(logging.Formatter):
    """Format mọi dòng log của app thành 1 JSON object hợp lệ."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "lvl": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            payload.update(record.extra_data)
        return json.dumps(payload, ensure_ascii=False)


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger = logging.getLogger("agent")
logger.setLevel(logging.INFO)
logger.handlers = [handler]
logger.propagate = False

_is_shutting_down = False
_in_flight = 0


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _is_shutting_down
    logger.info(
        "agent_startup",
        extra={"extra_data": {"event": "startup", "environment": settings.environment}},
    )
    yield
    _is_shutting_down = True
    logger.info(
        "agent_shutdown_start",
        extra={"extra_data": {"event": "shutdown_start", "in_flight": _in_flight}},
    )
    waited = 0.0
    while _in_flight > 0 and waited < 8.0:
        await asyncio.sleep(0.1)
        waited += 0.1
    logger.info(
        "agent_shutdown_complete",
        extra={"extra_data": {"event": "shutdown_complete"}},
    )


app = FastAPI(title="Production AI Agent", lifespan=lifespan)


@app.middleware("http")
async def request_middleware(request: Request, call_next):
    global _in_flight
    start = time.perf_counter()
    _in_flight += 1
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    except Exception:
        logger.error(
            "unhandled_exception",
            extra={"extra_data": {"event": "error", "path": request.url.path}},
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )
    finally:
        _in_flight -= 1
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "http_request",
            extra={
                "extra_data": {
                    "event": "request",
                    "method": request.method,
                    "path": request.url.path,
                    "status": status_code,
                    "ms": elapsed_ms,
                }
            },
        )


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    user_id: str | None = None


@app.get("/health")
def health():
    """Liveness probe: luôn trả 200 khi process còn chạy, kể cả khi mất Redis."""
    return {"status": "ok", "environment": settings.environment}


@app.get("/ready")
def ready():
    """Readiness probe: 200 khi sẵn sàng, 503 khi shutdown hoặc mất Redis."""
    if _is_shutting_down or not redis_healthy():
        raise HTTPException(status_code=503, detail="Service not ready")
    return {"status": "ready"}


@app.post("/ask")
def ask(body: AskRequest, api_key: str = Depends(verify_api_key)):
    if _is_shutting_down:
        raise HTTPException(status_code=503, detail="Service shutting down")

    check_rate_limit(api_key)
    check_budget()

    answer = llm_ask(body.question)
    input_tokens = max(1, len(body.question.split()) * 2)
    output_tokens = max(1, len(answer.split()) * 2)
    record_cost(input_tokens, output_tokens)

    return {"question": body.question, "answer": answer}
