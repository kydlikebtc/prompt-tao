# The MIT License (MIT)
# Copyright © 2024 PromptPort

import random
from typing import List
import numpy as np
import bittensor as bt


def get_random_uids(self, k: int, exclude: List[int] = None) -> np.ndarray:
    """
    Return k random UIDs from the metagraph, excluding the validator's own UID
    and any UIDs in the `exclude` list.

    Args:
        self: Neuron instance (must have .metagraph and .uid).
        k:    Number of UIDs to sample.
        exclude: Additional UIDs to exclude.

    Returns:
        np.ndarray of sampled UIDs.
    """
    candidate_uids = []
    avail_uids = []

    for uid in range(self.metagraph.n.item()):
        uid_is_available = self.metagraph.axons[uid].is_serving
        uid_is_not_excluded = exclude is None or uid not in exclude

        if uid_is_available:
            avail_uids.append(uid)
            if uid_is_not_excluded and uid != self.uid:
                candidate_uids.append(uid)

    # If not enough candidates, fall back to all available (excluding self)
    if len(candidate_uids) < k:
        new_avail = [uid for uid in avail_uids if uid != self.uid]
        candidate_uids = new_avail

    k = min(k, len(candidate_uids))
    uids = np.array(random.sample(candidate_uids, k))
    return uids
