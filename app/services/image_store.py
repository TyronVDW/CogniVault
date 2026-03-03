import base64
import logging
import uuid
from pathlib import Path

import httpx

logger = logging.getLogger("app.image_store")


async def persist_image(raw_image_data, data_dir: str) -> str:
    """Download/decode image and save locally. Returns local served URL."""
    images_dir = Path(data_dir) / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4().hex}.png"
    filepath = images_dir / filename

    try:
        if raw_image_data.url:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.get(raw_image_data.url)
                resp.raise_for_status()
                filepath.write_bytes(resp.content)
        elif raw_image_data.b64_json:
            filepath.write_bytes(base64.b64decode(raw_image_data.b64_json))
        else:
            logger.warning("No image data (url or b64) to persist")
            return ""
    except Exception as e:
        logger.error("Failed to persist image: %s", e)
        return ""

    logger.info("Saved image: %s", filename)
    return f"/api/images/{filename}"
