from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Message, ProviderRun, Thread


async def get_user_total_cost(session: AsyncSession, user_id: str) -> dict:
    """Aggregate total cost across all projects for a user."""
    result = await session.execute(
        select(
            func.coalesce(func.sum(ProviderRun.estimated_cost_usd), 0.0).label("total_cost"),
            func.coalesce(func.sum(ProviderRun.input_tokens), 0).label("total_input"),
            func.coalesce(func.sum(ProviderRun.output_tokens), 0).label("total_output"),
            func.coalesce(func.sum(ProviderRun.total_tokens), 0).label("total_tokens"),
        )
        .join(Message, ProviderRun.message_id == Message.id)
        .join(Thread, Message.thread_id == Thread.id)
        .where(Thread.project_id.in_(
            select(Thread.project_id).join(Message).join(ProviderRun).distinct()
        ))
    )
    row = result.one()
    return {
        "total_cost_usd": round(float(row.total_cost), 6),
        "total_input_tokens": int(row.total_input),
        "total_output_tokens": int(row.total_output),
        "total_tokens": int(row.total_tokens),
    }


async def get_project_total_cost(session: AsyncSession, project_id: str) -> dict:
    """Aggregate cost for a specific project."""
    result = await session.execute(
        select(
            func.coalesce(func.sum(ProviderRun.estimated_cost_usd), 0.0).label("total_cost"),
            func.coalesce(func.sum(ProviderRun.input_tokens), 0).label("total_input"),
            func.coalesce(func.sum(ProviderRun.output_tokens), 0).label("total_output"),
            func.coalesce(func.sum(ProviderRun.total_tokens), 0).label("total_tokens"),
            func.count(ProviderRun.id).label("total_calls"),
        )
        .join(Message, ProviderRun.message_id == Message.id)
        .join(Thread, Message.thread_id == Thread.id)
        .where(Thread.project_id == project_id)
    )
    row = result.one()
    return {
        "project_id": project_id,
        "total_cost_usd": round(float(row.total_cost), 6),
        "total_input_tokens": int(row.total_input),
        "total_output_tokens": int(row.total_output),
        "total_tokens": int(row.total_tokens),
        "total_calls": int(row.total_calls),
    }


async def get_thread_total_cost(session: AsyncSession, thread_id: str) -> dict:
    """Aggregate cost for a specific thread."""
    result = await session.execute(
        select(
            func.coalesce(func.sum(ProviderRun.estimated_cost_usd), 0.0).label("total_cost"),
            func.coalesce(func.sum(ProviderRun.input_tokens), 0).label("total_input"),
            func.coalesce(func.sum(ProviderRun.output_tokens), 0).label("total_output"),
            func.coalesce(func.sum(ProviderRun.total_tokens), 0).label("total_tokens"),
            func.count(ProviderRun.id).label("total_calls"),
        )
        .join(Message, ProviderRun.message_id == Message.id)
        .where(Message.thread_id == thread_id)
    )
    row = result.one()
    return {
        "thread_id": thread_id,
        "total_cost_usd": round(float(row.total_cost), 6),
        "total_input_tokens": int(row.total_input),
        "total_output_tokens": int(row.total_output),
        "total_tokens": int(row.total_tokens),
        "total_calls": int(row.total_calls),
    }


async def get_provider_breakdown(session: AsyncSession) -> dict:
    """Cost breakdown per provider."""
    result = await session.execute(
        select(
            ProviderRun.provider_name,
            func.coalesce(func.sum(ProviderRun.estimated_cost_usd), 0.0).label("total_cost"),
            func.coalesce(func.sum(ProviderRun.input_tokens), 0).label("total_input"),
            func.coalesce(func.sum(ProviderRun.output_tokens), 0).label("total_output"),
            func.coalesce(func.sum(ProviderRun.total_tokens), 0).label("total_tokens"),
            func.count(ProviderRun.id).label("total_calls"),
        )
        .group_by(ProviderRun.provider_name)
    )
    breakdown = {}
    for row in result.all():
        breakdown[row.provider_name] = {
            "total_cost_usd": round(float(row.total_cost), 6),
            "total_input_tokens": int(row.total_input),
            "total_output_tokens": int(row.total_output),
            "total_tokens": int(row.total_tokens),
            "total_calls": int(row.total_calls),
        }
    return breakdown


async def get_daily_usage(
    session: AsyncSession,
    start_date: date,
    end_date: date,
) -> list[dict]:
    """Daily usage aggregation between start and end dates."""
    result = await session.execute(
        select(
            func.date(ProviderRun.created_at).label("day"),
            func.coalesce(func.sum(ProviderRun.estimated_cost_usd), 0.0).label("total_cost"),
            func.coalesce(func.sum(ProviderRun.total_tokens), 0).label("total_tokens"),
            func.count(ProviderRun.id).label("total_calls"),
        )
        .where(func.date(ProviderRun.created_at) >= start_date)
        .where(func.date(ProviderRun.created_at) <= end_date)
        .group_by(func.date(ProviderRun.created_at))
        .order_by(func.date(ProviderRun.created_at))
    )
    return [
        {
            "date": str(row.day),
            "total_cost_usd": round(float(row.total_cost), 6),
            "total_tokens": int(row.total_tokens),
            "total_calls": int(row.total_calls),
        }
        for row in result.all()
    ]
