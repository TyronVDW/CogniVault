from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import get_settings

router = APIRouter(prefix="/api", tags=["images"])


@router.get("/images/{filename}")
async def serve_image(filename: str):
    """Serve a generated image from local storage."""
    # Sanitize filename to prevent directory traversal
    safe_name = Path(filename).name
    settings = get_settings()
    filepath = Path(settings.data_dir) / "images" / safe_name

    if not filepath.exists() or not filepath.is_file():
        raise HTTPException(status_code=404, detail="Image not found")

    suffix = filepath.suffix.lower()
    media_types = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }
    media_type = media_types.get(suffix, "image/png")

    return FileResponse(
        filepath,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )
