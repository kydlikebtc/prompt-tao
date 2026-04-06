# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Inference proxy for the PromptPort Miner node.

The Miner itself does NOT hold the raw Prompt text.
All inference is delegated to the Miner Host Manager service,
which stores the encrypted Prompt and calls the LLM.

This design ensures:
  - Validators can never see the raw Prompt (black-box protection).
  - The Miner node is lightweight and stateless.
"""

import time
from typing import Any, Dict, Optional, Tuple

import bittensor as bt
import requests


class InferenceClient:
    """
    HTTP client for the Miner Host Manager inference endpoint.
    """

    def __init__(self, host_manager_url: str, timeout: float = 30.0):
        self.base_url = host_manager_url.rstrip("/")
        self.timeout = timeout

    def infer(
        self,
        miner_hotkey: str,
        test_inputs: Dict[str, Any],
    ) -> Tuple[Optional[Dict[str, Any]], int]:
        """
        Send test inputs to the Host Manager and return (output_dict, latency_ms).

        Returns:
            (output, latency_ms) on success.
            (None, latency_ms) on failure.
        """
        url = f"{self.base_url}/internal/infer"
        payload = {
            "miner_hotkey": miner_hotkey,
            "test_inputs": test_inputs,
        }
        t0 = time.monotonic()
        try:
            resp = requests.post(url, json=payload, timeout=self.timeout)
            latency_ms = int((time.monotonic() - t0) * 1000)
            if resp.status_code == 200:
                data = resp.json()
                return data.get("output"), latency_ms
            else:
                bt.logging.warning(
                    f"Host Manager returned HTTP {resp.status_code}: {resp.text[:200]}"
                )
                return None, latency_ms
        except requests.exceptions.Timeout:
            latency_ms = int((time.monotonic() - t0) * 1000)
            bt.logging.warning(f"Host Manager timeout after {latency_ms}ms")
            return None, latency_ms
        except Exception as e:
            latency_ms = int((time.monotonic() - t0) * 1000)
            bt.logging.error(f"Host Manager request error: {e}")
            return None, latency_ms
