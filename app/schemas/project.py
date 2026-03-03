from datetime import datetime

from pydantic import BaseModel


class ProjectCreate(BaseModel):
    name: str


class ProjectRead(BaseModel):
    id: str
    name: str
    created_at: datetime
    thread_count: int = 0


class ThreadCreate(BaseModel):
    title: str = ""
    memory_mode: str = "project_only"


class ThreadRead(BaseModel):
    id: str
    project_id: str
    title: str
    memory_mode: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ThreadUpdate(BaseModel):
    title: str | None = None
    memory_mode: str | None = None


class AttachmentRead(BaseModel):
    id: str
    filename: str
    filetype: str
    created_at: datetime


class ProviderRunRead(BaseModel):
    id: str
    provider_name: str
    model: str
    status: str
    raw_text: str
    latency_ms: float
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float | None = None
    created_at: datetime


class RefinedRunRead(BaseModel):
    id: str
    refiner_provider: str
    refiner_model: str
    refined_json: str
    created_at: datetime


class MessageRead(BaseModel):
    id: str
    role: str
    content: str
    created_at: datetime
    attachments: list[AttachmentRead] = []
    refined_run: RefinedRunRead | None = None


class ThreadDetailRead(BaseModel):
    id: str
    project_id: str
    title: str
    memory_mode: str
    created_at: datetime
    updated_at: datetime
    messages: list[MessageRead] = []
