# PromptPort TAO Subnet

> A Bittensor subnet that transforms [PromptPort](https://promptport.ai) into a decentralized Prompt asset evaluation network powered by TAO.

---

## Overview

PromptPort TAO Subnet is a **Bittensor subnet** (netuid TBD) that brings decentralized, trustless evaluation to the PromptPort Prompt marketplace. Instead of relying on centralized ratings, every Prompt is continuously evaluated by a network of Validators using a lightweight, three-component scoring system.

### Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        PromptPort Platform                          │
│  app.promptport.ai  ←──── reads scores ────  Oracle API (:8092)    │
│         │                                           ↑               │
│  Creator submits Prompt                    computes O_i             │
│         ↓                                           │               │
│  Miner Host Manager (:8090)  ←── call events ──────┘               │
│    - Encrypts Prompt (AES-256-GCM)                                  │
│    - Manages virtual Miner hotkeys                                  │
│    - Handles LLM inference (black-box)                              │
└──────────────────┬──────────────────────────────────────────────────┘
                   │ /internal/infer
                   ↓
┌─────────────────────────────────────────────────────────────────────┐
│                      Bittensor Subnet                               │
│                                                                     │
│  Miner Node  ←── PromptTest synapse ──  Validator Node             │
│  (neurons/miner.py)                     (neurons/validator.py)     │
│       │                                        │                   │
│  delegates to                          1. Liveness ping            │
│  Host Manager                          2. Format test              │
│                                        3. Oracle score fetch       │
│                                        4. Composite reward         │
│                                        5. set_weights() on chain   │
└─────────────────────────────────────────────────────────────────────┘
```

### Scoring Formula

```
S_i = 0.2 × L_i (Liveness) + 0.2 × F_i (Format) + 0.6 × O_i (Oracle)

O_i = 0.4 × call_volume + 0.3 × retention + 0.2 × user_rating + 0.1 × conversion
```

---

## Repository Structure

```
prompt-tao/
├── prompttao/                  # Subnet Python package
│   ├── base/                   # BaseNeuron, BaseMinerNeuron, BaseValidatorNeuron
│   ├── protocol/               # PromptTest synapse definition
│   ├── validator/              # forward.py, reward.py
│   ├── miner/                  # inference.py (Host Manager client)
│   └── utils/                  # config.py, uids.py, misc.py
├── neurons/
│   ├── miner.py                # Miner neuron entry point
│   └── validator.py            # Validator neuron entry point
├── backend/
│   ├── shared/                 # Shared models, DB, crypto
│   ├── oracle/                 # Oracle API Server (FastAPI)
│   └── miner_host/             # Miner Host Manager (FastAPI)
├── tests/                      # Unit tests
├── scripts/                    # Startup scripts, key generation
├── docker/                     # Dockerfiles
├── docker-compose.yml
├── requirements.txt
└── setup.py
```

---

## Quick Start

### Prerequisites

- Python 3.10+
- A registered Bittensor wallet with TAO stake
- OpenAI API key (for LLM inference)

### 1. Install

```bash
git clone https://github.com/kydlikebtc/prompt-tao.git
cd prompt-tao
pip install -e .
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your wallet name, hotkey, API keys, etc.
```

Generate Oracle signing keys:
```bash
python scripts/generate_oracle_keys.py
# Copy ORACLE_PRIVATE_KEY and ORACLE_PUBLIC_KEY into .env
```

### 3. Start Backend Services

```bash
# Start Oracle API + Miner Host Manager + PostgreSQL
docker-compose up -d

# Or run individually:
uvicorn backend.oracle.main:app --port 8092
uvicorn backend.miner_host.main:app --port 8090
```

### 4. Register a Prompt (Creator)

```bash
curl -X POST http://localhost:8090/v1/prompts/register \
  -H "Content-Type: application/json" \
  -d '{
    "creator_id": "creator-001",
    "prompt_name": "Coffee Content Generator",
    "prompt_text": "Write a {tone} post about {topic} in {length} format.",
    "input_schema": {"topic": "string", "tone": "string", "length": "string"},
    "model": "gpt-4o-mini",
    "tags": ["content", "marketing"]
  }'
```

### 5. Run a Miner Node

```bash
# Ensure your wallet is registered on the subnet first:
btcli subnets register --netuid <NETUID> --wallet.name <NAME> --wallet.hotkey <HOTKEY>

# Start the Miner:
./scripts/run_miner.sh
```

### 6. Run a Validator Node

```bash
./scripts/run_validator.sh
```

---

## Running Tests

```bash
pip install pytest pytest-asyncio
pytest tests/ -v
```

---

## Roles

| Role | Description | Reward |
|------|-------------|--------|
| **Creator (Miner)** | Submits Prompt templates via `app.promptport.ai`. The platform runs a virtual Miner node on their behalf. | 41% of subnet emissions |
| **Validator** | Runs a lightweight node that pings Miners, sends format tests, and fetches Oracle scores. No GPU required. | 41% of subnet emissions |
| **PromptPort Platform** | Operates the Oracle API and Miner Host Manager. Provides authoritative market-data scores. | 18% of subnet emissions |

---

## Security Model

- **Prompt text is never exposed**: Raw Prompt templates are encrypted with AES-256-GCM before DB storage. Validators only see inference outputs, never the Prompt itself.
- **Oracle signature verification**: Validators verify the Oracle's Ed25519 signature before trusting scores.
- **Internal endpoint protection**: The `/internal/infer` endpoint is restricted to internal network IPs.
- **Validator permit enforcement**: Miners reject requests from non-Validator hotkeys.

---

## License

MIT License — Copyright © 2024 PromptPort
