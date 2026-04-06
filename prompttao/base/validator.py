# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Base Validator class for PromptPort subnet.
"""

import copy
import time
import threading
from abc import abstractmethod
from typing import List

import bittensor as bt
import numpy as np

from prompttao.base.neuron import BaseNeuron
from prompttao.utils.config import add_validator_args


class BaseValidatorNeuron(BaseNeuron):
    """
    Base class for PromptPort Validator neurons.
    Manages score tracking, EMA updates, and weight submission.
    """

    neuron_type: str = "ValidatorNeuron"

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        add_validator_args(cls, parser)

    def __init__(self, config=None):
        super().__init__(config=config)

        # Dendrite — used to query Miners
        self.dendrite = bt.dendrite(wallet=self.wallet)
        bt.logging.info(f"Dendrite: {self.dendrite}")

        # EMA score array, one entry per metagraph slot
        self.scores = np.zeros(self.metagraph.n, dtype=np.float32)
        self.hotkeys = copy.deepcopy(self.metagraph.hotkeys)

        # Threading
        self.should_exit: bool = False
        self.is_running: bool = False
        self.thread: threading.Thread = None
        self.lock = threading.Lock()

    @abstractmethod
    async def forward(self):
        """
        Validator forward pass.
        Must query Miners, score responses, and call self.update_scores().
        """
        ...

    def run(self):
        """Main blocking run loop."""
        if not self.subtensor.is_hotkey_registered(
            netuid=self.config.netuid,
            hotkey_ss58=self.wallet.hotkey.ss58_address,
        ):
            bt.logging.error(
                f"Wallet {self.wallet} is not registered on netuid {self.config.netuid}."
            )
            raise SystemExit(1)

        bt.logging.info(f"Validator starting | uid={self.uid}")
        self.should_exit = False

        # Serve a lightweight Axon so peers can discover us
        if not self.config.neuron.axon_off:
            self.axon = bt.axon(wallet=self.wallet, config=self.config)
            self.axon.serve(netuid=self.config.netuid, subtensor=self.subtensor)
            self.axon.start()

        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            while not self.should_exit:
                loop.run_until_complete(self.forward())
                self.sync()
                self.step += 1
        except KeyboardInterrupt:
            bt.logging.info("Validator interrupted by keyboard.")
        finally:
            loop.close()

    def run_in_background_thread(self):
        if not self.is_running:
            self.should_exit = False
            self.thread = threading.Thread(target=self.run, daemon=True)
            self.thread.start()
            self.is_running = True

    def stop_run_thread(self):
        if self.is_running:
            self.should_exit = True
            self.thread.join(timeout=5)
            self.is_running = False

    def __enter__(self):
        self.run_in_background_thread()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop_run_thread()

    # ── Score Management ──────────────────────────────────────────────────

    def update_scores(self, rewards: np.ndarray, uids: List[int]):
        """
        Update EMA scores for the given UIDs based on rewards.

        Args:
            rewards: Array of reward values (same length as uids).
            uids:    List of miner UIDs that were queried.
        """
        if np.isnan(rewards).any():
            bt.logging.warning(f"NaN in rewards: {rewards}")
            rewards = np.nan_to_num(rewards, nan=0)

        rewards = np.asarray(rewards, dtype=np.float32)
        uids_array = np.asarray(uids)

        if rewards.size == 0 or uids_array.size == 0:
            return

        if rewards.size != uids_array.size:
            raise ValueError(
                f"Shape mismatch: rewards {rewards.shape} vs uids {uids_array.shape}"
            )

        scattered = np.zeros_like(self.scores)
        scattered[uids_array] = rewards

        alpha = self.config.neuron.moving_average_alpha
        self.scores = alpha * scattered + (1 - alpha) * self.scores
        bt.logging.debug(f"Updated scores (EMA): {self.scores}")

    def set_weights(self):
        """Normalize scores and submit weights to the chain."""
        from bittensor.utils.weight_utils import (
            process_weights_for_netuid,
            convert_weights_and_uids_for_emit,
        )

        raw_weights = self.scores / (self.scores.sum() + 1e-8)
        bt.logging.debug(f"Raw weights: {raw_weights}")

        processed_uids, processed_weights = process_weights_for_netuid(
            uids=self.metagraph.uids,
            weights=raw_weights,
            netuid=self.config.netuid,
            subtensor=self.subtensor,
            metagraph=self.metagraph,
        )

        uint_uids, uint_weights = convert_weights_and_uids_for_emit(
            uids=processed_uids, weights=processed_weights
        )

        result, msg = self.subtensor.set_weights(
            wallet=self.wallet,
            netuid=self.config.netuid,
            uids=uint_uids,
            weights=uint_weights,
            wait_for_finalization=False,
            wait_for_inclusion=False,
            version_key=self.spec_version,
        )
        if result:
            bt.logging.info("set_weights on chain successfully!")
        else:
            bt.logging.error(f"set_weights failed: {msg}")

    def resync_metagraph(self):
        """Resync metagraph and reset scores for replaced hotkeys."""
        bt.logging.info("Resyncing metagraph...")
        previous_metagraph = copy.deepcopy(self.metagraph)
        self.metagraph.sync(subtensor=self.subtensor)

        if previous_metagraph.axons == self.metagraph.axons:
            return

        bt.logging.info("Metagraph updated — resetting scores for changed hotkeys.")
        overlap = min(len(self.hotkeys), len(self.metagraph.hotkeys))
        for uid in range(overlap):
            if self.hotkeys[uid] != self.metagraph.hotkeys[uid]:
                self.scores[uid] = 0.0

        if len(self.scores) != int(self.metagraph.n):
            new_scores = np.zeros(self.metagraph.n, dtype=self.scores.dtype)
            copy_len = min(len(self.scores), int(self.metagraph.n))
            new_scores[:copy_len] = self.scores[:copy_len]
            self.scores = new_scores

        self.hotkeys = copy.deepcopy(self.metagraph.hotkeys)

    def save_state(self):
        bt.logging.info("Saving validator state.")
        np.savez(
            self.config.neuron.full_path + "/state.npz",
            step=self.step,
            scores=self.scores,
            hotkeys=self.hotkeys,
        )

    def load_state(self):
        import os
        state_path = self.config.neuron.full_path + "/state.npz"
        if not os.path.exists(state_path):
            bt.logging.info("No saved state found, starting fresh.")
            return
        bt.logging.info("Loading validator state.")
        state = np.load(state_path, allow_pickle=True)
        self.step = int(state["step"])
        self.scores = state["scores"]
        self.hotkeys = list(state["hotkeys"])
