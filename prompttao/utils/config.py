# The MIT License (MIT)
# Copyright © 2024 PromptPort

import argparse
import os
import bittensor as bt


def check_config(cls, config: "bt.Config"):
    """Validate config and create required directories."""
    bt.logging.check_config(config)
    full_path = os.path.expanduser(
        "{}/{}/{}/{}".format(
            config.logging.logging_dir,
            config.wallet.name,
            config.wallet.hotkey,
            config.neuron.name,
        )
    )
    config.neuron.full_path = full_path
    os.makedirs(full_path, exist_ok=True)


def add_args(cls, parser: argparse.ArgumentParser):
    """Add shared neuron arguments."""
    parser.add_argument("--netuid", type=int, default=1, help="Subnet netuid")
    parser.add_argument(
        "--neuron.device",
        type=str,
        default="cpu",
        help="Device to run on (cpu / cuda:N).",
    )
    parser.add_argument(
        "--neuron.epoch_length",
        type=int,
        default=100,
        help="Epoch length in blocks (~12s each). Controls how often weights are set.",
    )
    parser.add_argument(
        "--neuron.events_retention_size",
        type=str,
        default=str(2 * 1024 * 1024 * 1024),
        help="Events log retention size in bytes.",
    )
    parser.add_argument(
        "--neuron.dont_save_events",
        action="store_true",
        default=False,
        help="Disable saving events to log file.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        default=False,
        help="Run in mock mode (no real chain connection).",
    )


def add_miner_args(cls, parser: argparse.ArgumentParser):
    """Add Miner-specific arguments."""
    parser.add_argument(
        "--neuron.name",
        type=str,
        default="miner",
        help="Neuron name used for logging directory.",
    )
    parser.add_argument(
        "--blacklist.force_validator_permit",
        action="store_true",
        default=False,
        help="Only accept requests from Validators with a permit.",
    )
    parser.add_argument(
        "--blacklist.allow_non_registered",
        action="store_true",
        default=False,
        help="Accept requests from non-registered hotkeys (dangerous).",
    )
    # PromptPort-specific
    parser.add_argument(
        "--miner.host_manager_url",
        type=str,
        default=os.getenv("MINER_HOST_MANAGER_URL", "http://localhost:8090"),
        help="URL of the Miner Host Manager service.",
    )
    parser.add_argument(
        "--miner.inference_timeout",
        type=float,
        default=30.0,
        help="Timeout (seconds) for inference calls to the Host Manager.",
    )


def add_validator_args(cls, parser: argparse.ArgumentParser):
    """Add Validator-specific arguments."""
    parser.add_argument(
        "--neuron.name",
        type=str,
        default="validator",
        help="Neuron name used for logging directory.",
    )
    parser.add_argument(
        "--neuron.timeout",
        type=float,
        default=30.0,
        help="Timeout (seconds) for each dendrite forward call.",
    )
    parser.add_argument(
        "--neuron.num_concurrent_forwards",
        type=int,
        default=4,
        help="Number of concurrent forward calls.",
    )
    parser.add_argument(
        "--neuron.sample_size",
        type=int,
        default=32,
        help="Number of miners to query per step.",
    )
    parser.add_argument(
        "--neuron.disable_set_weights",
        action="store_true",
        default=False,
        help="Disable on-chain weight submission.",
    )
    parser.add_argument(
        "--neuron.moving_average_alpha",
        type=float,
        default=0.1,
        help="EMA alpha for score updates.",
    )
    parser.add_argument(
        "--neuron.axon_off",
        action="store_true",
        default=False,
        help="Do not serve an Axon.",
    )
    parser.add_argument(
        "--neuron.vpermit_tao_limit",
        type=int,
        default=4096,
        help="Max TAO stake to query a validator with a permit.",
    )
    # PromptPort-specific
    parser.add_argument(
        "--validator.oracle_url",
        type=str,
        default=os.getenv("ORACLE_URL", "http://localhost:8092"),
        help="URL of the PromptPort Oracle API.",
    )
    parser.add_argument(
        "--validator.oracle_public_key",
        type=str,
        default=os.getenv("ORACLE_PUBLIC_KEY", ""),
        help="Ed25519 public key (hex) for Oracle signature verification.",
    )
    parser.add_argument(
        "--validator.oracle_timeout",
        type=float,
        default=10.0,
        help="Timeout (seconds) for Oracle API calls.",
    )
    parser.add_argument(
        "--validator.weight_liveness",
        type=float,
        default=0.2,
        help="Weight for Liveness score in composite scoring.",
    )
    parser.add_argument(
        "--validator.weight_format",
        type=float,
        default=0.2,
        help="Weight for Format score in composite scoring.",
    )
    parser.add_argument(
        "--validator.weight_oracle",
        type=float,
        default=0.6,
        help="Weight for Oracle score in composite scoring.",
    )


def config(cls):
    """Build and return the bt.Config object for this neuron class."""
    parser = argparse.ArgumentParser()
    bt.wallet.add_args(parser)
    bt.subtensor.add_args(parser)
    bt.logging.add_args(parser)
    bt.axon.add_args(parser)
    cls.add_args(parser)
    return bt.config(parser)
