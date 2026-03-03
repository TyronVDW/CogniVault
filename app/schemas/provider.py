from pydantic import BaseModel


class MessageItem(BaseModel):
    role: str  # "system" | "user" | "assistant"
    content: str | list[dict]  # str for text, list for multimodal


class ProviderRequest(BaseModel):
    messages: list[MessageItem]
    model: str
    max_tokens: int = 4096
    temperature: float = 0.7


class ProviderResponse(BaseModel):
    provider: str
    model: str
    content: str
    token_count: int
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float
    estimated_cost_usd: float | None = None
    status: str = "success"
    error: str | None = None


class RawImageData(BaseModel):
    url: str = ""
    b64_json: str = ""
    revised_prompt: str | None = None


class ImageGenerationResponse(BaseModel):
    provider: str
    model: str
    raw_images: list[RawImageData] = []
    latency_ms: float = 0
    estimated_cost_usd: float | None = None
    status: str = "success"
    error: str | None = None
