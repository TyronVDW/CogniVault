from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.services.billing_service import (
    get_daily_usage,
    get_project_total_cost,
    get_provider_breakdown,
    get_thread_total_cost,
    get_user_total_cost,
)

router = APIRouter(prefix="/api/billing", tags=["billing"])


@router.get("/summary")
async def billing_summary(session: AsyncSession = Depends(get_session)):
    """Overall billing summary with per-provider breakdown."""
    totals = await get_user_total_cost(session, user_id="default-user")
    per_provider = await get_provider_breakdown(session)
    return {
        **totals,
        "per_provider": per_provider,
    }


@router.get("/project/{project_id}")
async def project_billing(
    project_id: str,
    session: AsyncSession = Depends(get_session),
):
    return await get_project_total_cost(session, project_id)


@router.get("/thread/{thread_id}")
async def thread_billing(
    thread_id: str,
    session: AsyncSession = Depends(get_session),
):
    return await get_thread_total_cost(session, thread_id)


@router.get("/daily")
async def daily_billing(
    start: date = Query(default=None),
    end: date = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    if not end:
        end = date.today()
    if not start:
        start = end - timedelta(days=30)
    days = await get_daily_usage(session, start, end)
    return {"start": str(start), "end": str(end), "days": days}
