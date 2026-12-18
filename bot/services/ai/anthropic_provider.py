"""Anthropic (Claude) Provider Adapter for KROVEX.

Implements asynchronous communication with Anthropic Messages API
via aiohttp with zero external heavy SDK dependencies and strict credential redaction.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Dict, List, Optional
import aiohttp

from bot.services.ai.base_provider import AIResponse, BaseAIProvider
from bot.utils.logger import get_logger

logger = get_logger("death_bot.ai.anthropic")

ANTHROPIC_API_ENDPOINT = "https://api.anthropic.com/v1/messages"
ANTHROPIC_API_VERSION = "2023-06-01"


class AnthropicProvider(BaseAIProvider):
    """Asynchronous Anthropic (Claude) API provider using raw HTTP REST."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "claude-3-5-haiku-20241022",
        session: Optional[aiohttp.ClientSession] = None,
    ) -> None:
        self.api_key = api_key.strip() if api_key and api_key.strip() else None
        self.model = model.strip() if model and model.strip() else "claude-3-5-haiku-20241022"
        self._session = session
        self._owns_session = False

    @property
    def is_configured(self) -> bool:
        """True if Anthropic API key is configured."""
        return bool(self.api_key)

    async def _get_session(self) -> aiohttp.ClientSession:
        """Ensure an active aiohttp ClientSession exists."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
            self._owns_session = True
        return self._session

    def _sanitize_log_url(self, url: str) -> str:
        """Mask API key query parameters in logs."""
        if not self.api_key:
            return url
        return url.replace(self.api_key, "***REDACTED***")

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        temperature: float = 0.8,
        max_tokens: int = 400,
        timeout: float = 12.0,
    ) -> AIResponse:
        """Generate conversational reply using Anthropic Messages API."""
        if not self.is_configured:
            return AIResponse(
                content="",
                model=self.model,
                success=False,
                error="Anthropic API key is not configured.",
            )

        # Build messages array (Anthropic uses 'user' and 'assistant', system is separate)
        anthropic_messages: List[Dict[str, Any]] = []

        for msg in messages:
            role = msg.get("role", "user")
            # Map role: Anthropic uses 'user' and 'assistant'
            anthropic_role = "assistant" if role in ("model", "assistant") else "user"
            content = msg.get("content", "").strip()
            if content:
                anthropic_messages.append({"role": anthropic_role, "content": content})

        # Ensure first turn is from user
        while anthropic_messages and anthropic_messages[0]["role"] == "assistant":
            anthropic_messages.pop(0)

        if not anthropic_messages:
            return AIResponse(
                content="",
                model=self.model,
                success=False,
                error="Cannot generate response with empty message history.",
            )

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": anthropic_messages,
            "temperature": max(0.0, min(temperature, 1.0)),
            "max_tokens": max(10, min(max_tokens, 2048)),
        }

        if system_prompt and system_prompt.strip():
            payload["system"] = system_prompt.strip()

        session = await self._get_session()
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": ANTHROPIC_API_VERSION,
        }

        try:
            async with session.post(
                ANTHROPIC_API_ENDPOINT,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                status = resp.status

                if status == 429:
                    logger.warning("Anthropic API rate limit exceeded (HTTP 429).")
                    return AIResponse(
                        content="",
                        model=self.model,
                        success=False,
                        error="AI provider rate limit reached (HTTP 429). Please try again shortly.",
                    )

                if status != 200:
                    try:
                        err_json = await resp.json()
                        err_msg = err_json.get("error", {}).get("message", f"HTTP {status}")
                    except Exception:
                        err_msg = f"HTTP {status}"

                    # Scrub any potential key reflection in error message
                    if self.api_key and self.api_key in err_msg:
                        err_msg = err_msg.replace(self.api_key, "***REDACTED***")

                    logger.error("Anthropic API error [Status %d]: %s", status, err_msg)
                    return AIResponse(
                        content="",
                        model=self.model,
                        success=False,
                        error=f"Anthropic API returned status {status}: {err_msg}",
                    )

                data = await resp.json()
                content_list = data.get("content", [])
                if not content_list:
                    return AIResponse(
                        content="",
                        model=self.model,
                        success=False,
                        error="No response content returned by Anthropic.",
                    )

                # Anthropic returns content as array of blocks, get text blocks
                text_fragments = [block.get("text", "") for block in content_list if block.get("type") == "text"]
                reply_text = "".join(text_fragments).strip()

                usage_meta = data.get("usage", {})
                total_tokens = (usage_meta.get("input_tokens", 0) + usage_meta.get("output_tokens", 0))

                return AIResponse(
                    content=reply_text,
                    model=self.model,
                    tokens_used=total_tokens,
                    finish_reason=data.get("stop_reason", "end_turn"),
                    success=True,
                    error=None,
                )

        except asyncio.TimeoutError:
            logger.warning("Anthropic request timed out after %.1f seconds.", timeout)
            return AIResponse(
                content="",
                model=self.model,
                success=False,
                error="AI provider request timed out. Please try again.",
            )
        except aiohttp.ClientConnectorError as exc:
            logger.error("Network connection error reaching Anthropic: %s", exc)
            return AIResponse(
                content="",
                model=self.model,
                success=False,
                error="Network connection error reaching AI provider.",
            )
        except Exception as exc:
            logger.error("Unexpected error invoking Anthropic: %s", exc, exc_info=True)
            return AIResponse(
                content="",
                model=self.model,
                success=False,
                error=f"Unexpected error: {type(exc).__name__}",
            )

    async def close(self) -> None:
        """Close dedicated HTTP session if owned."""
        if self._owns_session and self._session and not self._session.closed:
            await self._session.close()
            self._session = None