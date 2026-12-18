"""Round-robin selection for multiple credentials of the same AI provider."""

from __future__ import annotations

from typing import Dict, List

from bot.services.ai.base_provider import AIResponse, BaseAIProvider


class RoundRobinKeyProvider(BaseAIProvider):
    """Delegate each request to the next configured provider credential."""

    def __init__(self, providers: List[BaseAIProvider]) -> None:
        if not providers:
            raise ValueError("At least one AI provider instance is required.")
        self.providers = providers
        self._next_index = 0

    @property
    def is_configured(self) -> bool:
        return any(provider.is_configured for provider in self.providers)

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        temperature: float = 0.8,
        max_tokens: int = 400,
        timeout: float = 12.0,
    ) -> AIResponse:
        provider = self.providers[self._next_index]
        self._next_index = (self._next_index + 1) % len(self.providers)
        return await provider.generate_response(
            messages=messages,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
        )

    async def close(self) -> None:
        for provider in self.providers:
            await provider.close()
