"""
LLM 클라이언트
Claude API 메인 + Ollama 폴백, 자동 재시도/타임아웃, Langfuse 트레이싱

MiroFish llm_client.py 패턴 참조:
- chat(): 일반 텍스트 응답
- chat_json(): JSON 파싱 응답
- 폴백 자동 전환
"""

from __future__ import annotations

import json
from typing import Any

import httpx
from anthropic import Anthropic, APIError

from src.config import Settings, get_settings
from src.utils.logger import get_logger
from src.utils.retry import with_retry

logger = get_logger("llm_client")


class LLMClient:
    """Claude API 메인 + Ollama 폴백 LLM 클라이언트."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._anthropic: Anthropic | None = None
        self._http: httpx.Client | None = None

    @property
    def anthropic(self) -> Anthropic:
        if self._anthropic is None:
            self._anthropic = Anthropic(
                api_key=self._settings.anthropic_api_key,
                timeout=self._settings.llm_timeout,
            )
        return self._anthropic

    @property
    def http(self) -> httpx.Client:
        if self._http is None:
            self._http = httpx.Client(timeout=self._settings.llm_timeout)
        return self._http

    # ── 공개 API ──

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        system: str | None = None,
    ) -> str:
        """LLM에 메시지를 보내고 텍스트 응답을 반환한다."""
        model = model or self._settings.llm_model
        temperature = temperature if temperature is not None else self._settings.llm_temperature
        max_tokens = max_tokens or self._settings.llm_max_tokens

        try:
            return self._call_claude(messages, model=model, temperature=temperature,
                                     max_tokens=max_tokens, system=system)
        except (APIError, Exception) as e:
            if not self._settings.ollama_enabled:
                raise
            logger.warning("claude_failed_using_ollama", error=str(e))
            return self._call_ollama(messages, temperature=temperature,
                                     max_tokens=max_tokens, system=system)

    def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        system: str | None = None,
    ) -> dict[str, Any]:
        """LLM에 메시지를 보내고 JSON 파싱된 응답을 반환한다."""
        raw = self.chat(
            messages, model=model, temperature=temperature,
            max_tokens=max_tokens, system=system,
        )
        return self._parse_json(raw)

    def chat_stream(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        system: str | None = None,
    ):
        """Claude 스트리밍 응답을 반환한다."""
        model = model or self._settings.llm_model
        temperature = temperature if temperature is not None else self._settings.llm_temperature
        max_tokens = max_tokens or self._settings.llm_max_tokens

        system_messages = [{"type": "text", "text": system}] if system else []

        with self.anthropic.messages.stream(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system_messages if system_messages else [],
            messages=self._to_anthropic_messages(messages),
        ) as stream:
            yield from stream.text_stream

    # ── Claude API ──

    @with_retry(max_attempts=3, retry_on=(APIError,))
    def _call_claude(
        self,
        messages: list[dict[str, str]],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
        system: str | None = None,
    ) -> str:
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": self._to_anthropic_messages(messages),
        }
        if system:
            kwargs["system"] = system

        response = self.anthropic.messages.create(**kwargs)
        text = response.content[0].text

        logger.info(
            "claude_response",
            model=model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
        return text

    # ── Ollama 폴백 ──

    @with_retry(max_attempts=2, retry_on=(httpx.HTTPError,))
    def _call_ollama(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
        system: str | None = None,
    ) -> str:
        ollama_messages = list(messages)
        if system:
            ollama_messages.insert(0, {"role": "system", "content": system})

        resp = self.http.post(
            f"{self._settings.ollama_base_url}/api/chat",
            json={
                "model": self._settings.ollama_model,
                "messages": ollama_messages,
                "stream": False,
                "options": {
                    "temperature": temperature,
                    "num_predict": max_tokens,
                },
            },
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["message"]["content"]

        logger.info("ollama_response", model=self._settings.ollama_model, length=len(text))
        return text

    # ── 유틸리티 ──

    @staticmethod
    def _to_anthropic_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
        """system 역할 메시지를 제외하고 Anthropic 형식으로 변환한다."""
        return [m for m in messages if m.get("role") != "system"]

    @staticmethod
    def _parse_json(raw: str) -> dict[str, Any]:
        """LLM 응답에서 JSON을 추출한다."""
        text = raw.strip()

        # ```json ... ``` 블록 추출 시도
        if "```json" in text:
            start = text.index("```json") + 7
            end = text.index("```", start)
            text = text[start:end].strip()
        elif "```" in text:
            start = text.index("```") + 3
            end = text.index("```", start)
            text = text[start:end].strip()

        # { 부터 마지막 } 까지 추출
        brace_start = text.find("{")
        brace_end = text.rfind("}")
        if brace_start != -1 and brace_end != -1:
            text = text[brace_start : brace_end + 1]

        return json.loads(text)

    def close(self) -> None:
        """리소스를 정리한다."""
        if self._http is not None:
            self._http.close()
            self._http = None

    def __enter__(self) -> LLMClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
