"""
Cost guard (tiêu chí 8).

Yêu cầu:
  • Cộng dồn chi phí LLM (tính theo token) vào Redis
  • Tổng chi phí vượt DAILY_BUDGET_USD (hoặc MONTHLY_BUDGET_USD) → HTTP 402
"""
from datetime import datetime, timezone

from redis.exceptions import RedisError

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

# Giá USD / 1K tokens (tham khảo gpt-4o-mini)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def _budget_key() -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"budget:daily:{today}"


def check_budget() -> None:
    """Gọi TRƯỚC khi gọi LLM. Hết budget → raise HTTPException(status_code=402)."""
    if r is None:
        raise HTTPException(status_code=503, detail="Budget store unavailable")
    try:
        current = float(r.get(_budget_key()) or 0.0)
        if current >= settings.daily_budget_usd:
            raise HTTPException(
                status_code=402,
                detail="Daily budget exceeded",
            )
    except HTTPException:
        raise
    except (RedisError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Budget store unavailable") from exc


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Gọi SAU khi gọi LLM. Cộng chi phí của request vào tổng, trả về chi phí request."""
    cost = (input_tokens / 1000.0) * PRICE_INPUT_PER_1K + (
        output_tokens / 1000.0
    ) * PRICE_OUTPUT_PER_1K

    if r is None:
        raise HTTPException(status_code=503, detail="Budget store unavailable")
    try:
        key = _budget_key()
        with r.pipeline() as pipe:
            pipe.incrbyfloat(key, cost)
            pipe.expire(key, 172800)  # Dọn counter ngày cũ sau 2 ngày.
            pipe.execute()
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Budget store unavailable") from exc
    return cost
