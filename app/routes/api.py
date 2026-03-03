from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.services.store import store

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/health")
async def health(settings: Settings = Depends(get_settings)):
    return {"status": "ok", "app": settings.app_name}


@router.get("/store/{key}")
async def get_value(key: str):
    value = store.get(key)
    if value is None:
        return {"key": key, "value": None, "found": False}
    return {"key": key, "value": value, "found": True}


@router.post("/store/{key}")
async def set_value(key: str, body: dict):
    store.set(key, body.get("value"))
    return {"key": key, "stored": True}


@router.delete("/store/{key}")
async def delete_value(key: str):
    deleted = store.delete(key)
    return {"key": key, "deleted": deleted}
