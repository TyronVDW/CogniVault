from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.session import get_session
from app.services.evidence import chunk_text, store_chunks
from app.services.file_processor import extract_file_content

router = APIRouter(prefix="/api", tags=["upload"])

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".txt"}


@router.post("/upload")
async def upload_file(
    file: UploadFile,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
):
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"File type '{ext}' not allowed")

    content = await file.read()
    if len(content) > settings.max_upload_size:
        raise HTTPException(413, "File too large")

    upload_dir = Path(settings.data_dir) / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    dest = upload_dir / file.filename
    dest.write_bytes(content)

    # Extract text and create evidence chunks
    extracted = await extract_file_content(content, file.filename)
    chunk_count = 0
    if extracted["type"] == "text" and extracted.get("content"):
        source = "pdf" if ext == ".pdf" else "txt"
        chunks = chunk_text(
            extracted["content"], source, file.filename,
            settings.chunk_size, settings.chunk_overlap,
        )
        if chunks:
            chunk_count = await store_chunks(session, chunks)
            await session.commit()

    return {
        "filename": file.filename,
        "size": len(content),
        "type": file.content_type,
        "chunks_created": chunk_count,
    }
