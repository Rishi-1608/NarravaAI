"""
Small in-process rate limits (one process, like the app on Render).

The free LLM tiers are shared by every user: Groq's chat model allows about
1,000 output tokens a minute in total. Without a per-user limit one person
sending messages quickly uses it all and everyone else gets "the AI service
didn't answer". Login attempts are limited too, against password guessing.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def hit(key: str, limit: int, window_s: float) -> float | None:
    """Record one event for key. Returns None if it's allowed, else the number
    of seconds until the next one would be."""
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] >= window_s:
            q.popleft()
        if len(q) >= limit:
            return max(0.0, window_s - (now - q[0]))
        q.append(now)
        return None


def peek(key: str, limit: int, window_s: float) -> float | None:
    """Like hit() without recording: is key blocked right now?"""
    now = time.monotonic()
    with _lock:
        q = _hits.get(key)
        if not q:
            return None
        while q and now - q[0] >= window_s:
            q.popleft()
        return max(0.0, window_s - (now - q[0])) if len(q) >= limit else None


def clear(key: str) -> None:
    with _lock:
        _hits.pop(key, None)


def reset_all() -> None:  # tests
    with _lock:
        _hits.clear()
