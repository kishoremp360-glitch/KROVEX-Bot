"""Provider Factory for KROVEX SOUL AI.

Instantiates the correct AI provider based on configuration.
"""

from __future__ import annotations

from typing import Any, Optional

from bot.config import BotConfig
from bot.services.ai.base_provider import BaseAIProvider
from bot.services.ai.gemini_provider import GeminiProvider
from bot.services.ai.openai_provider import OpenAIProvider
from bot.services.ai.anthropic_provider import AnthropicProvider
from bot.services.ai.key_rotation import RoundRobinKeyProvider
from bot.services.ai.groq_provider import GroqProvider


def _create_provider(
    provider_class: Any,
    keys: list[str],
    fallback_key: Optional[str],
    model: str,
    session: Optional[Any],
) -> BaseAIProvider:
    credentials = list(dict.fromkeys(key.strip() for key in keys if key and key.strip()))
    if not credentials and fallback_key and fallback_key.strip():
        credentials = [fallback_key.strip()]

    if len(credentials) <= 1:
        return provider_class(
            api_key=credentials[0] if credentials else None,
            model=model,
            session=session,
        )

    return RoundRobinKeyProvider([
        provider_class(api_key=key, model=model, session=session)
        for key in credentials
    ])


def create_soul_provider(config: BotConfig, session: Optional[Any] = None) -> BaseAIProvider:
    """Create and return the appropriate AI provider based on config.soul_provider."""
    provider_name = (config.soul_provider or "gemini").lower()

    if provider_name == "gemini":
        return _create_provider(
            GeminiProvider,
            getattr(config, "gemini_api_keys", []),
            config.gemini_api_key,
            model=config.soul_model,
            session=session,
        )
    elif provider_name == "openai":
        return _create_provider(
            OpenAIProvider,
            getattr(config, "openai_api_keys", []),
            config.openai_api_key,
            model=config.openai_model,
            session=session,
        )
    elif provider_name == "anthropic":
        return _create_provider(
            AnthropicProvider,
            getattr(config, "anthropic_api_keys", []),
            config.anthropic_api_key,
            model=config.anthropic_model,
            session=session,
        )
    elif provider_name == "groq":
        return _create_provider(
            GroqProvider,
            getattr(config, "groq_api_keys", []),
            config.groq_api_key,
            model=config.groq_model,
            session=session,
        )
    else:
        # Fallback to Gemini
        return _create_provider(
            GeminiProvider,
            getattr(config, "gemini_api_keys", []),
            config.gemini_api_key,
            model=config.soul_model,
            session=session,
        )


__all__ = ["create_soul_provider"]