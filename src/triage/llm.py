"""Model setup and spend tracking. Any LangChain chat model with tool calling."""
import os

from langchain.chat_models import init_chat_model

MAX_OUTPUT_TOKENS = 2000


def prices():
    """USD per million tokens (input, output), from the environment."""
    try:
        return (float(os.environ["PRICE_INPUT_PER_MTOK"]),
                float(os.environ["PRICE_OUTPUT_PER_MTOK"]))
    except (KeyError, ValueError):
        raise SystemExit("Set PRICE_INPUT_PER_MTOK and PRICE_OUTPUT_PER_MTOK in .env "
                         "(0 for a local model) so spend stays tracked") from None


def make_model():
    name = os.environ.get("MODEL", "")
    provider, _, model = name.partition(":")
    if not provider or not model:
        raise SystemExit("Set MODEL=provider:model in .env")
    prices()  # fail before the first call, not after it
    if provider == "ollama":
        return init_chat_model(name, num_predict=MAX_OUTPUT_TOKENS)
    return init_chat_model(name, max_tokens=MAX_OUTPUT_TOKENS, max_retries=1)


def cost(message):
    usage = getattr(message, "usage_metadata", None)
    if not usage:
        return 0.0
    price_in, price_out = prices()
    return (usage["input_tokens"] * price_in + usage["output_tokens"] * price_out) / 1e6


def stop_reason(message):
    """Providers name this field differently."""
    meta = message.response_metadata
    return meta.get("stop_reason") or meta.get("finish_reason") or meta.get("done_reason")
