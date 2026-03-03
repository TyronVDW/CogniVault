import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Attachment, Message, Project, ProviderRun, RefinedRun, Thread, User
from app.db.session import get_session
from app.schemas.project import (
    AttachmentRead,
    MessageRead,
    ProjectCreate,
    ProjectRead,
    ProviderRunRead,
    RefinedRunRead,
    ThreadCreate,
    ThreadDetailRead,
    ThreadRead,
    ThreadUpdate,
)

logger = logging.getLogger("app.routes.projects")
router = APIRouter(prefix="/api", tags=["projects"])

# Day-1 simplification: single default user, created on first request
DEFAULT_USER_ID = "default-user"


async def _ensure_default_user(session: AsyncSession) -> User:
    result = await session.execute(select(User).where(User.id == DEFAULT_USER_ID))
    user = result.scalar_one_or_none()
    if not user:
        user = User(id=DEFAULT_USER_ID)
        session.add(user)
        await session.commit()
    return user


@router.get("/projects")
async def list_projects(session: AsyncSession = Depends(get_session)) -> list[ProjectRead]:
    await _ensure_default_user(session)
    stmt = (
        select(Project, func.count(Thread.id).label("thread_count"))
        .outerjoin(Thread, Thread.project_id == Project.id)
        .where(Project.user_id == DEFAULT_USER_ID)
        .group_by(Project.id)
        .order_by(Project.created_at.desc())
    )
    result = await session.execute(stmt)
    return [
        ProjectRead(
            id=row.Project.id,
            name=row.Project.name,
            created_at=row.Project.created_at,
            thread_count=row.thread_count,
        )
        for row in result.all()
    ]


@router.post("/projects")
async def create_project(
    body: ProjectCreate,
    session: AsyncSession = Depends(get_session),
) -> ProjectRead:
    await _ensure_default_user(session)
    project = Project(user_id=DEFAULT_USER_ID, name=body.name)
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return ProjectRead(
        id=project.id,
        name=project.name,
        created_at=project.created_at,
        thread_count=0,
    )


@router.get("/projects/{project_id}/threads")
async def list_threads(
    project_id: str,
    session: AsyncSession = Depends(get_session),
) -> list[ThreadRead]:
    stmt = (
        select(Thread, func.count(Message.id).label("msg_count"))
        .outerjoin(Message, Message.thread_id == Thread.id)
        .where(Thread.project_id == project_id)
        .group_by(Thread.id)
        .order_by(Thread.updated_at.desc())
    )
    result = await session.execute(stmt)
    return [
        ThreadRead(
            id=row.Thread.id,
            project_id=row.Thread.project_id,
            title=row.Thread.title,
            memory_mode=row.Thread.memory_mode,
            created_at=row.Thread.created_at,
            updated_at=row.Thread.updated_at,
            message_count=row.msg_count,
        )
        for row in result.all()
    ]


@router.post("/projects/{project_id}/threads")
async def create_thread(
    project_id: str,
    body: ThreadCreate,
    session: AsyncSession = Depends(get_session),
) -> ThreadRead:
    thread = Thread(
        project_id=project_id,
        title=body.title,
        memory_mode=body.memory_mode,
    )
    session.add(thread)
    await session.commit()
    await session.refresh(thread)
    return ThreadRead(
        id=thread.id,
        project_id=thread.project_id,
        title=thread.title,
        memory_mode=thread.memory_mode,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        message_count=0,
    )


@router.get("/threads/{thread_id}")
async def get_thread(
    thread_id: str,
    session: AsyncSession = Depends(get_session),
) -> ThreadDetailRead:
    stmt = (
        select(Thread)
        .options(
            selectinload(Thread.messages).selectinload(Message.attachments),
            selectinload(Thread.messages).selectinload(Message.refined_runs),
        )
        .where(Thread.id == thread_id)
    )
    result = await session.execute(stmt)
    thread = result.scalar_one_or_none()
    if not thread:
        raise HTTPException(404, "Thread not found")

    messages = []
    for msg in thread.messages:
        attachments = [
            AttachmentRead(
                id=a.id, filename=a.filename, filetype=a.filetype, created_at=a.created_at,
            )
            for a in msg.attachments
        ]
        refined_run = None
        if msg.refined_runs:
            rr = msg.refined_runs[0]
            refined_run = RefinedRunRead(
                id=rr.id,
                refiner_provider=rr.refiner_provider,
                refiner_model=rr.refiner_model,
                refined_json=rr.refined_json,
                created_at=rr.created_at,
            )
        messages.append(
            MessageRead(
                id=msg.id,
                role=msg.role,
                content=msg.content,
                created_at=msg.created_at,
                attachments=attachments,
                refined_run=refined_run,
            )
        )

    return ThreadDetailRead(
        id=thread.id,
        project_id=thread.project_id,
        title=thread.title,
        memory_mode=thread.memory_mode,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        messages=messages,
    )


@router.patch("/threads/{thread_id}")
async def update_thread(
    thread_id: str,
    body: ThreadUpdate,
    session: AsyncSession = Depends(get_session),
) -> ThreadRead:
    result = await session.execute(select(Thread).where(Thread.id == thread_id))
    thread = result.scalar_one_or_none()
    if not thread:
        raise HTTPException(404, "Thread not found")

    if body.title is not None:
        thread.title = body.title
    if body.memory_mode is not None:
        thread.memory_mode = body.memory_mode

    await session.commit()
    await session.refresh(thread)

    msg_count_result = await session.execute(
        select(func.count(Message.id)).where(Message.thread_id == thread_id)
    )
    msg_count = msg_count_result.scalar() or 0

    return ThreadRead(
        id=thread.id,
        project_id=thread.project_id,
        title=thread.title,
        memory_mode=thread.memory_mode,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        message_count=msg_count,
    )


@router.get("/messages/{message_id}/provider-runs")
async def get_provider_runs(
    message_id: str,
    session: AsyncSession = Depends(get_session),
) -> list[ProviderRunRead]:
    stmt = (
        select(ProviderRun)
        .where(ProviderRun.message_id == message_id)
        .order_by(ProviderRun.created_at)
    )
    result = await session.execute(stmt)
    runs = result.scalars().all()
    return [
        ProviderRunRead(
            id=pr.id,
            provider_name=pr.provider_name,
            model=pr.model,
            status=pr.status,
            raw_text=pr.raw_text,
            latency_ms=pr.latency_ms,
            input_tokens=pr.input_tokens,
            output_tokens=pr.output_tokens,
            total_tokens=pr.total_tokens,
            estimated_cost_usd=pr.estimated_cost_usd,
            created_at=pr.created_at,
        )
        for pr in runs
    ]
