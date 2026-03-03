import json
import time
from typing import AsyncIterator

import httpx

from app.providers.base import AIProvider
from app.schemas.provider import ProviderRequest, ProviderResponse
from app.services.cost_calculator import calculate_cost


class AnthropicProvider(AIProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str):
        self.model = model
        self.client = httpx.AsyncClient(
            base_url="https://api.anthropic.com/v1",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            timeout=60.0,
        )

    def _split_system(self, request: ProviderRequest) -> tuple[str, list[dict]]:
        """Anthropic uses system as a top-level param, not in messages."""
        system_msg = ""
        messages = []
        for m in request.messages:
            if m.role == "system":
                system_msg = m.content if isinstance(m.content, str) else ""
            else:
                messages.append(m.model_dump())
        return system_msg, messages

    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        start = time.monotonic()
        try:
            system_msg, messages = self._split_system(request)
            body: dict = {
                "model": request.model or self.model,
                "messages": messages,
                "max_tokens": request.max_tokens,
                "temperature": request.temperature,
            }
            if system_msg:
                body["system"] = system_msg

            resp = await self.client.post("/messages", json=body)
            resp.raise_for_status()
            data = resp.json()
            content = "".join(
                block["text"] for block in data["content"] if block["type"] == "text"
            )
            usage = data.get("usage", {})
            input_tok = usage.get("input_tokens", 0)
            output_tok = usage.get("output_tokens", 0)
            total_tok = input_tok + output_tok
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
            error_msg = f"{e.response.status_code}: {detail}"
            return ProviderResponse(
                provider=self.name,
                model=request.model or self.model,
                content="",
                token_count=0,
                latency_ms=(time.monotonic() - start) * 1000,
                status="error",
                error=error_msg,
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
        system_msg, messages = self._split_system(request)
        body: dict = {
            "model": request.model or self.model,
            "messages": messages,
            "max_tokens": request.max_tokens,
            "stream": True,
        }
        if system_msg:
            body["system"] = system_msg

        async with self.client.stream("POST", "/messages", json=body) as resp:
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    chunk = json.loads(line[6:])
                    if chunk.get("type") == "content_block_delta":
                        delta = chunk.get("delta", {}).get("text", "")
                        if delta:
                            yield delta

    async def close(self) -> None:
        await self.client.aclose()
