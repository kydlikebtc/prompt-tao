# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Reward / scoring functions for the PromptPort Validator.

Composite Score Formula:
    S_i = W_liveness * L_i + W_format * F_i + W_oracle * O_i

Where:
    L_i  = Liveness score  (response time penalty)
    F_i  = Format score    (structural validity of the response)
    O_i  = Oracle score    (real market data from PromptPort platform)
"""

import time
from typing import Any, Dict, List, Optional, Tuple

import bittensor as bt
import numpy as np

from prompttao.protocol import PromptTest
from prompttao.utils.misc import verify_oracle_signature, http_get_json, normalize_scores


# ── Liveness Score ────────────────────────────────────────────────────────────

def compute_liveness_score(
    response: Optional[PromptTest],
    process_time: float,
    max_response_time: float = 10.0,
) -> float:
    """
    Score based on whether the Miner responded and how fast.

    Args:
        response:          The PromptTest synapse returned by the Miner.
        process_time:      Elapsed seconds for the dendrite call.
        max_response_time: Ceiling beyond which score is 0.

    Returns:
        float in [0, 1].
    """
    if response is None or response.output is None:
        return 0.0
    # Linear penalty: score = 1 - (t / T_max), clamped to [0, 1]
    score = max(0.0, 1.0 - process_time / max_response_time)
    return round(score, 4)


# ── Format Score ──────────────────────────────────────────────────────────────

def compute_format_score(response: Optional[PromptTest]) -> float:
    """
    Score based on whether the Miner's output is structurally valid.

    Rules:
      - output must be a non-empty dict
      - at least one value must be a non-empty string

    Returns:
        1.0 if valid, 0.0 otherwise.
    """
    if response is None or response.output is None:
        return 0.0
    output = response.output
    if not isinstance(output, dict) or not output:
        return 0.0
    has_string = any(isinstance(v, str) and len(v.strip()) > 0 for v in output.values())
    return 1.0 if has_string else 0.0


# ── Oracle Score ──────────────────────────────────────────────────────────────

def fetch_oracle_scores(
    oracle_url: str,
    oracle_public_key: str = "",
    timeout: float = 10.0,
) -> Dict[int, float]:
    """
    Fetch batch Oracle scores from the PromptPort Oracle API.

    Returns:
        Dict mapping miner_uid (int) -> normalized score (float in [0, 1]).
        Returns empty dict on failure.
    """
    url = f"{oracle_url}/v1/oracle/batch"
    data, ok = http_get_json(url, timeout=timeout)
    if not ok or data is None:
        bt.logging.warning(f"Oracle batch fetch failed from {url}")
        return {}

    # Verify signature if public key is configured
    if oracle_public_key:
        sig = data.get("signature", "")
        payload_to_verify = {k: v for k, v in data.items() if k != "signature"}
        if not verify_oracle_signature(payload_to_verify, sig, oracle_public_key):
            bt.logging.warning("Oracle signature verification FAILED — discarding scores.")
            return {}
    else:
        bt.logging.warning(
            "ORACLE_PUBLIC_KEY not configured — skipping signature check (dev/test mode)."
        )

    raw_scores: Dict[str, float] = data.get("scores", {})
    result: Dict[int, float] = {}
    for uid_str, score in raw_scores.items():
        try:
            result[int(uid_str)] = float(score)
        except (ValueError, TypeError):
            continue

    bt.logging.info(f"Oracle scores fetched for {len(result)} miners.")
    return result


# ── Composite Reward ──────────────────────────────────────────────────────────

def get_rewards(
    self,
    responses: List[PromptTest],
    miner_uids: List[int],
    process_times: List[float],
    oracle_scores: Dict[int, float],
) -> np.ndarray:
    """
    Compute composite reward for each queried Miner.

    Args:
        self:           Validator neuron (provides config weights).
        responses:      List of PromptTest synapses returned by Miners.
        miner_uids:     Corresponding Miner UIDs.
        process_times:  Elapsed seconds per Miner call.
        oracle_scores:  Dict of uid -> oracle score from PromptPort API.

    Returns:
        np.ndarray of composite scores, one per Miner.
    """
    w_l = getattr(self.config.validator, "weight_liveness", 0.2)
    w_f = getattr(self.config.validator, "weight_format", 0.2)
    w_o = getattr(self.config.validator, "weight_oracle", 0.6)

    rewards = []
    for response, uid, pt in zip(responses, miner_uids, process_times):
        l_score = compute_liveness_score(response, pt)
        f_score = compute_format_score(response)
        o_score = oracle_scores.get(uid, 0.5)  # default 0.5 if no oracle data

        composite = w_l * l_score + w_f * f_score + w_o * o_score
        composite = round(composite, 6)

        bt.logging.debug(
            f"uid={uid} | liveness={l_score:.3f} | format={f_score:.3f} | "
            f"oracle={o_score:.3f} | composite={composite:.4f}"
        )
        rewards.append(composite)

    return np.array(rewards, dtype=np.float32)
