import asyncio
import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api", tags=["sse"])


@router.get("/stream")
async def stream_events():
    """SSE streaming example. Replace the generator body with a real AI provider call."""

    async def event_generator():
        for i in range(10):
            data = json.dumps({"count": i, "message": f"Event {i}"})
            yield f"data: {data}\n\n"
            await asyncio.sleep(0.5)
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
