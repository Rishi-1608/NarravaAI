"""
Lightweight memory-usage guard for memory-constrained hosts (Render 512 MB).

Provides helpers to:
- query current RSS,
- decide whether an expensive operation (PDF upload) should be refused,
- log memory at key checkpoints.
"""
import logging
import os

from app.core.config import settings

logger = logging.getLogger(__name__)


def get_rss_mb() -> float:
    """Return current process RSS in megabytes.

    Uses psutil when available (most accurate), falls back to reading
    /proc/self/status on Linux (Render runs Linux containers) so we don't
    hard-depend on psutil in production.
    """
    try:
        import psutil
        return psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    except ImportError:
        pass

    # Fallback: /proc/self/status (Linux only, which covers Render)
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024  # kB -> MB
    except (FileNotFoundError, OSError):
        pass

    return 0.0  # unknown — don't block


def check_memory_budget() -> tuple[bool, float]:
    """Return (is_ok, current_rss_mb).

    ``is_ok`` is False when RSS exceeds the configured refuse threshold,
    meaning the caller should reject the incoming request to avoid OOM.
    """
    if not settings.ENABLE_MEMORY_GUARD:
        return True, get_rss_mb()

    # Force garbage collection to reclaim unused memory before checking RSS
    import gc
    gc.collect()

    rss = get_rss_mb()
    threshold = settings.MEMORY_LIMIT_MB * settings.MEMORY_REFUSE_THRESHOLD_PCT
    ok = rss < threshold
    if not ok:
        logger.warning(
            "Memory guard REFUSING work: RSS=%.1f MB, threshold=%.1f MB (%.0f%% of %d MB limit)",
            rss, threshold, settings.MEMORY_REFUSE_THRESHOLD_PCT * 100, settings.MEMORY_LIMIT_MB,
        )
    return ok, rss


def log_memory(label: str = "") -> float:
    """Log current RSS and return the value (MB)."""
    rss = get_rss_mb()
    logger.info("Memory [%s]: RSS = %.1f MB", label or "checkpoint", rss)
    return rss
