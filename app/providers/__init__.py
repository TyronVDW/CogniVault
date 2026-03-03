from app.providers.anthropic import AnthropicProvider
from app.providers.base import AIProvider
from app.providers.openai import OpenAIProvider
from app.providers.xai import XAIProvider

PROVIDER_REGISTRY: dict[str, type[AIProvider]] = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "xai": XAIProvider,
}
