"""OpenAI Provider Adapter for KROVEX.

Implements asynchronous communication with OpenAI Chat Completions API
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

logger = get_logger("death_bot.ai.openai")

OPENAI_API_ENDPOINT = "https://api.openai.com/v1/chat/completions"


class OpenAIProvider(BaseAIProvider):
    """Asynchronous OpenAI API provider using raw HTTP REST."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-4o-mini",
        session: Optional[aiohttp.ClientSession] = None,
    ) -> None:
        self.api_key = api_key.strip() if api_key and api_key.strip() else None
        self.model = model.strip() if model and model.strip() else "gpt-4o-mini"
        self._session = session
        self._owns_session = False

    @property
    def is_configured(self) -> bool:
        """True if OpenAI API key is configured."""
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
        """Generate conversational reply using OpenAI Chat Completions API."""
        if not self.is_configured:
            return AIResponse(
                content="",
                model=self.model,
                success=False,
                error="OpenAI API key is not configured.",
            )

        # Build messages array (OpenAI uses 'system', 'user', 'assistant')
        openai_messages: List[Dict[str, Any]] = []

        if system_prompt and system_prompt.strip():
            openai_messages.append({"role": "system", "content": system_prompt.strip()})

        for msg in messages:
            role = msg.get("role", "user")
            # Map role: OpenAI uses 'user' and 'assistant'
            openai_role = "assistant" if role in ("model", "assistant") else "user"
            content = msg.get("content", "").strip()
            if content:
                openai_messages.append({"role": openai_role, "content": content})

        # Ensure first turn is from user (OpenAI allows leading assistant but we'll follow convention)
        # Remove any leading assistant messages
        while openai_messages and openai_messages[0]["role"] == "assistant":
            openai_messages.pop(0)

        if not openai_messages:
            return AIResponse(
                content="",
                model=self.model,
                success=False,
                error="Cannot generate response with empty message history.",
            )

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": openai_messages,
            "temperature": max(0.0, min(temperature, 1.0)),
            "max_tokens": max(10, min(max_tokens, 2048)),
        }

        session = await self._get_session()
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        try:
            async with session.post(
                OPENAI_API_ENDPOINT,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                status = resp.status

                if status == 429:
                    logger.warning("OpenAI API rate limit exceeded (HTTP 429).")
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

                    logger.error("OpenAI API error [Status %d]: %s", status, err_msg)
                    return AIResponse(
                        content="",
                        model=self.model,
                        success=False,
                        error=f"OpenAI API returned status {status}: {err_msg}",
                    )

                data = await resp.json()
                choices = data.get("choices", [])
                if not choices:
                    return AIResponse(
                        content="",
                        model=self.model,
                        success=False,
                        error="No response choices returned by OpenAI.",
                    )

                primary = choices[0]
                finish_reason = primary.get("finish_reason", "stop")
                message_obj = primary.get("message", {})
                reply_text = message_obj.get("content", "").strip()

                usage_meta = data.get("usage", {})
                total_tokens = usage_meta.get("total_tokens", 0)

                return AIResponse(
                    content=reply_text,
                    model=self.model,
                    tokens_used=total_tokens,
                    finish_reason=finish_reason,
                    success=True,
                    error=None,
                )

        except asyncio.TimeoutError:
            logger.warning("OpenAI request timed out after %.1f seconds.", timeout)
            return AIResponse(
                content="",
                model=self.model,
                success=False,
                error="AI provider request timed out. Please try again.",
            )
        except aiohttp.ClientConnectorError as exc:
            logger.error("Network connection error reaching OpenAI: %s", exc)
            return AIResponse(
                content="",
                model=self.model,
                success=False,
                error="Network connection error reaching AI provider.",
            )
        except Exception as exc:
            logger.error("Unexpected error invoking OpenAI: %s", exc, exc_info=True)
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