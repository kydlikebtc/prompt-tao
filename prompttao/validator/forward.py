# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Validator forward pass for PromptPort subnet.

Each step:
  1. Sample a random set of Miner UIDs.
  2. Build random test inputs.
  3. Query Miners via dendrite (sends PromptTest synapse).
  4. Fetch Oracle scores from PromptPort API.
  5. Compute composite rewards.
  6. Update EMA scores.
"""

import random
import time
from typing import Dict, List

import bittensor as bt
import numpy as np

from prompttao.protocol import PromptTest
from prompttao.utils.uids import get_random_uids
from prompttao.validator.reward import get_rewards, fetch_oracle_scores


# ── Test Input Generator ──────────────────────────────────────────────────────

_TOPICS = [
    "coffee", "technology", "travel", "fitness", "cooking",
    "finance", "fashion", "health", "education", "gaming",
]
_TONES = ["professional", "casual", "enthusiastic", "formal", "friendly"]
_LENGTHS = ["short", "medium", "long"]


def build_test_inputs() -> Dict:
    """Generate random but plausible test inputs for a Miner."""
    return {
        "topic": random.choice(_TOPICS),
        "tone": random.choice(_TONES),
        "length": random.choice(_LENGTHS),
        "seed": random.randint(0, 99999),
    }


# ── Forward Pass ──────────────────────────────────────────────────────────────

async def forward(self):
    """
    Main Validator forward pass.
    Called once per epoch step from the Validator run loop.
    """
    # 1. Sample Miner UIDs
    miner_uids = get_random_uids(self, k=self.config.neuron.sample_size)
    if len(miner_uids) == 0:
        bt.logging.warning("No available miners to query.")
        return

    bt.logging.info(f"Querying {len(miner_uids)} miners: {miner_uids.tolist()}")

    # 2. Build synapse with random test inputs
    synapse = PromptTest(test_inputs=build_test_inputs())

    # 3. Query Miners via dendrite
    t0 = time.monotonic()
    responses = await self.dendrite(
        axons=[self.metagraph.axons[uid] for uid in miner_uids],
        synapse=synapse,
        timeout=self.config.neuron.timeout,
        deserialize=False,  # We need the full synapse object for scoring
    )
    total_elapsed = time.monotonic() - t0

    # Extract per-Miner process times from dendrite metadata
    process_times = []
    for resp in responses:
        try:
            pt = float(resp.dendrite.process_time or total_elapsed)
        except Exception:
            pt = total_elapsed
        process_times.append(pt)

    bt.logging.info(
        f"Received {len(responses)} responses in {total_elapsed:.2f}s"
    )

    # 4. Fetch Oracle scores
    oracle_scores = fetch_oracle_scores(
        oracle_url=self.config.validator.oracle_url,
        oracle_public_key=getattr(self.config.validator, "oracle_public_key", ""),
        timeout=self.config.validator.oracle_timeout,
    )

    # 5. Compute composite rewards
    rewards = get_rewards(
        self,
        responses=responses,
        miner_uids=miner_uids.tolist(),
        process_times=process_times,
        oracle_scores=oracle_scores,
    )

    bt.logging.info(f"Rewards: {rewards}")

    # 6. Update EMA scores
    self.update_scores(rewards, miner_uids)
