"""Provider Factory for KROVEX SOUL AI.

Instantiates the correct AI provider based on configuration.
"""

from __future__ import annotations

from typing import Any, Optional

from bot.config import Config
from bot.services.ai.base_provider import BaseAIProvider
from bot.services.ai.gemini_provider import GeminiProvider
from bot.services.ai.openai_provider import OpenAIProvider
from bot.services.ai.anthropic_provider import AnthropicProvider


def create_soul_provider(config: Config, session: Optional[Any] = None) -> BaseAIProvider:
    """Create and return the appropriate AI provider based on config.soul_provider."""
    provider_name = (config.soul_provider or "gemini").lower()

    if provider_name == "gemini":
        return GeminiProvider(
            api_key=config.gemini_api_key,
            model=config.soul_model,
            session=session,
        )
    elif provider_name == "openai":
        return OpenAIProvider(
            api_key=config.openai_api_key,
            model=config.openai_model,
            session=session,
        )
    elif provider_name == "anthropic":
        return AnthropicProvider(
            api_key=config.anthropic_api_key,
            model=config.anthropic_model,
            session=session,
        )
    elif provider_name == "groq":
        # Groq uses OpenAI-compatible API - could add a dedicated provider later
        from bot.services.ai.groq_provider import GroqProvider
        return GroqProvider(
            api_key=config.groq_api_key,
            model=config.groq_model,
            session=session,
        )
    else:
        # Fallback to Gemini
        return GeminiProvider(
            api_key=config.gemini_api_key,
            model=config.soul_model,
            session=session,
        )


__all__ = ["create_soul_provider"]