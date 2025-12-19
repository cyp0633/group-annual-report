#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
OpenAI-compatible LLM client with retry and rate limiting.
"""

import json
import os
import time
from typing import Any, Dict, Optional

from openai import OpenAI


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

        if not self.api_key:
            raise ValueError(
                "API key required (set DASHSCOPE_API_KEY, OPENAI_API_KEY, or pass api_key)"
            )

        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
        )

    def call(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        response_format: Optional[Dict[str, str]] = None,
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
            "temperature": temperature,
        }
        if response_format:
            kwargs["response_format"] = response_format

        for attempt in range(self.max_retries):
            try:
                time.sleep(self.rate_limit_delay)  # Rate limiting
                # Add extra_body for DeepSeek models (disable thinking for faster response)
                if "deepseek" in self.model.lower():
                    kwargs["extra_body"] = {"enable_thinking": False}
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
