"""
FastAPI application factory and configuration.

Entry point for the API server:
    uvicorn kazikmi.api.app:app --host 0.0.0.0 --port 8000 --reload
"""

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from kazikmi import __version__
from kazikmi.api.routes import analyze, health, listings
from kazikmi.db import dispose_engine

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown hooks."""
    logger.info("app.starting", version=__version__)
    yield
    # Shutdown: close DB pool
    await dispose_engine()
    logger.info("app.shutdown")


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
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(health.router, tags=["Health"])
app.include_router(analyze.router, prefix="/api/v1", tags=["Analysis"])
app.include_router(listings.router, prefix="/api/v1", tags=["Listings"])
