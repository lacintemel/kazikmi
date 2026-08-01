"""Lightweight product feedback and price-alert endpoints."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.api.schemas import FeedbackRequest, PriceAlertRequest, PriceAlertResponse
from kazikmi.config import get_settings
from kazikmi.db import get_session
from kazikmi.models.operations import AnalysisEvent, AnalysisFeedback, PriceAlert
from kazikmi.security import UnsafeUrlError, validate_marketplace_url

router = APIRouter()
VISITOR_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
MANUAL_REFERENCE_PATTERN = re.compile(r"^manual://[A-Za-z0-9_-]{8,80}$")
SessionDep = Annotated[AsyncSession, Depends(get_session)]
VisitorQuery = Annotated[str, Query(min_length=8, max_length=64)]


def _validate_visitor_id(visitor_id: str) -> str:
    if not VISITOR_PATTERN.fullmatch(visitor_id):
        raise HTTPException(status_code=422, detail="Geçersiz ziyaretçi kimliği")
    return visitor_id


@router.get("/capabilities")
async def get_capabilities() -> dict[str, bool]:
    """Expose optional product features that are configured for this instance."""
    reference_settings = get_settings().reference_data
    return {
        "manual_analysis": True,
        "offline_reference_analysis": (
            reference_settings.enabled and reference_settings.path.is_file()
        ),
        "market_watch": reference_settings.enabled and reference_settings.path.is_file(),
        "automated_marketplace_access": False,
        "price_alerts": False,
    }


@router.post("/feedback", status_code=201)
async def create_feedback(
    request: FeedbackRequest,
    session: SessionDep,
) -> dict[str, int | str]:
    visitor_id = _validate_visitor_id(request.visitor_id)
    if MANUAL_REFERENCE_PATTERN.fullmatch(request.listing_url):
        listing_url = request.listing_url
    else:
        try:
            listing_url = validate_marketplace_url(request.listing_url, require_listing=True)
        except UnsafeUrlError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    if request.analysis_id is not None:
        event = await session.get(AnalysisEvent, request.analysis_id)
        if event is None or (event.visitor_id and event.visitor_id != visitor_id):
            raise HTTPException(status_code=404, detail="Analiz kaydı bulunamadı")

    feedback = AnalysisFeedback(
        visitor_id=visitor_id,
        analysis_event_id=request.analysis_id,
        listing_url=listing_url,
        useful=request.useful,
        expected_verdict=request.expected_verdict,
        rating=request.rating,
        comment=request.comment,
    )
    session.add(feedback)
    await session.flush()
    return {"id": feedback.id, "status": "received"}


@router.post("/alerts", response_model=PriceAlertResponse, status_code=201)
async def create_price_alert(
    _request: PriceAlertRequest,
    _session: SessionDep,
) -> PriceAlert:
    raise HTTPException(
        status_code=503,
        detail="Fiyat alarmı manuel MVP sürümünde henüz etkin değil",
    )


@router.get("/alerts", response_model=list[PriceAlertResponse])
async def list_price_alerts(
    visitor_id: VisitorQuery,
    session: SessionDep,
) -> list[PriceAlert]:
    visitor_id = _validate_visitor_id(visitor_id)
    result = await session.execute(
        select(PriceAlert)
        .where(PriceAlert.visitor_id == visitor_id)
        .order_by(PriceAlert.created_at.desc())
        .limit(100)
    )
    return list(result.scalars().all())


@router.delete("/alerts/{alert_id}", status_code=204)
async def cancel_price_alert(
    alert_id: int,
    visitor_id: VisitorQuery,
    session: SessionDep,
) -> None:
    visitor_id = _validate_visitor_id(visitor_id)
    alert = await session.get(PriceAlert, alert_id)
    if alert is None or alert.visitor_id != visitor_id:
        raise HTTPException(status_code=404, detail="Fiyat alarmı bulunamadı")
    alert.is_active = False
