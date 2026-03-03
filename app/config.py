from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "CogniVault"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000
    allowed_origins: list[str] = ["*"]
    max_upload_size: int = 10 * 1024 * 1024  # 10 MB

    # Provider API keys
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    xai_api_key: str = ""

    # Provider models
    openai_model: str = "gpt-4o"
    anthropic_model: str = "claude-sonnet-4-20250514"
    xai_model: str = "grok-4-latest"

    # Refiner
    refiner_provider: str = "anthropic"
    refiner_model: str = "claude-sonnet-4-20250514"

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/cognivault.db"

    # Storage
    data_dir: str = "data"

    # Evidence chunking
    chunk_size: int = 1000
    chunk_overlap: int = 200
    retrieval_top_k: int = 8

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache
def get_settings() -> Settings:
    return Settings()


# Static pricing per 1K tokens — update when provider pricing changes
OPENAI_PRICING: dict[str, dict[str, float]] = {
    "gpt-4o": {"input_per_1k": 0.0025, "output_per_1k": 0.01},
    "gpt-4o-mini": {"input_per_1k": 0.00015, "output_per_1k": 0.0006},
    "gpt-4-turbo": {"input_per_1k": 0.01, "output_per_1k": 0.03},
}

ANTHROPIC_PRICING: dict[str, dict[str, float]] = {
    "claude-sonnet-4-20250514": {"input_per_1k": 0.003, "output_per_1k": 0.015},
    "claude-opus-4-20250514": {"input_per_1k": 0.015, "output_per_1k": 0.075},
    "claude-haiku-4-20250514": {"input_per_1k": 0.0008, "output_per_1k": 0.004},
}

XAI_PRICING: dict[str, dict[str, float]] = {
    "grok-4-latest": {"input_per_1k": 0.003, "output_per_1k": 0.015},
    "grok-2-latest": {"input_per_1k": 0.002, "output_per_1k": 0.01},
    "grok-2": {"input_per_1k": 0.002, "output_per_1k": 0.01},
}

PROVIDER_PRICING: dict[str, dict[str, dict[str, float]]] = {
    "openai": OPENAI_PRICING,
    "anthropic": ANTHROPIC_PRICING,
    "xai": XAI_PRICING,
}
