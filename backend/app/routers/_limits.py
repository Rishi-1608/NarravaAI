"""Turn a rate-limit hit into a friendly 429."""
import math

from fastapi import HTTPException

from app.services import limits


def enforce(key: str, limit: int, window_s: float, what: str) -> None:
    wait = limits.hit(key, limit, window_s)
    if wait is not None:
        secs = max(1, math.ceil(wait))
        raise HTTPException(
            status_code=429,
            detail=f"You're sending {what} faster than the free AI service allows. Try again in {secs} seconds.",
            headers={"Retry-After": str(secs)},
        )
