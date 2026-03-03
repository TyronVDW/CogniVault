import base64
import logging
from pathlib import Path

logger = logging.getLogger("app.file_processor")


async def extract_file_content(file_bytes: bytes, filename: str) -> dict:
    """Extract text content from an uploaded file.

    Returns dict with keys: type, filename, content (text or base64), media_type (for images).
    """
    ext = Path(filename).suffix.lower()

    if ext == ".txt":
        return {
            "type": "text",
            "filename": filename,
            "content": file_bytes.decode("utf-8", errors="replace"),
        }

    if ext == ".pdf":
        return {
            "type": "text",
            "filename": filename,
            "content": _extract_pdf_text(file_bytes),
        }

    if ext in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
        from app.services.evidence import maybe_ocr_image

        ocr_text = maybe_ocr_image(file_bytes)
        b64 = base64.b64encode(file_bytes).decode("ascii")
        mime_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".webp": "image/webp",
        }
        result = {
            "type": "image",
            "filename": filename,
            "content": b64,
            "media_type": mime_map.get(ext, "image/png"),
        }
        if ocr_text:
            result["ocr_text"] = ocr_text
        return result

    return {"type": "unsupported", "filename": filename, "content": ""}


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract text from PDF bytes using PyMuPDF."""
    try:
        import fitz  # PyMuPDF

        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        text_parts = []
        for page in doc:
            text_parts.append(page.get_text())
        doc.close()
        return "\n".join(text_parts)
    except ImportError:
        logger.warning("PyMuPDF not installed; PDF text extraction unavailable")
        return "[PDF text extraction unavailable — install PyMuPDF]"
    except Exception as e:
        logger.error("PDF extraction failed: %s", e)
        return f"[PDF extraction error: {e}]"
