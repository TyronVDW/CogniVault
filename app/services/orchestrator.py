import asyncio
import logging

from app.providers.base import AIProvider
from app.schemas.provider import ProviderRequest, ProviderResponse

logger = logging.getLogger("app.orchestrator")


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
