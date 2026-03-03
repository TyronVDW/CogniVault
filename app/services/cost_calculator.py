import logging

from app.config import PROVIDER_PRICING

logger = logging.getLogger("app.cost_calculator")


def calculate_cost(
    provider_name: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> float | None:
    """Calculate estimated cost in USD for a provider call.

    Returns None if pricing data is not available for the model.
    """
    provider_prices = PROVIDER_PRICING.get(provider_name)
    if not provider_prices:
        logger.warning("No pricing config for provider: %s", provider_name)
        return None

    model_prices = provider_prices.get(model)
    if not model_prices:
        logger.warning("No pricing config for model: %s/%s", provider_name, model)
        return None

    cost = (
        (input_tokens / 1000.0) * model_prices["input_per_1k"]
        + (output_tokens / 1000.0) * model_prices["output_per_1k"]
    )
    return round(cost, 6)
