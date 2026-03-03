import json
import logging

from pydantic import ValidationError

from app.db.models import EvidenceChunk
from app.providers.base import AIProvider
from app.schemas.chat import (
    Citation,
    ContentBlock,
    Disagreement,
    ProviderStatus,
    RefinedResponse,
)
from app.schemas.provider import MessageItem, ProviderRequest, ProviderResponse

logger = logging.getLogger("app.refiner")

REFINER_SYSTEM_PROMPT = """You are an evidence-driven response refiner for CogniVault.

You receive:
1. The user's original question
2. Multiple AI provider responses to that question
3. Evidence chunks from uploaded documents (each with a stable chunk_id)

RULES — follow these strictly:
- PREFER evidence from documents over provider consensus or majority vote
- NEVER invent citations — only cite chunk_ids that appear in the evidence section below
- If a claim is directly supported by evidence: confidence = "high"
- If partially supported: confidence = "medium"
- If no evidence exists (provider consensus only): confidence = "low"
- If providers disagree, state the resolution_basis:
    "evidence" = resolved by document evidence
    "consensus" = majority of providers agree
    "reasoning" = resolved by logical analysis
- Claims that cannot be verified go in needs_verification
- Never claim "verified" without citing a chunk_id

You MUST respond with valid JSON matching this EXACT schema — no markdown fences, no commentary:
{
  "final_answer": "Concise summary answer",
  "content_blocks": [
    {"type": "markdown", "content": "..."},
    {"type": "code", "content": "...", "language": "python"},
    {"type": "callout", "content": "...", "title": "Note"}
  ],
  "citations": [
    {"claim": "...", "supports": ["pdf:doc.pdf#chunk3"], "confidence": "high"}
  ],
  "needs_verification": ["unverifiable claim"],
  "agreements": ["point where providers agree"],
  "disagreements": [
    {"point": "...", "resolution_basis": "evidence"}
  ]
}

Content block types: markdown, code, json, table, callout.
Note: image_group blocks are handled separately by the system — do NOT generate image_group blocks yourself."""


def _build_user_message(
    user_message: str,
    responses: list[ProviderResponse],
    evidence_chunks: list[EvidenceChunk],
) -> str:
    parts = [f"Original user question:\n{user_message}"]

    if evidence_chunks:
        parts.append("\n=== EVIDENCE CHUNKS ===")
        for chunk in evidence_chunks:
            parts.append(f"[{chunk.chunk_id}]\n{chunk.text}")

    parts.append("\n=== PROVIDER RESPONSES ===")
    for r in responses:
        header = f"--- {r.provider} ({r.model}) [status: {r.status}, latency: {r.latency_ms:.0f}ms] ---"
        body = r.content if r.status == "success" else f"[Error: {r.error}]"
        parts.append(f"{header}\n{body}")

    parts.append("\nSynthesize into structured JSON. Cite evidence chunk_ids where applicable.")
    return "\n\n".join(parts)


def _build_retry_message(raw_output: str, error: str) -> str:
    return (
        f"Your previous response was not valid JSON. Error: {error}\n\n"
        f"Your previous output:\n{raw_output}\n\n"
        "Please fix and return ONLY valid JSON matching the schema. "
        "No markdown fences, no commentary, just the JSON object."
    )


def _build_provider_statuses(responses: list[ProviderResponse]) -> list[ProviderStatus]:
    return [
        ProviderStatus(
            provider=r.provider,
            model=r.model,
            latency_ms=r.latency_ms,
            token_count=r.token_count,
            input_tokens=r.input_tokens,
            output_tokens=r.output_tokens,
            estimated_cost_usd=r.estimated_cost_usd,
            status=r.status,
            error=r.error,
        )
        for r in responses
    ]


def _parse_refined(raw_json: str, thread_id: str, message_id: str, statuses: list[ProviderStatus]) -> RefinedResponse:
    """Parse refiner output and validate via Pydantic."""
    parsed = json.loads(raw_json)
    return RefinedResponse(
        final_answer=parsed.get("final_answer", ""),
        content_blocks=[ContentBlock(**b) for b in parsed.get("content_blocks", [])],
        citations=[Citation(**c) for c in parsed.get("citations", [])],
        needs_verification=parsed.get("needs_verification", []),
        agreements=parsed.get("agreements", []),
        disagreements=[Disagreement(**d) for d in parsed.get("disagreements", [])],
        provider_status=statuses,
        thread_id=thread_id,
        message_id=message_id,
    )


def _deterministic_fallback(
    raw_content: str,
    thread_id: str,
    message_id: str,
    statuses: list[ProviderStatus],
) -> RefinedResponse:
    """Last-resort fallback: wrap raw text as markdown, flag everything as unverified."""
    return RefinedResponse(
        final_answer=raw_content[:500] if raw_content else "Refiner produced no output.",
        content_blocks=[ContentBlock(type="markdown", content=raw_content)] if raw_content else [],
        citations=[],
        needs_verification=["Entire response — refiner output was not parseable"],
        agreements=[],
        disagreements=[],
        provider_status=statuses,
        thread_id=thread_id,
        message_id=message_id,
    )


async def refine(
    provider: AIProvider,
    model: str,
    user_message: str,
    responses: list[ProviderResponse],
    evidence_chunks: list[EvidenceChunk],
    thread_id: str,
    message_id: str,
) -> RefinedResponse:
    """Send all provider responses + evidence to refiner model for synthesis.

    Strategy: parse JSON → retry once on failure → deterministic fallback.
    """
    statuses = _build_provider_statuses(responses)

    # Check if any providers succeeded
    successful = [r for r in responses if r.status == "success" and r.content]
    if not successful:
        return RefinedResponse(
            final_answer="All AI providers failed to respond. Please try again.",
            content_blocks=[
                ContentBlock(type="callout", content="All AI providers failed to respond.", title="Error")
            ],
            citations=[],
            needs_verification=[],
            agreements=[],
            disagreements=[],
            provider_status=statuses,
            thread_id=thread_id,
            message_id=message_id,
        )

    user_msg = _build_user_message(user_message, responses, evidence_chunks)

    request = ProviderRequest(
        messages=[
            MessageItem(role="system", content=REFINER_SYSTEM_PROMPT),
            MessageItem(role="user", content=user_msg),
        ],
        model=model,
        max_tokens=4096,
        temperature=0.3,
    )

    # Attempt 1
    raw = await provider.generate(request)

    # If the refiner provider itself failed, skip JSON parsing entirely
    if raw.status != "success" or not raw.content:
        logger.warning("Refiner provider returned status=%s error=%s", raw.status, raw.error)
        return _deterministic_fallback(
            raw.content or "Refiner provider failed: " + (raw.error or "unknown error"),
            thread_id, message_id, statuses,
        )

    error_msg = ""
    try:
        return _parse_refined(raw.content, thread_id, message_id, statuses)
    except (json.JSONDecodeError, ValidationError, KeyError) as e:
        error_msg = str(e)
        logger.warning("Refiner JSON invalid (attempt 1): %s", error_msg)

    # Attempt 2: retry with correction prompt
    retry_request = ProviderRequest(
        messages=[
            MessageItem(role="system", content=REFINER_SYSTEM_PROMPT),
            MessageItem(role="user", content=user_msg),
            MessageItem(role="assistant", content=raw.content),
            MessageItem(role="user", content=_build_retry_message(raw.content, error_msg)),
        ],
        model=model,
        max_tokens=4096,
        temperature=0.2,
    )
    raw2 = await provider.generate(retry_request)

    if raw2.status != "success" or not raw2.content:
        logger.error("Refiner retry also failed (status=%s), using fallback", raw2.status)
        return _deterministic_fallback(raw.content, thread_id, message_id, statuses)

    try:
        return _parse_refined(raw2.content, thread_id, message_id, statuses)
    except (json.JSONDecodeError, ValidationError, KeyError):
        logger.error("Refiner JSON invalid after retry, using deterministic fallback")

    return _deterministic_fallback(raw.content, thread_id, message_id, statuses)
