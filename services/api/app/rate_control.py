"""Redis fixed-window quotas for Compose; bounded in-process quotas for local development."""

from functools import lru_cache
import hashlib
import time

from .config import settings
from .security import decode

SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], 60) end
return count
"""


@lru_cache
def redis_client():
    from redis import Redis

    return Redis.from_url(settings().redis_url, socket_timeout=2, socket_connect_timeout=2)


def consume(request, attempts, lock):
    address = request.client.host if request.client else "unknown"
    path = request.url.path
    if path == "/api/v1/auth/login":
        category, limit, principal = "login", 10, address
    elif path == "/api/v1/auth/demo":
        category, limit, principal = "demo", 30, address
    else:
        principal = address
        raw = request.cookies.get("ns_session") or request.headers.get("Authorization", "").removeprefix(
            "Bearer "
        )
        if raw:
            try:
                principal = decode(raw, "session")["sub"]
            except Exception:
                pass  # Authorization is still checked by the endpoint.
        category, limit = ("upload", 30) if path.startswith("/api/v1/uploads") else ("research-write", 120)
    key = hashlib.sha256(f"{category}:{principal}".encode()).hexdigest()
    if settings().job_backend == "celery":
        try:
            count = redis_client().eval(SCRIPT, 1, "neurostroke:quota:" + key)
        except Exception:
            return 503, "Shared request quota service is unavailable; retry later"
        return (429, "Too many requests; retry in a minute") if count > limit else None
    with lock:
        if key not in attempts and len(attempts) >= 4096:
            # Bound local memory without rotating out a busy principal's quota.
            for stale in [
                value
                for value, bucket in attempts.items()
                if not bucket or bucket[-1] < time.monotonic() - 60
            ]:
                attempts.pop(stale, None)
            if len(attempts) >= 4096:
                return 429, "Local request quota capacity reached; retry later"
        bucket = attempts[key]
        while bucket and bucket[0] < time.monotonic() - 60:
            bucket.popleft()
        if len(bucket) >= limit:
            return 429, "Too many requests; retry in a minute"
        bucket.append(time.monotonic())
    return None
