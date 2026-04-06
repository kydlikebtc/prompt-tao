# The MIT License (MIT)
# Copyright © 2024 PromptPort

import json
import time
import hashlib
from typing import Any, Dict, Optional, Tuple

import requests


# ── Oracle Signature Verification ────────────────────────────────────────────

def verify_oracle_signature(
    payload: Dict[str, Any],
    signature_hex: str,
    public_key_hex: str,
) -> bool:
    """
    Verify an Ed25519 signature on an Oracle API response payload.

    The signed message is the canonical JSON of the payload (keys sorted,
    no whitespace), encoded as UTF-8 bytes.

    Returns True if valid, False otherwise (also returns False if
    cryptography library is unavailable — logs a warning).
    """
    if not public_key_hex or not signature_hex:
        return False
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature

        payload_no_sig = {k: v for k, v in payload.items() if k != "signature"}
        message = json.dumps(
            payload_no_sig, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")

        pub_bytes = bytes.fromhex(public_key_hex)
        sig_bytes = bytes.fromhex(signature_hex)
        pub_key = Ed25519PublicKey.from_public_bytes(pub_bytes)
        pub_key.verify(sig_bytes, message)
        return True
    except Exception:
        return False


def sign_payload(payload: Dict[str, Any], private_key_hex: str) -> str:
    """
    Sign a payload dict with an Ed25519 private key.
    Returns the hex-encoded signature string.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    payload_no_sig = {k: v for k, v in payload.items() if k != "signature"}
    message = json.dumps(
        payload_no_sig, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")

    priv_bytes = bytes.fromhex(private_key_hex)
    priv_key = Ed25519PrivateKey.from_private_bytes(priv_bytes)
    return priv_key.sign(message).hex()


# ── HTTP Helpers ──────────────────────────────────────────────────────────────

def http_get_json(
    url: str,
    params: Optional[Dict] = None,
    timeout: float = 10.0,
) -> Tuple[Optional[Dict], bool]:
    """GET request returning (json_body, success)."""
    try:
        resp = requests.get(url, params=params, timeout=timeout)
        if resp.status_code == 200:
            return resp.json(), True
        return None, False
    except Exception:
        return None, False


def http_post_json(
    url: str,
    body: Dict,
    timeout: float = 30.0,
) -> Tuple[Optional[Dict], bool]:
    """POST request returning (json_body, success)."""
    try:
        resp = requests.post(url, json=body, timeout=timeout)
        if resp.status_code == 200:
            return resp.json(), True
        return None, False
    except Exception:
        return None, False


# ── Min-Max Normalization ─────────────────────────────────────────────────────

def normalize_scores(scores: Dict[int, float]) -> Dict[int, float]:
    """
    Apply Min-Max normalization to a dict of {uid: score}.
    Returns values in [0, 1]. If all scores are equal, returns 0.5 for all.
    """
    if not scores:
        return {}
    min_v = min(scores.values())
    max_v = max(scores.values())
    if max_v == min_v:
        return {k: 0.5 for k in scores}
    return {k: (v - min_v) / (max_v - min_v) for k, v in scores.items()}
