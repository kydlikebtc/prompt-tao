# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
LLM Client for the Miner Host Manager.

Supports OpenAI-compatible APIs (OpenAI, Azure OpenAI, local Ollama, etc.).
"""

import os
import time
from typing import Optional, Tuple

import logging

logger = logging.getLogger(__name__)


class LLMClient:
    """
    Thin wrapper around the OpenAI Python SDK for LLM inference.
    Falls back to a mock response if no API key is configured.
    """

    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self._client = None

        if self.api_key:
            try:
                from openai import OpenAI
                self._client = OpenAI(api_key=self.api_key)
                logger.info("LLMClient: OpenAI client initialized.")
            except ImportError:
                logger.warning(
                    "openai package not installed. Run: pip install openai"
                )
        else:
            logger.warning(
                "OPENAI_API_KEY not set — LLMClient will return mock responses."
            )

    def complete(
        self,
        prompt: str,
        model: str = "gpt-4o-mini",
        max_tokens: int = 512,
        temperature: float = 0.7,
    ) -> Tuple[Optional[str], bool]:
        """
        Run a completion for the given prompt.

        Returns:
            (output_text, success)
        """
        if self._client is None:
            # Mock response for development/testing
            return self._mock_response(prompt), True

        try:
            response = self._client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                temperature=temperature,
            )
            text = response.choices[0].message.content
            return text, True
        except Exception as e:
            logger.error(f"LLM completion failed: {e}")
            return None, False

    def _mock_response(self, prompt: str) -> str:
        """Return a deterministic mock response for testing."""
        return (
            f"[MOCK RESPONSE] This is a test output for the prompt: "
            f"'{prompt[:80]}...' — Generated at {int(time.time())}"
        )
