#!/usr/bin/env python3
# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
PromptPort Subnet — Validator Neuron
======================================
Run with:
    python neurons/validator.py \
        --netuid <NETUID> \
        --wallet.name <WALLET_NAME> \
        --wallet.hotkey <HOTKEY_NAME> \
        --subtensor.network finney \
        --validator.oracle_url http://localhost:8092 \
        --logging.debug
"""

import time

import bittensor as bt

import prompttao
from prompttao.base.validator import BaseValidatorNeuron
from prompttao.validator import forward


class Validator(BaseValidatorNeuron):
    """
    PromptPort Validator neuron.

    Each forward pass:
      1. Samples random Miners from the metagraph.
      2. Sends PromptTest synapses to probe format compliance and liveness.
      3. Fetches Oracle scores from the PromptPort platform API.
      4. Computes composite rewards and updates EMA scores.
      5. Periodically submits weights to the chain.
    """

    def __init__(self, config=None):
        super().__init__(config=config)
        bt.logging.info("Loading validator state (if any)...")
        self.load_state()

    async def forward(self):
        """Delegate to the forward module."""
        return await forward(self)


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    with Validator() as validator:
        while True:
            bt.logging.info(
                f"Validator running | step={validator.step} | uid={validator.uid}"
            )
            time.sleep(30)
