# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Base Miner class for PromptPort subnet.
"""

import time
import threading
from abc import abstractmethod
from typing import Tuple

import bittensor as bt

from prompttao.base.neuron import BaseNeuron
from prompttao.utils.config import add_miner_args


class BaseMinerNeuron(BaseNeuron):
    """
    Base class for PromptPort Miner neurons.
    Serves an Axon and handles incoming Validator requests.
    """

    neuron_type: str = "MinerNeuron"

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        add_miner_args(cls, parser)

    def __init__(self, config=None):
        super().__init__(config=config)

        # Axon — the Miner's network-facing server
        self.axon = bt.axon(wallet=self.wallet, config=self.config)
        bt.logging.info(f"Axon: {self.axon}")

        # Internal state
        self.should_exit: bool = False
        self.is_running: bool = False
        self.thread: threading.Thread = None
        self.lock = threading.Lock()

    @abstractmethod
    async def forward(self, synapse: bt.Synapse) -> bt.Synapse:
        """Process an incoming synapse and return the filled response."""
        ...

    @abstractmethod
    async def blacklist(self, synapse: bt.Synapse) -> Tuple[bool, str]:
        """Return (should_blacklist, reason)."""
        ...

    @abstractmethod
    async def priority(self, synapse: bt.Synapse) -> float:
        """Return priority score for this request."""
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

        bt.logging.info(
            f"Serving Axon on network={self.config.subtensor.chain_endpoint} | "
            f"netuid={self.config.netuid}"
        )
        self.axon.serve(netuid=self.config.netuid, subtensor=self.subtensor)
        self.axon.start()

        bt.logging.info(f"Miner starting | uid={self.uid}")
        self.should_exit = False

        while not self.should_exit:
            # Periodically sync metagraph
            if self.should_sync_metagraph():
                self.resync_metagraph()
            self.step += 1
            time.sleep(12)  # one block

    def run_in_background_thread(self):
        """Start the miner in a background daemon thread."""
        if not self.is_running:
            bt.logging.debug("Starting miner in background thread.")
            self.should_exit = False
            self.thread = threading.Thread(target=self.run, daemon=True)
            self.thread.start()
            self.is_running = True

    def stop_run_thread(self):
        """Signal the background thread to stop."""
        if self.is_running:
            bt.logging.debug("Stopping miner background thread.")
            self.should_exit = True
            self.thread.join(timeout=5)
            self.is_running = False

    def __enter__(self):
        self.run_in_background_thread()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop_run_thread()

    def resync_metagraph(self):
        bt.logging.info("Resyncing metagraph...")
        self.metagraph.sync(subtensor=self.subtensor)
