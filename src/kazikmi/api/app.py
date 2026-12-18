"""
FastAPI application factory and configuration.

Entry point for the API server:
    uvicorn kazikmi.api.app:app --host 0.0.0.0 --port 8000 --reload
"""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from kazikmi import __version__
from kazikmi.api.middleware import AnalysisRateLimitMiddleware
from kazikmi.api.routes import admin, analyze, health, listings, market, product
from kazikmi.config import get_settings
from kazikmi.db import dispose_engine
from kazikmi.models.listing import Listing, ListingFeatures  # noqa: F401
from kazikmi.models.operations import (  # noqa: F401
    AnalysisEvent,
    AnalysisFeedback,
    MarketInteraction,
    ModelRun,
    PipelineRun,
    PriceAlert,
    RawListing,
    RejectedListing,
)
from kazikmi.models.prediction import Prediction, Recommendation  # noqa: F401
from kazikmi.models.price_history import PriceHistory  # noqa: F401
from kazikmi.models.vehicle import Brand, Model, Package  # noqa: F401

logger = structlog.get_logger()

# Frontend directory (relative to this package)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown hooks."""
    logger.info("app.starting", version=__version__)
    settings = get_settings()
    reference = settings.reference_data
    if (reference.enabled and reference.neon_only and settings.pipeline.sync_enabled
            and not reference.path.exists()):
        # The website can start independently of the Expo watcher or Celery.
        from kazikmi.processing.external_pipeline import import_pipeline_database
        try:
            await asyncio.to_thread(
                import_pipeline_database, settings.pipeline.connection_kwargs(), reference.path
            )
        except Exception as exc:
            logger.warning("neon.catalog_unavailable", error_type=type(exc).__name__)
    yield
    await dispose_engine()
    logger.info("app.shutdown")


def create_app(*, coming_soon: bool) -> FastAPI:
    if coming_soon:
        app = FastAPI(openapi_url=None)

        @app.get("/")
        @app.get("/promo")
        @app.get("/piyasa-tanitim")
        @app.get("/piyasa")
        async def serve_coming_soon():
            return FileResponse(FRONTEND_DIR / "coming_soon.html")

        @app.get("/static/coming_soon_hero.jpg")
        async def serve_coming_soon_hero():
            return FileResponse(FRONTEND_DIR / "coming_soon_hero.jpg")

        return app

    app = FastAPI(
        title="KazikMi — Vehicle Price Analysis API",
        description=(
            "AI-powered vehicle price analysis and recommendation system. "
            "Analyzes classified car listings to determine if they are "
            "underpriced, fairly priced, or overpriced, with explainable reasoning."
        ),
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS middleware
    cors_origins = [
        origin.strip()
        for origin in get_settings().api.cors_origins.split(",")
        if origin.strip()
    ]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_middleware(
        AnalysisRateLimitMiddleware,
        requests_per_minute=get_settings().api.analyze_requests_per_minute,
    )

    # Register API routers
    app.include_router(health.router, tags=["Health"])
    app.include_router(analyze.router, prefix="/api/v1", tags=["Analysis"])
    app.include_router(listings.router, prefix="/api/v1", tags=["Listings"])
    app.include_router(market.router, prefix="/api/v1", tags=["Market"])
    app.include_router(product.router, prefix="/api/v1", tags=["Product"])
    app.include_router(admin.router, prefix="/api/v1/admin", tags=["Admin"])

    # Frontend: Serve static files and SPA
    app.mount(
        "/static",
        StaticFiles(directory=str(FRONTEND_DIR)),
        name="static",
    )

    @app.get("/", include_in_schema=False)
    async def serve_frontend():
        """Serve the main frontend page."""
        return FileResponse(str(FRONTEND_DIR / "index.html"))

    @app.get("/promo", include_in_schema=False)
    async def serve_promo():
        """Serve the self-playing MVP product demo preview."""
        return FileResponse(str(FRONTEND_DIR / "promo.html"))

    @app.get("/piyasa-tanitim", include_in_schema=False)
    async def serve_market_promo():
        """Serve the self-playing vehicle-market product demo preview."""
        return FileResponse(str(FRONTEND_DIR / "market_promo.html"))

    @app.get("/piyasa", include_in_schema=False)
    async def serve_market():
        """Serve the vehicle market watch screen."""
        return FileResponse(str(FRONTEND_DIR / "market.html"))

    return app


app = create_app(coming_soon=get_settings().api.coming_soon)
