from unittest.mock import MagicMock

from bot.config import get_ai_provider_api_keys
from bot.services.ai.router import MultiModelAIRouter
from bot.services.ops_monitor import OpsMonitor


def _clear_ai_key_environment(monkeypatch):
    for prefix in ("GEMINI", "GOOGLE", "GROQ", "OPENAI", "ANTHROPIC"):
        monkeypatch.delenv(f"{prefix}_API_KEY", raising=False)
        monkeypatch.delenv(f"{prefix}_API_KEYS", raising=False)
        for suffix in range(2, 5):
            monkeypatch.delenv(f"{prefix}_API_KEY_{suffix}", raising=False)


def test_shared_key_parser_includes_numbered_keys_and_google_alias(monkeypatch):
    _clear_ai_key_environment(monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY_2", "gemini-numbered")
    monkeypatch.setenv("GOOGLE_API_KEY", "google-alias")
    monkeypatch.setenv("OPENAI_API_KEY_3", "openai-numbered")

    assert get_ai_provider_api_keys("gemini") == ["gemini-numbered", "google-alias"]
    assert get_ai_provider_api_keys("OPENAI") == ["openai-numbered"]
    assert get_ai_provider_api_keys("unsupported") == []


def test_ai_router_recognizes_non_primary_and_alternate_provider_keys(monkeypatch):
    _clear_ai_key_environment(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY_2", "groq-numbered")
    monkeypatch.setenv("ANTHROPIC_API_KEY_3", "anthropic-numbered")
    router = MultiModelAIRouter()

    assert router._provider_configured("groq") is True
    assert router._provider_configured("anthropic") is True
    assert router._provider_configured("openai") is False


def test_ops_health_detects_any_configured_ai_provider(monkeypatch):
    _clear_ai_key_environment(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY_2", "openai-numbered")
    bot = MagicMock()
    bot.is_ready.return_value = True
    bot.db = object()

    assert OpsMonitor(bot).collect_health()["ai"] == "Healthy"
