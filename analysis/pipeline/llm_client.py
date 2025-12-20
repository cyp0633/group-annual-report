#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
OpenAI-compatible LLM client with retry and rate limiting.
"""

import json
import os
import time
from collections import deque
from threading import Lock
from typing import Any, Deque, Dict, Optional, Tuple

from openai import OpenAI


def _estimate_tokens(text: str) -> int:
    # Conservative heuristic: 1 token ~= 3 chars in English/Chinese mix.
    return max(1, len(text) // 3)


def _is_reasoning_model(model: str) -> bool:
    m = model.lower()
    return m.startswith(("o1", "o3")) or "reasoning" in m


class RateLimiter:
    """Thread-safe RPM/TPM limiter using a sliding window."""

    def __init__(self, rpm: Optional[int] = None, tpm: Optional[int] = None, window_seconds: int = 60):
        self.rpm = rpm or 0
        self.tpm = tpm or 0
        self.window_seconds = window_seconds
        self._lock = Lock()
        self._request_times: Deque[float] = deque()
        self._token_times: Deque[Tuple[float, int]] = deque()

    def _clean_old_entries(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._request_times and self._request_times[0] < cutoff:
            self._request_times.popleft()
        while self._token_times and self._token_times[0][0] < cutoff:
            self._token_times.popleft()

    def throttle(self, tokens: int) -> None:
        if self.rpm <= 0 and self.tpm <= 0:
            return

        while True:
            now = time.time()
            wait_time = 0.0
            with self._lock:
                self._clean_old_entries(now)

                if self.rpm > 0 and len(self._request_times) >= self.rpm:
                    oldest_request = self._request_times[0]
                    wait_time = max(wait_time, self.window_seconds - (now - oldest_request))

                if self.tpm > 0:
                    current_tokens = sum(t for _, t in self._token_times)
                    overflow = (current_tokens + tokens) - self.tpm
                    if overflow > 0 and self._token_times:
                        tokens_removed = 0
                        tpm_wait = 0.0
                        for ts, tcount in self._token_times:
                            tokens_removed += tcount
                            if tokens_removed >= overflow:
                                tpm_wait = self.window_seconds - (now - ts)
                                break
                        wait_time = max(wait_time, tpm_wait)

                if wait_time <= 0:
                    self._request_times.append(now)
                    if self.tpm > 0:
                        self._token_times.append((now, tokens))
                    return

            time.sleep(max(0.01, wait_time))


class LLMClient:
    """OpenAI-compatible LLM client with retry and rate limiting."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: str = "Moonshot-Kimi-K2-Instruct",
        max_retries: int = 3,
        retry_delay: float = 1.0,
        rate_limit_delay: float = 0.1,
        rpm: Optional[int] = None,
        tpm: Optional[int] = None,
        max_output_tokens: Optional[int] = None,
        use_responses: Optional[bool] = None,
        reasoning_effort: Optional[str] = None,
        reasoning_max_tokens: Optional[int] = None,
        extra_body: Optional[Dict[str, Any]] = None,
    ):
        # Allow CLI args to pass None; fall back to sensible defaults
        max_retries = max_retries if max_retries is not None else 3
        retry_delay = retry_delay if retry_delay is not None else 1.0
        rate_limit_delay = rate_limit_delay if rate_limit_delay is not None else 0.1

        # Prefer DashScope when a DashScope key is present, even if passed explicitly
        dashscope_key = os.environ.get("DASHSCOPE_API_KEY", "")
        use_dashscope = bool(dashscope_key) and (not api_key or api_key == dashscope_key)

        if use_dashscope:
            self.api_key = api_key or dashscope_key
            # Default base_url to DashScope compatible endpoint unless caller overrides
            self.base_url = base_url or os.environ.get(
                "OPENAI_BASE_URL",
                "https://dashscope.aliyuncs.com/compatible-mode/v1",
            )
        else:
            # Use OpenAI-compatible API
            self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
            self.base_url = base_url or os.environ.get("OPENAI_BASE_URL", None)

        self.model = model or os.environ.get("OPENAI_MODEL", "Moonshot-Kimi-K2-Instruct")
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.rate_limit_delay = rate_limit_delay
        self.rpm = rpm
        self.tpm = tpm
        self.max_output_tokens = max_output_tokens
        self.use_responses = use_responses
        self.reasoning_effort = reasoning_effort
        self.reasoning_max_tokens = reasoning_max_tokens
        self.extra_body = extra_body or {}

        if not self.api_key:
            raise ValueError(
                "API key required (set DASHSCOPE_API_KEY, OPENAI_API_KEY, or pass api_key)"
            )

        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
        )
        self.rate_limiter = RateLimiter(rpm=self.rpm, tpm=self.tpm)

    def _should_use_responses(self) -> bool:
        if self.use_responses is not None:
            return self.use_responses
        return _is_reasoning_model(self.model)

    def _extract_response_text(self, response: Any) -> str:
        if hasattr(response, "output_text") and response.output_text:
            return str(response.output_text).strip()
        output = getattr(response, "output", None)
        if output:
            parts = []
            for item in output:
                if getattr(item, "type", None) == "message":
                    for c in getattr(item, "content", []) or []:
                        if getattr(c, "type", None) == "output_text":
                            parts.append(getattr(c, "text", ""))
            if parts:
                return "".join(parts).strip()
        raise ValueError("Failed to extract response text")

    def call(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = 0.3,
        response_format: Optional[Dict[str, str]] = None,
        max_output_tokens: Optional[int] = None,
    ) -> str:
        """
        Call LLM with retry logic.

        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            temperature: Sampling temperature
            response_format: Optional response format (e.g., {"type": "json_object"})

        Returns:
            Response text
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs = {
            "model": self.model,
            "messages": messages,
        }
        if response_format:
            kwargs["response_format"] = response_format
        if temperature is not None:
            kwargs["temperature"] = temperature

        use_responses = self._should_use_responses()
        estimated_tokens = _estimate_tokens(prompt)
        if system_prompt:
            estimated_tokens += _estimate_tokens(system_prompt)
        expected_output = max_output_tokens or self.max_output_tokens or 0
        total_tokens = estimated_tokens + expected_output

        def build_response_kwargs() -> Dict[str, Any]:
            resp_kwargs: Dict[str, Any] = {
                "model": self.model,
                "input": messages,
            }
            if response_format:
                resp_kwargs["response_format"] = response_format
            if temperature is not None:
                resp_kwargs["temperature"] = temperature
            if max_output_tokens or self.max_output_tokens:
                resp_kwargs["max_output_tokens"] = max_output_tokens or self.max_output_tokens
            reasoning: Dict[str, Any] = {}
            if self.reasoning_effort:
                reasoning["effort"] = self.reasoning_effort
            if self.reasoning_max_tokens:
                reasoning["max_output_tokens"] = self.reasoning_max_tokens
            if reasoning:
                resp_kwargs["reasoning"] = reasoning
            extra_body: Dict[str, Any] = {}
            if "deepseek" in self.model.lower():
                extra_body["enable_thinking"] = False
            extra_body.update(self.extra_body)
            if extra_body:
                resp_kwargs["extra_body"] = extra_body
            return resp_kwargs

        for attempt in range(self.max_retries):
            try:
                time.sleep(self.rate_limit_delay)  # Legacy per-call delay
                self.rate_limiter.throttle(total_tokens)
                if use_responses:
                    response = self.client.responses.create(**build_response_kwargs())
                    return self._extract_response_text(response)
                if max_output_tokens or self.max_output_tokens:
                    kwargs["max_tokens"] = max_output_tokens or self.max_output_tokens
                # Add extra_body for OpenAI-compatible endpoints (e.g., disable thinking)
                if "deepseek" in self.model.lower():
                    kwargs["extra_body"] = {"enable_thinking": False}
                if self.extra_body:
                    kwargs.setdefault("extra_body", {})
                    kwargs["extra_body"].update(self.extra_body)
                response = self.client.chat.completions.create(**kwargs)
                return response.choices[0].message.content.strip()
            except Exception as e:
                if attempt == self.max_retries - 1:
                    raise
                wait_time = self.retry_delay * (2 ** attempt)
                print(f"  Retry {attempt + 1}/{self.max_retries} after {wait_time}s: {e}")
                time.sleep(wait_time)

        raise RuntimeError("Max retries exceeded")

    def call_json(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
    ) -> Dict[str, Any]:
        """
        Call LLM and parse JSON response.

        Returns:
            Parsed JSON dict
        """
        response = self.call(
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            response_format={"type": "json_object"},
        )

        # Try to extract JSON from markdown code blocks
        if "```" in response:
            parts = response.split("```")
            for part in parts:
                if "json" in part.lower() or part.strip().startswith("{"):
                    response = part.strip()
                    if response.startswith("json"):
                        response = response[4:].strip()
                    break

        try:
            return json.loads(response)
        except json.JSONDecodeError as e:
            raise ValueError(f"Failed to parse JSON response: {e}\nResponse: {response}")
