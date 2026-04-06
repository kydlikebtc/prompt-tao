# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Base Neuron class for PromptPort subnet.
Closely mirrors the official bittensor-subnet-template BaseNeuron.
"""

import copy
import typing
from abc import ABC, abstractmethod

import bittensor as bt
import numpy as np

from prompttao.utils.config import check_config, add_args, config as build_config

# Subnet spec version — bump this when the protocol changes
spec_version: int = 100


def ttl_get_block(self) -> int:
    """Cached block number (refreshed every 12 seconds)."""
    return self.subtensor.get_current_block()


class BaseNeuron(ABC):
    """
    Base class for PromptPort Miner and Validator neurons.
    Handles wallet, subtensor, metagraph setup and basic sync logic.
    """

    neuron_type: str = "BaseNeuron"
    spec_version: int = spec_version

    @classmethod
    def check_config(cls, config: "bt.Config"):
        check_config(cls, config)

    @classmethod
    def add_args(cls, parser):
        add_args(cls, parser)

    @classmethod
    def config(cls):
        return build_config(cls)

    subtensor: "bt.subtensor"
    wallet: "bt.wallet"
    metagraph: "bt.metagraph"

    @property
    def block(self):
        return ttl_get_block(self)

    def __init__(self, config=None):
        base_config = copy.deepcopy(config or BaseNeuron.config())
        self.config = self.config()
        self.config.merge(base_config)
        self.check_config(self.config)

        # Logging
        bt.logging.set_config(config=self.config.logging)
        self.device = self.config.neuron.device
        bt.logging.info(self.config)

        bt.logging.info("Setting up Bittensor objects.")

        if self.config.mock:
            self.wallet = bt.MockWallet(config=self.config)
            self.subtensor = bt.MockSubtensor(
                self.config.netuid, wallet=self.wallet
            )
            self.metagraph = bt.metagraph(
                netuid=self.config.netuid, network="mock", sync=False
            )
        else:
            self.wallet = bt.wallet(config=self.config)
            self.subtensor = bt.subtensor(config=self.config)
            self.metagraph = self.subtensor.metagraph(self.config.netuid)

        bt.logging.info(f"Wallet: {self.wallet}")
        bt.logging.info(f"Subtensor: {self.subtensor}")
        bt.logging.info(f"Metagraph: {self.metagraph}")

        self.check_registered()

        self.uid = self.metagraph.hotkeys.index(
            self.wallet.hotkey.ss58_address
        )
        bt.logging.info(
            f"Running neuron on subnet {self.config.netuid} | "
            f"uid={self.uid} | network={self.subtensor.chain_endpoint}"
        )
        self.step = 0

    @abstractmethod
    async def forward(self, synapse: bt.Synapse) -> bt.Synapse:
        ...

    @abstractmethod
    def run(self):
        ...

    def sync(self):
        """Sync metagraph and optionally set weights."""
        self.check_registered()
        if self.should_sync_metagraph():
            self.resync_metagraph()
        if self.should_set_weights():
            self.set_weights()
        self.save_state()

    def check_registered(self):
        if not self.subtensor.is_hotkey_registered(
            netuid=self.config.netuid,
            hotkey_ss58=self.wallet.hotkey.ss58_address,
        ):
            bt.logging.error(
                f"Wallet {self.wallet} is not registered on netuid {self.config.netuid}. "
                "Run: btcli subnets register"
            )
            raise SystemExit(1)

    def should_sync_metagraph(self) -> bool:
        return (
            self.block - self.metagraph.last_update[self.uid]
        ) > self.config.neuron.epoch_length

    def should_set_weights(self) -> bool:
        if self.step == 0:
            return False
        if self.config.neuron.disable_set_weights:
            return False
        return (
            (self.block - self.metagraph.last_update[self.uid])
            > self.config.neuron.epoch_length
            and self.neuron_type != "MinerNeuron"
        )

    def save_state(self):
        bt.logging.trace("save_state() not implemented.")

    def load_state(self):
        bt.logging.trace("load_state() not implemented.")
