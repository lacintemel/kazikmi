"""API-key protected operational overview."""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.config import get_settings
from kazikmi.db import get_session
from kazikmi.models.operations import AnalysisEvent, ModelRun, PipelineRun, RawListing

router = APIRouter()
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def require_admin_key(x_admin_key: str | None = Header(default=None)) -> None:
    configured = get_settings().api.admin_api_key
    if not configured:
        raise HTTPException(status_code=503, detail="Admin API yapılandırılmamış")
    if not x_admin_key or not secrets.compare_digest(x_admin_key, configured):
        raise HTTPException(status_code=401, detail="Geçersiz admin anahtarı")


@router.get("/overview", dependencies=[Depends(require_admin_key)])
async def operational_overview(
    session: SessionDep,
) -> dict:
    staged = await session.scalar(
        select(func.count(RawListing.id)).where(RawListing.status == "staged")
    )
    rejected = await session.scalar(
        select(func.count(RawListing.id)).where(RawListing.status == "rejected")
    )
    analyses = await session.scalar(select(func.count(AnalysisEvent.id)))
    latest_pipeline = (
        await session.execute(select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(1))
    ).scalar_one_or_none()
    active_model = (
        await session.execute(
            select(ModelRun)
            .where(ModelRun.status == "active")
            .order_by(ModelRun.activated_at.desc())
        )
    ).scalars().first()
    return {
        "staging": {"pending": staged or 0, "rejected": rejected or 0},
        "analyses": analyses or 0,
        "latest_pipeline": {
            "id": latest_pipeline.id,
            "status": latest_pipeline.status,
            "counters": latest_pipeline.counters,
            "started_at": latest_pipeline.started_at,
        }
        if latest_pipeline
        else None,
        "active_model": {
            "version": active_model.version,
            "metrics": active_model.metrics,
            "sample_count": active_model.sample_count,
        }
        if active_model
        else None,
    }
