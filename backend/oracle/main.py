#!/usr/bin/env python3
# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
PromptPort Oracle API Server
==============================
The Oracle is the authoritative source of market-data-based scores for
each Miner. Validators call this API to get the O_i component of the
composite scoring formula.

Endpoints:
  GET  /v1/oracle/batch              — All Miner scores for current epoch
  GET  /v1/oracle/score/{hotkey}     — Single Miner score
  POST /v1/oracle/events/call        — Ingest a call event (from platform)
  GET  /health                       — Health check

Scoring formula (Oracle sub-score):
  O_i = 0.4 * call_volume + 0.3 * retention + 0.2 * user_rating + 0.1 * conversion

Run with:
    uvicorn backend.oracle.main:app --host 0.0.0.0 --port 8092 --reload
"""

import json
import os
import time
from contextlib import asynccontextmanager
from typing import Dict, List, Optional

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from backend.shared.database import (
    CallEventRecord,
    OracleScoreRecord,
    PromptRecord,
    create_tables,
    get_db_dependency,
)
from backend.shared.models import (
    HealthResponse,
    OracleBatchResponse,
    OracleSingleResponse,
    OracleScoreItem,
)
from backend.oracle.scorer import compute_oracle_scores, sign_batch_response

# ── Config ────────────────────────────────────────────────────────────────────

ORACLE_PRIVATE_KEY = os.getenv("ORACLE_PRIVATE_KEY", "")
BLOCKS_PER_EPOCH = int(os.getenv("BLOCKS_PER_EPOCH", "360"))  # ~72 min on mainnet


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    yield


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="PromptPort Oracle API",
    description="Provides authoritative market-data-based scores for PromptPort Miners",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def current_epoch() -> int:
    """Approximate epoch number based on Unix timestamp."""
    epoch_duration = BLOCKS_PER_EPOCH * 12  # seconds
    return int(time.time() // epoch_duration)


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(status="ok", timestamp=int(time.time()))


@app.get(
    "/v1/oracle/batch",
    response_model=OracleBatchResponse,
    summary="Get all Miner scores for the current epoch",
)
async def get_batch_scores(db: Session = Depends(get_db_dependency)):
    """
    Returns a signed batch of Oracle scores for all active Miners.
    Validators call this endpoint every epoch to get O_i scores.
    """
    epoch = current_epoch()

    # Fetch latest scores from DB (computed by the scorer job)
    records = (
        db.query(OracleScoreRecord)
        .filter(OracleScoreRecord.epoch == epoch)
        .all()
    )

    if not records:
        # Compute on-the-fly if no pre-computed scores exist
        scores_map = compute_oracle_scores(db, epoch)
    else:
        scores_map = {
            str(r.miner_uid): r.oracle_score
            for r in records
            if r.miner_uid is not None
        }

    payload = {
        "timestamp": int(time.time()),
        "epoch": epoch,
        "scores": scores_map,
    }

    # Sign the payload if private key is configured
    signature = None
    if ORACLE_PRIVATE_KEY:
        signature = sign_batch_response(payload, ORACLE_PRIVATE_KEY)

    return OracleBatchResponse(
        timestamp=payload["timestamp"],
        epoch=epoch,
        scores=scores_map,
        signature=signature,
    )


@app.get(
    "/v1/oracle/score/{miner_hotkey}",
    response_model=OracleSingleResponse,
    summary="Get Oracle score for a single Miner",
)
async def get_single_score(
    miner_hotkey: str,
    db: Session = Depends(get_db_dependency),
):
    epoch = current_epoch()

    # Look up the Prompt record for this Miner
    prompt = (
        db.query(PromptRecord)
        .filter(
            PromptRecord.miner_hotkey == miner_hotkey,
            PromptRecord.is_active == True,
        )
        .first()
    )
    if not prompt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active Prompt found for miner_hotkey={miner_hotkey}",
        )

    # Compute breakdown
    breakdown = _compute_breakdown(db, prompt, epoch)
    oracle_score = (
        0.4 * breakdown.call_volume_score
        + 0.3 * breakdown.retention_score
        + 0.2 * breakdown.user_rating_score
        + 0.1 * breakdown.conversion_score
    )

    return OracleSingleResponse(
        miner_hotkey=miner_hotkey,
        miner_uid=prompt.miner_uid,
        oracle_score=round(oracle_score, 6),
        breakdown=breakdown,
        timestamp=int(time.time()),
    )


class CallEventRequest:
    pass


from pydantic import BaseModel

class CallEventPayload(BaseModel):
    prompt_id: str
    miner_hotkey: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    is_paid: bool = False
    user_rating: Optional[float] = None
    is_retained: Optional[bool] = None


@app.post(
    "/v1/oracle/events/call",
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a call event from the PromptPort platform",
)
async def ingest_call_event(
    event: CallEventPayload,
    db: Session = Depends(get_db_dependency),
):
    """
    Called by the PromptPort platform backend whenever a user invokes a Prompt.
    This data feeds into the Oracle scoring computation.
    """
    record = CallEventRecord(
        prompt_id=event.prompt_id,
        miner_hotkey=event.miner_hotkey,
        user_id=event.user_id,
        session_id=event.session_id,
        is_paid=event.is_paid,
        user_rating=event.user_rating,
        is_retained=event.is_retained,
        called_at=int(time.time()),
    )
    db.add(record)
    db.commit()
    return {"status": "accepted"}


# ── Internal Helpers ──────────────────────────────────────────────────────────

def _compute_breakdown(
    db: Session,
    prompt: PromptRecord,
    epoch: int,
) -> OracleScoreItem:
    """Compute the Oracle score breakdown for a single Prompt."""
    epoch_duration = BLOCKS_PER_EPOCH * 12
    epoch_start = epoch * epoch_duration
    epoch_end = epoch_start + epoch_duration

    events = (
        db.query(CallEventRecord)
        .filter(
            CallEventRecord.prompt_id == prompt.id,
            CallEventRecord.called_at >= epoch_start,
            CallEventRecord.called_at < epoch_end,
        )
        .all()
    )

    total_calls = len(events)
    retained = sum(1 for e in events if e.is_retained)
    paid = sum(1 for e in events if e.is_paid)
    ratings = [e.user_rating for e in events if e.user_rating is not None]
    avg_rating = sum(ratings) / len(ratings) if ratings else 0.0

    # Normalize scores (simple sigmoid-like normalization)
    call_volume_score = min(1.0, total_calls / 1000.0)
    retention_score = (retained / total_calls) if total_calls > 0 else 0.0
    user_rating_score = min(1.0, avg_rating / 5.0)
    conversion_score = (paid / total_calls) if total_calls > 0 else 0.0

    oracle_score = (
        0.4 * call_volume_score
        + 0.3 * retention_score
        + 0.2 * user_rating_score
        + 0.1 * conversion_score
    )

    return OracleScoreItem(
        miner_hotkey=prompt.miner_hotkey,
        miner_uid=prompt.miner_uid,
        call_volume_score=round(call_volume_score, 4),
        retention_score=round(retention_score, 4),
        user_rating_score=round(user_rating_score, 4),
        conversion_score=round(conversion_score, 4),
        oracle_score=round(oracle_score, 6),
    )


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run(
        "backend.oracle.main:app",
        host="0.0.0.0",
        port=int(os.getenv("ORACLE_PORT", "8092")),
        reload=False,
    )
