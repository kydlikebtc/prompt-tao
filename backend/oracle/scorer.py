# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Oracle Scorer — Batch score computation for all active Miners.

This module is called:
  1. On-demand from the Oracle API when no pre-computed scores exist.
  2. By a scheduled job (e.g., cron every epoch) to pre-compute and cache scores.
"""

import json
import os
import time
from typing import Dict, Optional

from sqlalchemy.orm import Session

from backend.shared.database import (
    CallEventRecord,
    OracleScoreRecord,
    PromptRecord,
)


# ── Scoring Constants ─────────────────────────────────────────────────────────

BLOCKS_PER_EPOCH = int(os.getenv("BLOCKS_PER_EPOCH", "360"))
EPOCH_DURATION = BLOCKS_PER_EPOCH * 12  # seconds

# Weights for Oracle sub-scores
W_CALL_VOLUME = 0.40
W_RETENTION = 0.30
W_USER_RATING = 0.20
W_CONVERSION = 0.10

# Normalization ceiling for call volume (calls per epoch)
CALL_VOLUME_CEILING = 1000


# ── Batch Scorer ──────────────────────────────────────────────────────────────

def compute_oracle_scores(db: Session, epoch: int) -> Dict[str, float]:
    """
    Compute Oracle scores for all active Miners for the given epoch.

    Returns:
        Dict mapping str(miner_uid) -> oracle_score (float in [0, 1]).
    """
    epoch_start = epoch * EPOCH_DURATION
    epoch_end = epoch_start + EPOCH_DURATION

    # Fetch all active Prompts
    prompts = (
        db.query(PromptRecord)
        .filter(PromptRecord.is_active == True)
        .all()
    )

    scores: Dict[str, float] = {}

    for prompt in prompts:
        if prompt.miner_uid is None:
            continue

        # Fetch call events for this Prompt in this epoch
        events = (
            db.query(CallEventRecord)
            .filter(
                CallEventRecord.prompt_id == prompt.id,
                CallEventRecord.called_at >= epoch_start,
                CallEventRecord.called_at < epoch_end,
            )
            .all()
        )

        oracle_score, breakdown = _score_prompt(events)

        # Upsert into oracle_scores table
        existing = (
            db.query(OracleScoreRecord)
            .filter(
                OracleScoreRecord.epoch == epoch,
                OracleScoreRecord.miner_hotkey == prompt.miner_hotkey,
            )
            .first()
        )
        if existing:
            existing.oracle_score = oracle_score
            existing.call_volume_score = breakdown["call_volume_score"]
            existing.retention_score = breakdown["retention_score"]
            existing.user_rating_score = breakdown["user_rating_score"]
            existing.conversion_score = breakdown["conversion_score"]
            existing.computed_at = int(time.time())
        else:
            record = OracleScoreRecord(
                epoch=epoch,
                miner_hotkey=prompt.miner_hotkey,
                miner_uid=prompt.miner_uid,
                oracle_score=oracle_score,
                call_volume_score=breakdown["call_volume_score"],
                retention_score=breakdown["retention_score"],
                user_rating_score=breakdown["user_rating_score"],
                conversion_score=breakdown["conversion_score"],
                computed_at=int(time.time()),
            )
            db.add(record)

        scores[str(prompt.miner_uid)] = oracle_score

    db.commit()
    return scores


def _score_prompt(events) -> tuple:
    """
    Compute Oracle score for a single Prompt given its call events.

    Returns:
        (oracle_score: float, breakdown: dict)
    """
    total_calls = len(events)
    retained = sum(1 for e in events if e.is_retained)
    paid = sum(1 for e in events if e.is_paid)
    ratings = [e.user_rating for e in events if e.user_rating is not None]
    avg_rating = sum(ratings) / len(ratings) if ratings else 0.0

    call_volume_score = min(1.0, total_calls / CALL_VOLUME_CEILING)
    retention_score = (retained / total_calls) if total_calls > 0 else 0.0
    user_rating_score = min(1.0, avg_rating / 5.0)
    conversion_score = (paid / total_calls) if total_calls > 0 else 0.0

    oracle_score = (
        W_CALL_VOLUME * call_volume_score
        + W_RETENTION * retention_score
        + W_USER_RATING * user_rating_score
        + W_CONVERSION * conversion_score
    )

    breakdown = {
        "call_volume_score": round(call_volume_score, 4),
        "retention_score": round(retention_score, 4),
        "user_rating_score": round(user_rating_score, 4),
        "conversion_score": round(conversion_score, 4),
    }

    return round(oracle_score, 6), breakdown


# ── Signature ─────────────────────────────────────────────────────────────────

def sign_batch_response(payload: dict, private_key_hex: str) -> Optional[str]:
    """
    Sign the Oracle batch response payload with an Ed25519 private key.
    Returns hex-encoded signature, or None on failure.
    """
    if not private_key_hex:
        return None
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        payload_no_sig = {k: v for k, v in payload.items() if k != "signature"}
        message = json.dumps(
            payload_no_sig, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        priv_bytes = bytes.fromhex(private_key_hex)
        priv_key = Ed25519PrivateKey.from_private_bytes(priv_bytes)
        return priv_key.sign(message).hex()
    except Exception as e:
        return None
