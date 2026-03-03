import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import Attachment, Message, ProviderRun, RefinedRun, Thread
from app.db.session import get_session
from app.schemas.provider import MessageItem, ProviderRequest
from app.services.evidence import chunk_text, store_chunks
from app.services.file_processor import extract_file_content
from app.services.image_store import persist_image
from app.services.orchestrator import fan_out, image_fan_out, is_image_request
from app.services.refiner import refine
from app.services.retrieval import keyword_retrieve

logger = logging.getLogger("app.routes.chat")
router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat")
async def chat(
    request: Request,
    message: str = Form(...),
    thread_id: Optional[str] = Form(None),
    project_id: Optional[str] = Form(None),
    files: list[UploadFile] = File(default=[]),
    session: AsyncSession = Depends(get_session),
):
    pool = request.app.state.provider_pool
    settings = get_settings()

    async def event_stream():
        try:
            # --- Thread management ---
            thread = None
            if thread_id:
                result = await session.execute(select(Thread).where(Thread.id == thread_id))
                thread = result.scalar_one_or_none()

            if not thread:
                # Create a new thread (requires project_id)
                pid = project_id or "default"
                thread = Thread(project_id=pid, title=message[:80])
                session.add(thread)
                await session.flush()

            tid = thread.id

            # Update thread timestamp
            thread.updated_at = datetime.now(timezone.utc)
            if not thread.title:
                thread.title = message[:80]

            yield _sse("status", {"message": "Processing request...", "thread_id": tid})

            # --- Save user message ---
            user_msg = Message(thread_id=tid, role="user", content=message)
            session.add(user_msg)
            await session.flush()

            # --- File processing ---
            file_contexts = []
            for f in files:
                content_bytes = await f.read()
                extracted = await extract_file_content(content_bytes, f.filename)

                # Save file to disk
                file_dir = Path(settings.data_dir) / "uploads" / thread.project_id / tid
                file_dir.mkdir(parents=True, exist_ok=True)
                file_path = file_dir / f.filename
                file_path.write_bytes(content_bytes)

                # Create attachment record
                ext = Path(f.filename).suffix.lower()
                attachment = Attachment(
                    message_id=user_msg.id,
                    filename=f.filename,
                    filetype=ext,
                    storage_path=str(file_path),
                    extracted_text=extracted.get("content") if extracted["type"] == "text" else None,
                )
                session.add(attachment)
                await session.flush()

                # Chunk and store evidence
                text_content = extracted.get("content", "")
                if extracted["type"] == "text" and text_content:
                    source = "pdf" if ext == ".pdf" else "txt"
                    chunks = chunk_text(
                        text_content, source, f.filename,
                        settings.chunk_size, settings.chunk_overlap,
                    )
                    if chunks:
                        await store_chunks(session, chunks, attachment_id=attachment.id)

                file_contexts.append(extracted)

            # --- Evidence retrieval ---
            yield _sse("status", {"message": "Retrieving evidence..."})
            evidence_chunks = await keyword_retrieve(
                session, message, thread,
                user_id="default-user",
                top_k=settings.retrieval_top_k,
            )
            yield _sse("evidence", {
                "chunks_found": len(evidence_chunks),
                "scope": thread.memory_mode,
            })

            # --- Consulting providers ---
            _CONSULTING = {
                "xai": {"text": "Consulting Grok and his mom", "emoji": "\U0001F475"},
                "openai": {"text": "Consulting GPT nerds", "emoji": "\U0001F913"},
                "anthropic": {"text": "Claude's making sure they not talking shit", "emoji": "\U0001F680"},
            }
            for name, p in pool.get_enabled_providers().items():
                msg = _CONSULTING.get(name, {"text": f"Consulting {name}", "emoji": "\U0001F50D"})
                yield _sse("consulting", {"provider": name, **msg})

            # Load conversation history
            history_result = await session.execute(
                select(Message)
                .where(Message.thread_id == tid)
                .order_by(Message.created_at)
            )
            history = history_result.scalars().all()

            messages = [MessageItem(role="system", content="You are a helpful AI assistant.")]
            for msg in history[:-1]:  # Exclude current user message (added below with context)
                messages.append(MessageItem(role=msg.role, content=msg.content))

            # Build enriched user message with file context + evidence
            enriched = message
            if file_contexts:
                file_parts = []
                for fc in file_contexts:
                    if fc["type"] == "text":
                        file_parts.append(f"[File: {fc['filename']}]\n{fc['content'][:2000]}")
                    elif fc["type"] == "image":
                        file_parts.append(f"[Image: {fc['filename']} attached]")
                if file_parts:
                    enriched += "\n\n--- Attached files ---\n" + "\n\n".join(file_parts)

            if evidence_chunks:
                evidence_text = "\n".join(
                    f"[{ec.chunk_id}]\n{ec.text}" for ec in evidence_chunks
                )
                enriched += f"\n\n--- Relevant evidence ---\n{evidence_text}"

            messages.append(MessageItem(role="user", content=enriched))

            # --- Fan-out to providers ---
            provider_request = ProviderRequest(
                messages=messages,
                model="",
                max_tokens=4096,
                temperature=0.7,
            )

            # Run text + image generation in parallel if image request detected
            want_images = is_image_request(message)
            if want_images:
                yield _sse("status", {"message": "Generating images..."})
                text_task = fan_out(pool.get_enabled_providers(), provider_request)
                image_task = image_fan_out(pool.get_enabled_providers(), message)
                responses, image_responses = await asyncio.gather(text_task, image_task)
            else:
                responses = await fan_out(pool.get_enabled_providers(), provider_request)
                image_responses = []

            # Persist generated images locally
            generated_images = []
            for img_resp in image_responses:
                if img_resp.status != "success":
                    logger.warning(
                        "Image gen failed for %s: %s", img_resp.provider, img_resp.error,
                    )
                    continue
                for raw_img in img_resp.raw_images:
                    local_url = await persist_image(raw_img, settings.data_dir)
                    if local_url:
                        generated_images.append({
                            "url": local_url,
                            "provider": img_resp.provider,
                            "model": img_resp.model,
                            "alt": raw_img.revised_prompt or message,
                        })
                if img_resp.estimated_cost_usd:
                    message_cost_images = img_resp.estimated_cost_usd
                else:
                    message_cost_images = 0.0

            # Send provider status events
            message_cost = 0.0
            for r in responses:
                if r.estimated_cost_usd:
                    message_cost += r.estimated_cost_usd
                yield _sse("provider_done", {
                    "provider": r.provider,
                    "model": r.model,
                    "status": r.status,
                    "latency_ms": round(r.latency_ms, 1),
                    "token_count": r.token_count,
                    "input_tokens": r.input_tokens,
                    "output_tokens": r.output_tokens,
                    "estimated_cost_usd": r.estimated_cost_usd,
                    "preview": r.content[:200] if r.content else "",
                    "error": r.error,
                })
            # Add image generation costs
            for img_resp in image_responses:
                if img_resp.estimated_cost_usd:
                    message_cost += img_resp.estimated_cost_usd
                if img_resp.status == "success" and img_resp.raw_images:
                    yield _sse("provider_done", {
                        "provider": img_resp.provider,
                        "model": img_resp.model,
                        "status": "success",
                        "latency_ms": round(img_resp.latency_ms, 1),
                        "token_count": 0,
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "estimated_cost_usd": img_resp.estimated_cost_usd,
                        "preview": f"Generated {len(img_resp.raw_images)} image(s)",
                        "error": None,
                    })

            # --- Refine ---
            yield _sse("refining", {"text": "Refining with the real man Opus 4.6", "emoji": "\u2757"})

            # Create assistant message placeholder
            assistant_msg = Message(thread_id=tid, role="assistant", content="")
            session.add(assistant_msg)
            await session.flush()

            # Save provider runs
            for r in responses:
                pr = ProviderRun(
                    message_id=assistant_msg.id,
                    provider_name=r.provider,
                    model=r.model,
                    status=r.status,
                    latency_ms=r.latency_ms,
                    input_tokens=r.input_tokens,
                    output_tokens=r.output_tokens,
                    total_tokens=r.token_count,
                    estimated_cost_usd=r.estimated_cost_usd,
                    usage_json=json.dumps({
                        "input_tokens": r.input_tokens,
                        "output_tokens": r.output_tokens,
                        "total_tokens": r.token_count,
                        "estimated_cost_usd": r.estimated_cost_usd,
                    }),
                    raw_text=r.content,
                )
                session.add(pr)

            refiner_provider = pool.get_refiner_provider()
            if refiner_provider:
                refined = await refine(
                    provider=refiner_provider,
                    model=pool.refiner_model,
                    user_message=message,
                    responses=responses,
                    evidence_chunks=evidence_chunks,
                    thread_id=tid,
                    message_id=assistant_msg.id,
                )
            else:
                # Fallback: use best provider response directly
                from app.schemas.chat import ContentBlock, ProviderStatus, RefinedResponse

                successful = [r for r in responses if r.status == "success"]
                best = max(successful, key=lambda r: r.token_count) if successful else None
                refined = RefinedResponse(
                    final_answer=best.content[:500] if best else "No providers responded.",
                    content_blocks=[ContentBlock(type="markdown", content=best.content)] if best else [],
                    citations=[],
                    needs_verification=["No refiner configured — raw provider output"],
                    agreements=[],
                    disagreements=[],
                    provider_status=[
                        ProviderStatus(
                            provider=r.provider, model=r.model,
                            latency_ms=r.latency_ms, token_count=r.token_count,
                            input_tokens=r.input_tokens, output_tokens=r.output_tokens,
                            estimated_cost_usd=r.estimated_cost_usd,
                            status=r.status, error=r.error,
                        )
                        for r in responses
                    ],
                    thread_id=tid,
                    message_id=assistant_msg.id,
                )

            # Append image_group block if images were generated
            if generated_images:
                from app.schemas.chat import ContentBlock
                image_block = ContentBlock(
                    type="image_group",
                    content=f"Generated {len(generated_images)} image(s)",
                    title="Generated Images",
                    images=generated_images,
                )
                refined.content_blocks.append(image_block)

            # Update assistant message content
            assistant_msg.content = refined.final_answer
            # Save refined run (includes image_group block)
            rr = RefinedRun(
                message_id=assistant_msg.id,
                refiner_provider=pool._settings.refiner_provider if refiner_provider else "none",
                refiner_model=pool.refiner_model if refiner_provider else "none",
                refined_json=refined.model_dump_json(),
            )
            session.add(rr)

            # Sync assistant message to FTS5
            from sqlalchemy import text as sa_text
            await session.execute(
                sa_text(
                    "INSERT INTO search_index(entity_type, entity_id, thread_id, content) "
                    "VALUES (:etype, :eid, :tid, :content)"
                ),
                {
                    "etype": "message",
                    "eid": assistant_msg.id,
                    "tid": tid,
                    "content": refined.final_answer,
                },
            )

            await session.commit()

            # --- Stream refined output ---
            for block in refined.content_blocks:
                yield _sse("content_block_start", {
                    "type": block.type,
                    "language": block.language,
                    "title": block.title,
                    "images": block.images,
                })
                if block.content:
                    chunk_size = 12
                    for i in range(0, len(block.content), chunk_size):
                        yield _sse("token", {"text": block.content[i:i + chunk_size]})
                yield _sse("content_block_end", {})

            yield _sse("refined", json.loads(refined.model_dump_json()))
            yield _sse("done", {
                "thread_id": tid,
                "message_id": assistant_msg.id,
                "message_cost_usd": round(message_cost, 6),
            })
            yield "data: [DONE]\n\n"

        except Exception as e:
            logger.exception("Chat stream error")
            yield _sse("error", {"message": str(e)})
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _sse(event: str, data: dict | str) -> str:
    payload = json.dumps(data) if isinstance(data, dict) else data
    return f"event: {event}\ndata: {payload}\n\n"
