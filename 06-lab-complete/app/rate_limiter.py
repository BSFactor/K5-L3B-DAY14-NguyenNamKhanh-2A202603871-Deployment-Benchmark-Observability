"""
Rate limiting (tiêu chí 7).

Yêu cầu:
  • Mỗi API key tối đa RATE_LIMIT_PER_MINUTE request trong 60 giây (sliding window)
  • Vượt giới hạn → HTTP 429, nên kèm header Retry-After
  • State lưu trong Redis để mọi worker / instance dùng chung và vẫn còn sau khi
    restart agent (script chấm sẽ restart agent để kiểm tra)
"""
import hashlib
import time
import uuid

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

WINDOW_SECONDS = 60


# Lua giữ thao tác đếm và thêm request nguyên tử giữa các worker/instance.
SLIDING_WINDOW = """
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[3]) then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return math.max(1, math.ceil(tonumber(oldest[2]) + window - now))
end
redis.call('ZADD', KEYS[1], now, ARGV[4])
redis.call('EXPIRE', KEYS[1], window)
return 0
"""


def check_rate_limit(key: str) -> None:
    """Giới hạn dùng chung trong Redis; Redis lỗi thì từ chối request."""
    if r is None:
        raise HTTPException(status_code=503, detail="Rate limiter unavailable")

    # Không lưu API key dạng rõ trong tên Redis key.
    redis_key = "rate_limit:" + hashlib.sha256(key.encode()).hexdigest()
    try:
        retry_after = int(r.eval(
            SLIDING_WINDOW, 1, redis_key, time.time(), WINDOW_SECONDS,
            settings.rate_limit_per_minute, uuid.uuid4().hex,
        ))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Rate limiter unavailable") from exc
    if retry_after:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )
