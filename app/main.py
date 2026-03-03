from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.db.engine import engine
from app.db.init_db import init_db
from app.routes import api, billing, chat, images, projects, search, sse, upload
from app.services.provider_pool import ProviderPool
from app.utils.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logger = setup_logging(settings.debug)
    logger.info("Starting %s", settings.app_name)

    # Ensure data directories
    Path(settings.data_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.data_dir, "uploads").mkdir(parents=True, exist_ok=True)
    Path(settings.data_dir, "images").mkdir(parents=True, exist_ok=True)

    # Initialize database
    await init_db(engine)
    logger.info("Database initialized")

    # Initialize provider pool
    pool = ProviderPool(settings)
    await pool.initialize()
    app.state.provider_pool = pool

    yield

    await pool.shutdown()
    await engine.dispose()
    logger.info("Shutting down")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api.router)
    app.include_router(sse.router)
    app.include_router(upload.router)
    app.include_router(chat.router)
    app.include_router(projects.router)
    app.include_router(search.router)
    app.include_router(billing.router)
    app.include_router(images.router)

    static_dir = Path(__file__).resolve().parent.parent / "static"
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")

    return app


app = create_app()
