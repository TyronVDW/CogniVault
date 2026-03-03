import asyncio
import logging
import re

from app.providers.base import AIProvider
from app.schemas.provider import ImageGenerationResponse, ProviderRequest, ProviderResponse

logger = logging.getLogger("app.orchestrator")

_IMAGE_PATTERNS = [
    re.compile(
        r"\b(generate|create|make|draw|design|produce|render|sketch)\b.*"
        r"\b(image|picture|photo|logo|icon|illustration|art|artwork|graphic|visual|banner|poster|avatar|thumbnail|diagram|svg)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(image|picture|photo|logo|icon|illustration|art|artwork|graphic|visual|banner|poster|avatar|thumbnail)\b.*"
        r"\b(of|for|showing|depicting|with)\b",
        re.IGNORECASE,
    ),
]


def is_image_request(text: str) -> bool:
    """Detect if a user message is asking for image generation."""
    for pattern in _IMAGE_PATTERNS:
        if pattern.search(text):
            return True
    return False


async def fan_out(
    providers: dict[str, AIProvider],
    request: ProviderRequest,
) -> list[ProviderResponse]:
    """Send request to all providers in parallel, collect results.

    Partial failure is acceptable — failed providers return error responses.
    """

    async def _call(name: str, provider: AIProvider) -> ProviderResponse:
        try:
            req = request.model_copy(update={"model": provider.model})
            return await provider.generate(req)
        except Exception as e:
            logger.error("Provider %s failed: %s", name, e)
            return ProviderResponse(
                provider=name,
                model=getattr(provider, "model", "unknown"),
                content="",
                token_count=0,
                latency_ms=0,
                status="error",
                error=str(e),
            )

    tasks = [_call(name, provider) for name, provider in providers.items()]
    results = await asyncio.gather(*tasks)
    return list(results)


async def image_fan_out(
    providers: dict[str, AIProvider],
    prompt: str,
) -> list[ImageGenerationResponse]:
    """Send image generation request to all capable providers in parallel."""

    async def _call(name: str, provider: AIProvider) -> ImageGenerationResponse:
        try:
            return await provider.generate_image(prompt)
        except Exception as e:
            logger.error("Image generation failed for %s: %s", name, e)
            return ImageGenerationResponse(
                provider=name,
                model="unknown",
                status="error",
                error=str(e),
            )

    capable = {
        name: p for name, p in providers.items() if p.supports_image_generation
    }
    if not capable:
        return []

    tasks = [_call(name, provider) for name, provider in capable.items()]
    results = await asyncio.gather(*tasks)
    return list(results)
