#!/usr/bin/env python3
# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
PromptPort Subnet — Miner Neuron
=================================
Run with:
    python neurons/miner.py \
        --netuid <NETUID> \
        --wallet.name <WALLET_NAME> \
        --wallet.hotkey <HOTKEY_NAME> \
        --subtensor.network finney \
        --miner.host_manager_url http://localhost:8090 \
        --logging.debug
"""

import time
from typing import Tuple

import bittensor as bt

import prompttao
from prompttao.base.miner import BaseMinerNeuron
from prompttao.miner.inference import InferenceClient
from prompttao.protocol import PromptTest


class Miner(BaseMinerNeuron):
    """
    PromptPort Miner neuron.

    Receives PromptTest synapses from Validators, delegates inference to the
    Miner Host Manager (which holds the encrypted Prompt), and returns the
    generated output — without ever exposing the raw Prompt text.
    """

    def __init__(self, config=None):
        super().__init__(config=config)

        # Inference client — talks to the Miner Host Manager
        self.inference_client = InferenceClient(
            host_manager_url=self.config.miner.host_manager_url,
            timeout=self.config.miner.inference_timeout,
        )

        # Attach handlers to the axon
        self.axon.attach(
            forward_fn=self.forward,
            blacklist_fn=self.blacklist,
            priority_fn=self.priority,
        )
        bt.logging.info(f"Axon handlers attached: {self.axon}")

    async def forward(self, synapse: PromptTest) -> PromptTest:
        """
        Handle an incoming PromptTest synapse from a Validator.

        Steps:
          1. Extract test_inputs from the synapse.
          2. Call the Miner Host Manager for inference.
          3. Fill synapse.output and synapse.latency_ms.
          4. Return the filled synapse.
        """
        bt.logging.info(
            f"Received PromptTest | validator={synapse.dendrite.hotkey} | "
            f"inputs={synapse.test_inputs}"
        )

        output, latency_ms = self.inference_client.infer(
            miner_hotkey=self.wallet.hotkey.ss58_address,
            test_inputs=synapse.test_inputs,
        )

        if output is not None:
            synapse.output = output
            synapse.latency_ms = latency_ms
            bt.logging.info(
                f"Inference success | latency={latency_ms}ms | output_keys={list(output.keys())}"
            )
        else:
            bt.logging.warning(
                f"Inference failed | latency={latency_ms}ms — returning empty output"
            )
            synapse.output = {}
            synapse.latency_ms = latency_ms

        return synapse

    async def blacklist(self, synapse: PromptTest) -> Tuple[bool, str]:
        """
        Reject requests from:
          - Unknown hotkeys (not in metagraph)
          - Non-validators (if force_validator_permit is set)
        """
        if synapse.dendrite is None or synapse.dendrite.hotkey is None:
            return True, "Missing dendrite or hotkey"

        hotkey = synapse.dendrite.hotkey

        # Check registration
        if hotkey not in self.metagraph.hotkeys:
            if not self.config.blacklist.allow_non_registered:
                bt.logging.trace(f"Blacklisting unregistered hotkey: {hotkey}")
                return True, "Unrecognized hotkey"

        # Check validator permit
        if self.config.blacklist.force_validator_permit:
            try:
                uid = self.metagraph.hotkeys.index(hotkey)
                if not self.metagraph.validator_permit[uid]:
                    bt.logging.warning(f"Blacklisting non-validator: {hotkey}")
                    return True, "Non-validator hotkey"
            except ValueError:
                return True, "Hotkey not in metagraph"

        bt.logging.trace(f"Allowing hotkey: {hotkey}")
        return False, "Hotkey recognized"

    async def priority(self, synapse: PromptTest) -> float:
        """
        Priority = caller's stake in the metagraph.
        Higher stake → processed first.
        """
        if synapse.dendrite is None or synapse.dendrite.hotkey is None:
            return 0.0
        try:
            uid = self.metagraph.hotkeys.index(synapse.dendrite.hotkey)
            return float(self.metagraph.S[uid])
        except ValueError:
            return 0.0


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    with Miner() as miner:
        while True:
            bt.logging.info(f"Miner running | step={miner.step} | uid={miner.uid}")
            time.sleep(30)
