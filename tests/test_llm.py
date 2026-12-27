import pytest
from langchain_core.messages import AIMessage

from triage.llm import cost, make_model


def test_cost_uses_configured_prices(monkeypatch):
    monkeypatch.setenv("PRICE_INPUT_PER_MTOK", "1")
    monkeypatch.setenv("PRICE_OUTPUT_PER_MTOK", "5")
    usage = {"input_tokens": 1_000_000, "output_tokens": 200_000, "total_tokens": 1_200_000}
    assert cost(AIMessage("", usage_metadata=usage)) == 2.0


def test_refuses_without_model_or_prices(monkeypatch):
    for name in ("MODEL", "PRICE_INPUT_PER_MTOK", "PRICE_OUTPUT_PER_MTOK"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SystemExit):
        make_model()
    monkeypatch.setenv("MODEL", "openai:some-model")
    with pytest.raises(SystemExit):
        make_model()
