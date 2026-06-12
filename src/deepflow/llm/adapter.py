"""LLMAdapter — unified LLM interface.

Maps Delphi's DeepFlow.AI.Adapter (LLM client abstraction + SmartRetry).

Phase 1 supports OpenAI and Claude backends.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import httpx

from deepflow.workflow.errors import LLMError


@dataclass
class LLMResponse:
    """Standardized LLM response."""

    text: str
    model: str = ""
    usage: dict[str, int] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0


class LLMAdapter(ABC):
    """Abstract base for all LLM backends."""

    @abstractmethod
    def complete(
        self,
        prompt: str,
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        ...

    @abstractmethod
    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> LLMResponse:
        ...


class OpenAIAdapter(LLMAdapter):
    """OpenAI API backend."""

    def __init__(self, api_key: str, base_url: str = "https://api.openai.com/v1") -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(60.0),
        )

    def complete(
        self,
        prompt: str,
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        model = model or "gpt-4o"
        t0 = time.monotonic()
        try:
            resp = self._client.post(
                "/chat/completions",
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": temperature,
                    **({"max_tokens": max_tokens} if max_tokens else {}),
                    **kwargs,
                },
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise LLMError(f"OpenAI error {exc.response.status_code}: {exc.response.text}") from exc
        except httpx.TransportError as exc:
            raise LLMError(f"OpenAI transport error: {exc}") from exc

        data = resp.json()
        latency = (time.monotonic() - t0) * 1000
        choice = data["choices"][0]
        usage = data.get("usage", {})
        return LLMResponse(
            text=choice["message"]["content"],
            model=model,
            usage={"prompt_tokens": usage.get("prompt_tokens", 0), "completion_tokens": usage.get("completion_tokens", 0)},
            raw=data,
            latency_ms=latency,
        )

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> LLMResponse:
        model = model or "gpt-4o"
        t0 = time.monotonic()
        try:
            resp = self._client.post(
                "/chat/completions",
                json={
                    "model": model,
                    "messages": messages,
                    "temperature": temperature,
                    **kwargs,
                },
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise LLMError(f"OpenAI error {exc.response.status_code}: {exc.response.text}") from exc
        except httpx.TransportError as exc:
            raise LLMError(f"OpenAI transport error: {exc}") from exc

        data = resp.json()
        latency = (time.monotonic() - t0) * 1000
        choice = data["choices"][0]
        usage = data.get("usage", {})
        return LLMResponse(
            text=choice["message"]["content"],
            model=model,
            usage={"prompt_tokens": usage.get("prompt_tokens", 0), "completion_tokens": usage.get("completion_tokens", 0)},
            raw=data,
            latency_ms=latency,
        )


class ClaudeAdapter(LLMAdapter):
    """Claude (Anthropic) API backend."""

    def __init__(self, api_key: str, base_url: str = "https://api.anthropic.com") -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            timeout=httpx.Timeout(60.0),
        )

    def complete(
        self,
        prompt: str,
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        return self.chat(
            [{"role": "user", "content": prompt}],
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        model = model or "claude-sonnet-4-6"
        # Separate system from user/assistant messages
        system_prompt = ""
        chat_msgs: list[dict[str, str]] = []
        for msg in messages:
            if msg["role"] == "system":
                system_prompt += msg["content"] + "\n"
            else:
                chat_msgs.append(msg)

        t0 = time.monotonic()
        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens or 4096,
            "messages": chat_msgs,
            **({"system": system_prompt.strip()} if system_prompt.strip() else {}),
            **({"temperature": temperature} if temperature != 0.7 else {}),
            **kwargs,
        }
        try:
            resp = self._client.post("/v1/messages", json=payload)
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise LLMError(f"Claude error {exc.response.status_code}: {exc.response.text}") from exc
        except httpx.TransportError as exc:
            raise LLMError(f"Claude transport error: {exc}") from exc

        data = resp.json()
        latency = (time.monotonic() - t0) * 1000
        content = data.get("content", [])
        text = "".join(block["text"] for block in content if block.get("type") == "text")
        usage = data.get("usage", {})
        return LLMResponse(
            text=text,
            model=model,
            usage={
                "prompt_tokens": usage.get("input_tokens", 0),
                "completion_tokens": usage.get("output_tokens", 0),
            },
            raw=data,
            latency_ms=latency,
        )
