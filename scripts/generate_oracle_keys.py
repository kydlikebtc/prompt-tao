#!/usr/bin/env python3
"""
Generate an Ed25519 key pair for Oracle API signing.

Usage:
    python scripts/generate_oracle_keys.py

Output:
    Prints the private key (for ORACLE_PRIVATE_KEY env var)
    and public key (for ORACLE_PUBLIC_KEY env var).

SECURITY: Keep the private key secret. Only share the public key.
"""

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def main():
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    priv_bytes = private_key.private_bytes_raw()
    pub_bytes = public_key.public_bytes_raw()

    print("=" * 60)
    print("Oracle Ed25519 Key Pair")
    print("=" * 60)
    print()
    print("ORACLE_PRIVATE_KEY (keep secret, set in .env):")
    print(priv_bytes.hex())
    print()
    print("ORACLE_PUBLIC_KEY (share with Validators, set in .env):")
    print(pub_bytes.hex())
    print()
    print("=" * 60)
    print("Add these to your .env file:")
    print(f"ORACLE_PRIVATE_KEY={priv_bytes.hex()}")
    print(f"ORACLE_PUBLIC_KEY={pub_bytes.hex()}")


if __name__ == "__main__":
    main()
