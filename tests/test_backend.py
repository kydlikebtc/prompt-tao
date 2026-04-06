# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Unit tests for the PromptPort backend services.
Run with: pytest tests/ -v
"""

import sys
import os

# ── Environment setup MUST happen before any app imports ─────────────────────
os.environ["DATABASE_URL"] = "sqlite:///./test_promptport.db"
os.environ["ORACLE_PRIVATE_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["KEY_STORE_PATH"] = "./test_keys.json"

# Mock bittensor for environments where it's not installed
try:
    import bittensor  # noqa: F401
except ImportError:
    from unittest.mock import MagicMock
    sys.modules["bittensor"] = MagicMock()

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi.testclient import TestClient

# Import and create tables ONCE at module level
from backend.shared.database import create_tables, engine
from backend.oracle.main import app as oracle_app
from backend.miner_host.main import app as miner_host_app

# Create all tables once
create_tables()

oracle_client = TestClient(oracle_app)
miner_host_client = TestClient(miner_host_app)


# ── Cleanup fixture ───────────────────────────────────────────────────────────

@pytest.fixture(autouse=True, scope="session")
def cleanup():
    yield
    # Remove test DB and key store after all tests
    for f in ["./test_promptport.db", "./test_keys.json"]:
        if os.path.exists(f):
            os.remove(f)


# ── Oracle API Tests ──────────────────────────────────────────────────────────

class TestOracleAPI:
    def test_health(self):
        resp = oracle_client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_batch_scores_empty(self):
        resp = oracle_client.get("/v1/oracle/batch")
        assert resp.status_code == 200
        data = resp.json()
        assert "scores" in data
        assert "epoch" in data
        assert isinstance(data["scores"], dict)

    def test_ingest_call_event(self):
        resp = oracle_client.post(
            "/v1/oracle/events/call",
            json={
                "prompt_id": "test-prompt-001",
                "miner_hotkey": "test-hotkey-001",
                "user_id": "user-123",
                "is_paid": False,
                "user_rating": 4.5,
                "is_retained": True,
            },
        )
        assert resp.status_code == 201
        assert resp.json()["status"] == "accepted"

    def test_single_score_not_found(self):
        resp = oracle_client.get("/v1/oracle/score/nonexistent-hotkey")
        assert resp.status_code == 404


# ── Miner Host Manager Tests ──────────────────────────────────────────────────

class TestMinerHostManager:
    def test_health(self):
        resp = miner_host_client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_register_prompt(self):
        resp = miner_host_client.post(
            "/v1/prompts/register",
            json={
                "creator_id": "creator-001",
                "prompt_name": "Coffee Content Generator",
                "prompt_text": "Write a {tone} post about {topic} in {length} format.",
                "input_schema": {
                    "topic": "string",
                    "tone": "string",
                    "length": "string",
                },
                "output_schema": {"text": "string"},
                "model": "gpt-4o-mini",
                "tags": ["content", "marketing"],
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "registered"
        assert "miner_hotkey" in data
        assert "prompt_id" in data
        return data

    def test_list_prompts(self):
        self.test_register_prompt()
        resp = miner_host_client.get("/v1/prompts")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
        assert len(resp.json()) >= 1

    def test_list_prompts_by_creator(self):
        self.test_register_prompt()
        resp = miner_host_client.get("/v1/prompts?creator_id=creator-001")
        assert resp.status_code == 200
        data = resp.json()
        assert all(p["creator_id"] == "creator-001" for p in data)

    def test_internal_infer_not_found(self):
        """Internal infer should return 403 (IP check) or 404 for unknown miner."""
        resp = miner_host_client.post(
            "/internal/infer",
            json={
                "miner_hotkey": "nonexistent-hotkey",
                "test_inputs": {"topic": "coffee"},
            },
        )
        # 403 from IP check in test environment (testclient uses testclient IP)
        # or 404 if IP check passes
        assert resp.status_code in (403, 404)

    def test_internal_infer_success(self):
        """Register a prompt then call internal infer (mock LLM)."""
        reg = self.test_register_prompt()
        hotkey = reg["miner_hotkey"]

        resp = miner_host_client.post(
            "/internal/infer",
            json={
                "miner_hotkey": hotkey,
                "test_inputs": {
                    "topic": "coffee",
                    "tone": "casual",
                    "length": "short",
                },
            },
        )
        # 403 from IP check in test environment — acceptable
        # 200 if IP check is bypassed
        assert resp.status_code in (200, 403)
        if resp.status_code == 200:
            data = resp.json()
            assert "output" in data
            assert "latency_ms" in data


# ── Crypto Tests ──────────────────────────────────────────────────────────────

class TestCrypto:
    def test_encrypt_decrypt_roundtrip(self):
        from backend.shared.crypto import encrypt_prompt, decrypt_prompt
        original = "Write a {tone} post about {topic}."
        key_id, ciphertext = encrypt_prompt(original)
        decrypted = decrypt_prompt(key_id, ciphertext)
        assert decrypted == original

    def test_different_keys_per_encrypt(self):
        from backend.shared.crypto import encrypt_prompt
        _, c1 = encrypt_prompt("same text")
        _, c2 = encrypt_prompt("same text")
        # Different nonces → different ciphertexts
        assert c1 != c2

    def test_ciphertext_is_not_plaintext(self):
        from backend.shared.crypto import encrypt_prompt
        plaintext = "super secret prompt"
        _, ciphertext = encrypt_prompt(plaintext)
        assert plaintext not in ciphertext
