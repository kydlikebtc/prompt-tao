#!/usr/bin/env python3
# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
PromptPort Miner Host Manager
================================
Central service that:
  1. Registers Prompts from creators (POST /v1/prompts/register).
  2. Manages encrypted Prompt storage.
  3. Handles internal inference requests from Miner nodes (POST /internal/infer).
  4. Exposes a proxy endpoint for Validators to reach Miner nodes.

Security model:
  - Raw Prompt text is encrypted (AES-256-GCM) before DB storage.
  - The /internal/infer endpoint is only accessible from localhost / internal network.
  - Miner nodes never see the raw Prompt — they only call /internal/infer.

Run with:
    uvicorn backend.miner_host.main:app --host 0.0.0.0 --port 8090 --reload
"""

import json
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from backend.shared.crypto import decrypt_prompt, encrypt_prompt
from backend.shared.database import (
    PromptRecord,
    create_tables,
    get_db_dependency,
)
from backend.shared.models import (
    HealthResponse,
    InferenceRequest,
    InferenceResponse,
    PromptListItem,
    PromptRegistrationRequest,
    PromptRegistrationResponse,
)
from backend.miner_host.llm_client import LLMClient

# ── Config ────────────────────────────────────────────────────────────────────

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
INTERNAL_NETWORK_CIDR = os.getenv("INTERNAL_NETWORK_CIDR", "127.0.0.1")
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "gpt-4o-mini")


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    yield


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="PromptPort Miner Host Manager",
    description="Manages encrypted Prompt assets and handles inference for Miner nodes",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

llm_client = LLMClient(api_key=OPENAI_API_KEY)


# ── Security Middleware ───────────────────────────────────────────────────────

def require_internal(request: Request):
    """
    Restrict access to internal endpoints.
    In production, use network-level firewall rules instead of this check.
    """
    client_ip = request.client.host if request.client else ""
    allowed = INTERNAL_NETWORK_CIDR.split(",")
    if not any(client_ip.startswith(cidr.strip()) for cidr in allowed):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Internal endpoint — access restricted.",
        )


# ── Public Endpoints ──────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(status="ok", timestamp=int(time.time()))


@app.post(
    "/v1/prompts/register",
    response_model=PromptRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new Prompt asset",
)
async def register_prompt(
    req: PromptRegistrationRequest,
    db: Session = Depends(get_db_dependency),
):
    """
    Called by the PromptPort frontend when a creator submits a Prompt.

    Steps:
      1. Encrypt the raw Prompt text.
      2. Store the encrypted Prompt in the DB.
      3. Generate a virtual Miner hotkey for this Prompt.
      4. Return the miner_hotkey and prompt_id.

    The creator never needs to run a Bittensor node — the Host Manager
    acts as a "super-Miner" on their behalf.
    """
    # Generate a deterministic virtual miner hotkey from the prompt_id
    # In production, this should be a real Bittensor wallet hotkey registered on-chain
    prompt_id = str(uuid.uuid4())
    virtual_hotkey = f"virtual-miner-{prompt_id[:8]}"

    # Encrypt the Prompt text
    key_id, encrypted_text = encrypt_prompt(req.prompt_text)

    record = PromptRecord(
        id=prompt_id,
        creator_id=req.creator_id,
        prompt_name=req.prompt_name,
        prompt_text_encrypted=encrypted_text,
        encryption_key_id=key_id,
        input_schema_json=json.dumps(req.input_schema),
        output_schema_json=json.dumps(req.output_schema),
        model=req.model or DEFAULT_MODEL,
        tags_json=json.dumps(req.tags),
        miner_hotkey=virtual_hotkey,
        is_active=True,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return PromptRegistrationResponse(
        miner_hotkey=virtual_hotkey,
        prompt_id=prompt_id,
        status="registered",
        message=f"Prompt '{req.prompt_name}' registered successfully.",
    )


@app.get(
    "/v1/prompts",
    response_model=List[PromptListItem],
    summary="List all registered Prompts",
)
async def list_prompts(
    creator_id: Optional[str] = None,
    db: Session = Depends(get_db_dependency),
):
    """List registered Prompts, optionally filtered by creator."""
    query = db.query(PromptRecord).filter(PromptRecord.is_active == True)
    if creator_id:
        query = query.filter(PromptRecord.creator_id == creator_id)
    records = query.all()

    return [
        PromptListItem(
            prompt_id=r.id,
            miner_hotkey=r.miner_hotkey,
            prompt_name=r.prompt_name,
            creator_id=r.creator_id,
            tags=json.loads(r.tags_json or "[]"),
            call_count=r.call_count,
            is_active=r.is_active,
        )
        for r in records
    ]


@app.delete(
    "/v1/prompts/{prompt_id}",
    summary="Deactivate a Prompt",
)
async def deactivate_prompt(
    prompt_id: str,
    creator_id: str,
    db: Session = Depends(get_db_dependency),
):
    """Soft-delete a Prompt (sets is_active=False)."""
    record = (
        db.query(PromptRecord)
        .filter(
            PromptRecord.id == prompt_id,
            PromptRecord.creator_id == creator_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail="Prompt not found.")
    record.is_active = False
    record.updated_at = int(time.time())
    db.commit()
    return {"status": "deactivated", "prompt_id": prompt_id}


# ── Internal Endpoints ────────────────────────────────────────────────────────

@app.post(
    "/internal/infer",
    response_model=InferenceResponse,
    summary="[INTERNAL] Run inference for a Miner node",
)
async def internal_infer(
    req: InferenceRequest,
    request: Request,
    db: Session = Depends(get_db_dependency),
):
    """
    Called by Miner nodes when they receive a PromptTest synapse from a Validator.

    Steps:
      1. Look up the Prompt record for this miner_hotkey.
      2. Decrypt the Prompt text.
      3. Fill in test_inputs into the Prompt template.
      4. Call the LLM API.
      5. Return the generated output.

    This endpoint must only be accessible from the internal network.
    """
    require_internal(request)

    # Find the Prompt for this Miner
    prompt_record = (
        db.query(PromptRecord)
        .filter(
            PromptRecord.miner_hotkey == req.miner_hotkey,
            PromptRecord.is_active == True,
        )
        .first()
    )
    if not prompt_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active Prompt found for miner_hotkey={req.miner_hotkey}",
        )

    # Decrypt the Prompt text
    try:
        prompt_text = decrypt_prompt(
            prompt_record.encryption_key_id,
            prompt_record.prompt_text_encrypted,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to decrypt Prompt: {e}",
        )

    # Fill in test inputs into the Prompt template
    filled_prompt = _fill_prompt_template(prompt_text, req.test_inputs)

    # Call the LLM
    t0 = time.monotonic()
    output_text, success = llm_client.complete(
        prompt=filled_prompt,
        model=prompt_record.model or DEFAULT_MODEL,
    )
    latency_ms = int((time.monotonic() - t0) * 1000)

    if not success or output_text is None:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="LLM inference failed.",
        )

    # Update call count
    prompt_record.call_count = (prompt_record.call_count or 0) + 1
    prompt_record.updated_at = int(time.time())
    db.commit()

    return InferenceResponse(
        miner_hotkey=req.miner_hotkey,
        output={"text": output_text},
        latency_ms=latency_ms,
        model_used=prompt_record.model or DEFAULT_MODEL,
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _fill_prompt_template(template: str, inputs: Dict[str, Any]) -> str:
    """
    Fill a Prompt template with test inputs.
    Supports {variable_name} style placeholders.
    """
    try:
        return template.format(**inputs)
    except KeyError:
        # If some variables are missing, return the template with available ones
        result = template
        for k, v in inputs.items():
            result = result.replace(f"{{{k}}}", str(v))
        return result


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run(
        "backend.miner_host.main:app",
        host="0.0.0.0",
        port=int(os.getenv("MINER_HOST_PORT", "8090")),
        reload=False,
    )
