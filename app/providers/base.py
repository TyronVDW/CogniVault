from abc import ABC, abstractmethod
from typing import AsyncIterator

from app.schemas.provider import ImageGenerationResponse, ProviderRequest, ProviderResponse


class AIProvider(ABC):
    """Abstract base class for AI provider adapters."""

    name: str
    model: str

    @abstractmethod
    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        """Return a complete response with metadata."""

    @abstractmethod
    async def stream(self, request: ProviderRequest) -> AsyncIterator[str]:
        """Yield response tokens as they arrive."""

    @abstractmethod
    async def close(self) -> None:
        """Clean up httpx client."""

    @property
    def supports_image_generation(self) -> bool:
        return False

    async def generate_image(self, prompt: str) -> ImageGenerationResponse:
        """Generate images from prompt. Override in providers that support it."""
        return ImageGenerationResponse(
            provider=self.name,
            model=self.model,
            status="error",
            error="Image generation not supported by this provider",
        )
