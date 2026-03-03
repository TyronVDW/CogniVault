import logging

from app.config import Settings
from app.providers import PROVIDER_REGISTRY
from app.providers.base import AIProvider

logger = logging.getLogger("app.provider_pool")


class ProviderPool:
    """Holds initialized AI provider instances. Created once at startup."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._providers: dict[str, AIProvider] = {}

    async def initialize(self) -> None:
        key_map = {
            "openai": (self._settings.openai_api_key, self._settings.openai_model),
            "anthropic": (self._settings.anthropic_api_key, self._settings.anthropic_model),
            "xai": (self._settings.xai_api_key, self._settings.xai_model),
        }
        for name, (api_key, model) in key_map.items():
            if api_key:
                cls = PROVIDER_REGISTRY[name]
                self._providers[name] = cls(api_key=api_key, model=model)
                logger.info("Initialized provider: %s (model: %s)", name, model)
            else:
                logger.warning("Skipping provider %s: no API key", name)

    def get_enabled_providers(self) -> dict[str, AIProvider]:
        return dict(self._providers)

    def get_provider(self, name: str) -> AIProvider | None:
        return self._providers.get(name)

    def get_refiner_provider(self) -> AIProvider | None:
        return self._providers.get(self._settings.refiner_provider)

    @property
    def refiner_model(self) -> str:
        return self._settings.refiner_model

    async def shutdown(self) -> None:
        for name, provider in self._providers.items():
            await provider.close()
            logger.info("Shut down provider: %s", name)
