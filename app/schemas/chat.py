from pydantic import BaseModel


class ContentBlock(BaseModel):
    type: str  # "markdown" | "code" | "json" | "table" | "callout" | "image_group"
    content: str
    language: str | None = None
    title: str | None = None
    images: list[dict] | None = None  # for image_group: [{url, provider, alt}]


class Citation(BaseModel):
    claim: str
    supports: list[str]  # chunk_ids, e.g. ["pdf:report.pdf#chunk3"]
    confidence: str  # "high" | "medium" | "low"


class Disagreement(BaseModel):
    point: str
    resolution_basis: str  # "evidence" | "consensus" | "reasoning"


class ProviderStatus(BaseModel):
    provider: str
    model: str
    latency_ms: float
    token_count: int
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float | None = None
    status: str  # "success" | "error" | "timeout"
    error: str | None = None


class RefinedResponse(BaseModel):
    final_answer: str
    content_blocks: list[ContentBlock]
    citations: list[Citation]
    needs_verification: list[str]
    agreements: list[str]
    disagreements: list[Disagreement]
    provider_status: list[ProviderStatus]
    thread_id: str
    message_id: str
