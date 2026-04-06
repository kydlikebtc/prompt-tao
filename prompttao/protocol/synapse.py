# The MIT License (MIT)
# Copyright © 2024 PromptPort
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.

"""
PromptPort Subnet Protocol
==========================
Defines the Synapse (request/response) structure used for communication
between Validators and Miners on the PromptPort subnet.

The Validator sends a PromptTest synapse containing random test inputs.
The Miner fills in the `output` field and returns it.

The raw Prompt text is NEVER transmitted — the Miner only exposes its
inference capability as a black-box service.
"""

import typing
from typing import Dict, Any, Optional
import bittensor as bt


class PromptTest(bt.Synapse):
    """
    Validator → Miner request synapse.

    The Validator generates random inputs matching the Miner's declared
    input schema and sends them here. The Miner runs inference internally
    (using the hidden Prompt template) and fills `output`.

    Attributes:
        test_inputs:  Dict of random input values (e.g. {"topic": "coffee"}).
        output:       Dict of generated output values, filled by the Miner.
        latency_ms:   Self-reported inference latency in milliseconds.
    """

    # Required: filled by Validator before sending
    test_inputs: Dict[str, Any] = {}

    # Optional: filled by Miner in the response
    output: Optional[Dict[str, Any]] = None
    latency_ms: Optional[int] = None

    def deserialize(self) -> Optional[Dict[str, Any]]:
        """Return the Miner's output dict."""
        return self.output
