import json
import time
from typing import AsyncIterator

import httpx

from app.providers.base import AIProvider
from app.schemas.provider import ProviderRequest, ProviderResponse
from app.services.cost_calculator import calculate_cost


class OpenAIProvider(AIProvider):
    name = "openai"

    def __init__(self, api_key: str, model: str):
        self.model = model
        self.client = httpx.AsyncClient(
            base_url="https://api.openai.com/v1",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=60.0,
        )

    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        start = time.monotonic()
        try:
            resp = await self.client.post(
                "/chat/completions",
                json={
                    "model": request.model or self.model,
                    "messages": [m.model_dump() for m in request.messages],
                    "max_tokens": request.max_tokens,
                    "temperature": request.temperature,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})
            input_tok = usage.get("prompt_tokens", 0)
            output_tok = usage.get("completion_tokens", 0)
            total_tok = usage.get("total_tokens", input_tok + output_tok)
            model_used = request.model or self.model
            cost = calculate_cost(self.name, model_used, input_tok, output_tok)
            return ProviderResponse(
                provider=self.name,
                model=model_used,
                content=content,
                token_count=total_tok,
                input_tokens=input_tok,
                output_tokens=output_tok,
                latency_ms=(time.monotonic() - start) * 1000,
                estimated_cost_usd=cost,
            )
        except httpx.HTTPStatusError as e:
            try:
                body = e.response.json()
                detail = body.get("error", {}).get("message", e.response.text)
            except Exception:
                detail = e.response.text
            return ProviderResponse(
                provider=self.name,
                model=request.model or self.model,
                content="",
                token_count=0,
                latency_ms=(time.monotonic() - start) * 1000,
                status="error",
                error=f"{e.response.status_code}: {detail}",
            )
        except Exception as e:
            return ProviderResponse(
                provider=self.name,
                model=request.model or self.model,
                content="",
                token_count=0,
                latency_ms=(time.monotonic() - start) * 1000,
                status="error",
                error=str(e),
            )

    async def stream(self, request: ProviderRequest) -> AsyncIterator[str]:
        async with self.client.stream(
            "POST",
            "/chat/completions",
            json={
                "model": request.model or self.model,
                "messages": [m.model_dump() for m in request.messages],
                "max_tokens": request.max_tokens,
                "temperature": request.temperature,
                "stream": True,
            },
        ) as resp:
            async for line in resp.aiter_lines():
                if line.startswith("data: ") and line != "data: [DONE]":
                    chunk = json.loads(line[6:])
                    delta = chunk["choices"][0].get("delta", {}).get("content", "")
                    if delta:
                        yield delta

    async def close(self) -> None:
        await self.client.aclose()
