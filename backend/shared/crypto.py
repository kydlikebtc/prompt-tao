# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Cryptographic utilities for PromptPort backend.

Prompt texts are encrypted with AES-256-GCM before being stored in the DB.
This ensures that even if the database is compromised, raw Prompt texts
cannot be read without the encryption key.

Key management:
  - In development: keys are stored in a local JSON file.
  - In production: integrate with AWS KMS, HashiCorp Vault, or similar.
"""

import base64
import json
import os
import secrets
from typing import Tuple

# AES-GCM via cryptography library
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


# ── Key Store ─────────────────────────────────────────────────────────────────

KEY_STORE_PATH = os.getenv("KEY_STORE_PATH", "./keys.json")


def _load_key_store() -> dict:
    if os.path.exists(KEY_STORE_PATH):
        with open(KEY_STORE_PATH, "r") as f:
            return json.load(f)
    return {}


def _save_key_store(store: dict):
    with open(KEY_STORE_PATH, "w") as f:
        json.dump(store, f, indent=2)


def generate_key() -> Tuple[str, bytes]:
    """
    Generate a new AES-256 key, persist it, and return (key_id, key_bytes).
    """
    key_id = secrets.token_hex(16)
    key_bytes = AESGCM.generate_key(bit_length=256)
    store = _load_key_store()
    store[key_id] = base64.b64encode(key_bytes).decode()
    _save_key_store(store)
    return key_id, key_bytes


def get_key(key_id: str) -> bytes:
    """Retrieve a key by ID. Raises KeyError if not found."""
    store = _load_key_store()
    if key_id not in store:
        raise KeyError(f"Encryption key not found: {key_id}")
    return base64.b64decode(store[key_id])


# ── Encrypt / Decrypt ─────────────────────────────────────────────────────────

def encrypt_prompt(plaintext: str) -> Tuple[str, str]:
    """
    Encrypt a Prompt text with AES-256-GCM.

    Returns:
        (key_id, ciphertext_b64) where ciphertext_b64 is base64(nonce + ciphertext).
    """
    key_id, key_bytes = generate_key()
    aesgcm = AESGCM(key_bytes)
    nonce = secrets.token_bytes(12)  # 96-bit nonce for GCM
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
    blob = base64.b64encode(nonce + ciphertext).decode()
    return key_id, blob


def decrypt_prompt(key_id: str, ciphertext_b64: str) -> str:
    """
    Decrypt a Prompt text.

    Args:
        key_id:         Key ID returned by encrypt_prompt.
        ciphertext_b64: base64(nonce + ciphertext) from encrypt_prompt.

    Returns:
        Plaintext Prompt string.
    """
    key_bytes = get_key(key_id)
    aesgcm = AESGCM(key_bytes)
    blob = base64.b64decode(ciphertext_b64)
    nonce = blob[:12]
    ciphertext = blob[12:]
    return aesgcm.decrypt(nonce, ciphertext, None).decode("utf-8")
