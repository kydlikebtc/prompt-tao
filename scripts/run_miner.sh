#!/usr/bin/env bash
# PromptPort TAO Subnet — Miner startup script
# =============================================
# Usage: ./scripts/run_miner.sh [--netuid 1] [--network finney]
#
# Required environment variables (or pass as args):
#   NETUID              - Subnet UID (default: 1)
#   WALLET_NAME         - Bittensor wallet name (default: default)
#   WALLET_HOTKEY       - Bittensor wallet hotkey (default: default)
#   SUBTENSOR_NETWORK   - Network: finney | test | local (default: finney)
#   MINER_HOST_MANAGER_URL - URL of the Miner Host Manager (default: http://localhost:8090)

set -euo pipefail

NETUID=${NETUID:-1}
WALLET_NAME=${WALLET_NAME:-default}
WALLET_HOTKEY=${WALLET_HOTKEY:-default}
SUBTENSOR_NETWORK=${SUBTENSOR_NETWORK:-finney}
MINER_HOST_MANAGER_URL=${MINER_HOST_MANAGER_URL:-http://localhost:8090}

echo "Starting PromptPort Miner..."
echo "  Subnet UID:     $NETUID"
echo "  Wallet:         $WALLET_NAME / $WALLET_HOTKEY"
echo "  Network:        $SUBTENSOR_NETWORK"
echo "  Host Manager:   $MINER_HOST_MANAGER_URL"
echo ""

python neurons/miner.py \
  --netuid "$NETUID" \
  --wallet.name "$WALLET_NAME" \
  --wallet.hotkey "$WALLET_HOTKEY" \
  --subtensor.network "$SUBTENSOR_NETWORK" \
  --miner.host_manager_url "$MINER_HOST_MANAGER_URL" \
  --blacklist.force_validator_permit \
  --logging.debug \
  "$@"
