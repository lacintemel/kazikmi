"""
Health check endpoints.

Provides /health for liveness and readiness probes.
Checks database connectivity, Redis availability, and ML model status.
"""

import redis
import structlog
from fastapi import APIRouter

from kazikmi import __version__
from kazikmi.api.schemas import HealthResponse
from kazikmi.config import get_settings

logger = structlog.get_logger()
router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """
    System health check.

    Verifies:
    - Database connectivity
    - Redis connectivity
    - ML model availability
    """
    settings = get_settings()
    db_status = "unknown"
    redis_status = "unknown"
    model_version = None

    # Check database
    try:
        from sqlalchemy import text

        from kazikmi.db import get_engine

        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {e}"
        logger.error("health.db_error", error=str(e))

    # Check Redis
    try:
        r = redis.from_url(settings.redis.url, socket_timeout=5)
        r.ping()
        redis_status = "connected"
    except Exception as e:
        redis_status = f"error: {e}"
        logger.error("health.redis_error", error=str(e))

    # Check ML model
    try:
        model_dir = settings.ml.artifacts_dir / settings.ml.current_model_version
        if model_dir.exists():
            model_version = settings.ml.current_model_version
    except Exception:
        pass

    overall = "healthy" if db_status == "connected" and redis_status == "connected" else "degraded"

    return HealthResponse(
        status=overall,
        version=__version__,
        database=db_status,
        redis=redis_status,
        model_version=model_version,
    )
