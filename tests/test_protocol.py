# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Unit tests for the PromptPort subnet protocol and scoring logic.
Run with: pytest tests/ -v
"""

import pytest
import numpy as np

from prompttao.protocol import PromptTest
from prompttao.validator.reward import (
    compute_liveness_score,
    compute_format_score,
    get_rewards,
)
from prompttao.utils.misc import normalize_scores


# ── Protocol Tests ────────────────────────────────────────────────────────────

class TestPromptTest:
    def test_default_fields(self):
        synapse = PromptTest(test_inputs={"topic": "coffee"})
        assert synapse.test_inputs == {"topic": "coffee"}
        assert synapse.output is None
        assert synapse.latency_ms is None

    def test_deserialize_none(self):
        synapse = PromptTest(test_inputs={})
        assert synapse.deserialize() is None

    def test_deserialize_with_output(self):
        synapse = PromptTest(test_inputs={})
        synapse.output = {"text": "Hello world"}
        assert synapse.deserialize() == {"text": "Hello world"}


# ── Liveness Score Tests ──────────────────────────────────────────────────────

class TestLivenessScore:
    def test_none_response(self):
        assert compute_liveness_score(None, 1.0) == 0.0

    def test_empty_output(self):
        synapse = PromptTest(test_inputs={})
        synapse.output = None
        assert compute_liveness_score(synapse, 1.0) == 0.0

    def test_fast_response(self):
        synapse = PromptTest(test_inputs={})
        synapse.output = {"text": "ok"}
        score = compute_liveness_score(synapse, 1.0, max_response_time=10.0)
        assert score == pytest.approx(0.9, abs=0.01)

    def test_slow_response(self):
        synapse = PromptTest(test_inputs={})
        synapse.output = {"text": "ok"}
        score = compute_liveness_score(synapse, 10.0, max_response_time=10.0)
        assert score == 0.0

    def test_over_limit(self):
        synapse = PromptTest(test_inputs={})
        synapse.output = {"text": "ok"}
        score = compute_liveness_score(synapse, 15.0, max_response_time=10.0)
        assert score == 0.0


# ── Format Score Tests ────────────────────────────────────────────────────────

class TestFormatScore:
    def test_none_response(self):
        assert compute_format_score(None) == 0.0

    def test_empty_output(self):
        synapse = PromptTest(test_inputs={})
        synapse.output = {}
        assert compute_format_score(synapse) == 0.0

    def test_valid_output(self):
        synapse = PromptTest(test_inputs={})
        synapse.output = {"text": "Hello world"}
        assert compute_format_score(synapse) == 1.0

    def test_output_with_empty_string(self):
        synapse = PromptTest(test_inputs={})
        synapse.output = {"text": "   "}
        assert compute_format_score(synapse) == 0.0

    def test_output_non_string_values(self):
        synapse = PromptTest(test_inputs={})
        synapse.output = {"count": 42}
        assert compute_format_score(synapse) == 0.0

    def test_output_mixed_values(self):
        synapse = PromptTest(test_inputs={})
        synapse.output = {"count": 42, "text": "Hello"}
        assert compute_format_score(synapse) == 1.0


# ── Normalize Scores Tests ────────────────────────────────────────────────────

class TestNormalizeScores:
    def test_empty(self):
        assert normalize_scores({}) == {}

    def test_all_equal(self):
        scores = {0: 0.5, 1: 0.5, 2: 0.5}
        result = normalize_scores(scores)
        for v in result.values():
            assert v == 0.5

    def test_range(self):
        scores = {0: 0.0, 1: 0.5, 2: 1.0}
        result = normalize_scores(scores)
        assert result[0] == pytest.approx(0.0)
        assert result[1] == pytest.approx(0.5)
        assert result[2] == pytest.approx(1.0)


# ── Oracle Score Integration ──────────────────────────────────────────────────

class TestOracleIntegration:
    def test_fetch_oracle_scores_unreachable(self):
        """Should return empty dict when Oracle is unreachable."""
        from prompttao.validator.reward import fetch_oracle_scores
        scores = fetch_oracle_scores(
            oracle_url="http://localhost:19999",  # unreachable
            oracle_public_key="",
            timeout=1.0,
        )
        assert scores == {}
