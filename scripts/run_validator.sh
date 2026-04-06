#!/usr/bin/env bash
# PromptPort TAO Subnet — Validator startup script
# =================================================
# Usage: ./scripts/run_validator.sh [--netuid 1] [--network finney]

set -euo pipefail

NETUID=${NETUID:-1}
WALLET_NAME=${WALLET_NAME:-default}
WALLET_HOTKEY=${WALLET_HOTKEY:-default}
SUBTENSOR_NETWORK=${SUBTENSOR_NETWORK:-finney}
ORACLE_URL=${ORACLE_URL:-http://localhost:8092}
ORACLE_PUBLIC_KEY=${ORACLE_PUBLIC_KEY:-}

echo "Starting PromptPort Validator..."
echo "  Subnet UID:     $NETUID"
echo "  Wallet:         $WALLET_NAME / $WALLET_HOTKEY"
echo "  Network:        $SUBTENSOR_NETWORK"
echo "  Oracle URL:     $ORACLE_URL"
echo ""

python neurons/validator.py \
  --netuid "$NETUID" \
  --wallet.name "$WALLET_NAME" \
  --wallet.hotkey "$WALLET_HOTKEY" \
  --subtensor.network "$SUBTENSOR_NETWORK" \
  --validator.oracle_url "$ORACLE_URL" \
  --validator.oracle_public_key "$ORACLE_PUBLIC_KEY" \
  --validator.weight_liveness 0.2 \
  --validator.weight_format 0.2 \
  --validator.weight_oracle 0.6 \
  --neuron.sample_size 32 \
  --neuron.moving_average_alpha 0.1 \
  --logging.debug \
  "$@"
