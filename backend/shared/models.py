# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Shared Pydantic models used by both the Oracle API and Miner Host Manager.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# ── Oracle Models ─────────────────────────────────────────────────────────────

class OracleScoreItem(BaseModel):
    """Score record for a single Miner, computed from platform market data."""
    miner_hotkey: str
    miner_uid: Optional[int] = None
    # Sub-scores (all in [0, 1])
    call_volume_score: float = Field(0.0, ge=0.0, le=1.0)
    retention_score: float = Field(0.0, ge=0.0, le=1.0)
    user_rating_score: float = Field(0.0, ge=0.0, le=1.0)
    conversion_score: float = Field(0.0, ge=0.0, le=1.0)
    # Composite Oracle score
    oracle_score: float = Field(0.0, ge=0.0, le=1.0)


class OracleBatchResponse(BaseModel):
    """Response from GET /v1/oracle/batch"""
    timestamp: int
    epoch: int
    scores: Dict[str, float]      # uid_str -> oracle_score
    signature: Optional[str] = None


class OracleSingleResponse(BaseModel):
    """Response from GET /v1/oracle/score/{miner_hotkey}"""
    miner_hotkey: str
    miner_uid: Optional[int] = None
    oracle_score: float
    breakdown: OracleScoreItem
    timestamp: int


# ── Miner Host Manager Models ─────────────────────────────────────────────────

class PromptRegistrationRequest(BaseModel):
    """
    Request body for POST /v1/prompts/register
    Sent by the PromptPort frontend when a creator submits a Prompt.
    """
    creator_id: str = Field(..., description="PromptPort platform user ID")
    prompt_name: str = Field(..., description="Human-readable name of the Prompt")
    prompt_text: str = Field(..., description="Raw Prompt template text (kept secret)")
    input_schema: Dict[str, Any] = Field(
        default_factory=dict,
        description="JSON Schema describing the Prompt's input variables",
    )
    output_schema: Dict[str, Any] = Field(
        default_factory=dict,
        description="JSON Schema describing the expected output format",
    )
    model: str = Field("gpt-4o-mini", description="LLM model to use for inference")
    tags: List[str] = Field(default_factory=list)


class PromptRegistrationResponse(BaseModel):
    """Response from POST /v1/prompts/register"""
    miner_hotkey: str
    miner_uid: Optional[int] = None
    prompt_id: str
    status: str  # "registered" | "pending" | "error"
    message: str = ""


class InferenceRequest(BaseModel):
    """
    Internal request body for POST /internal/infer
    Called by the Miner node when it receives a PromptTest synapse.
    """
    miner_hotkey: str
    test_inputs: Dict[str, Any]


class InferenceResponse(BaseModel):
    """Response from POST /internal/infer"""
    miner_hotkey: str
    output: Dict[str, Any]
    latency_ms: int
    model_used: str = ""


class PromptListItem(BaseModel):
    """Summary of a registered Prompt (for listing)."""
    prompt_id: str
    miner_hotkey: str
    prompt_name: str
    creator_id: str
    tags: List[str]
    oracle_score: float = 0.0
    call_count: int = 0
    is_active: bool = True


class HealthResponse(BaseModel):
    status: str
    timestamp: int
    version: str = "1.0.0"
