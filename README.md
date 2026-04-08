---
title: IncidentEnv
emoji: 🔥
colorFrom: red
colorTo: yellow
sdk: docker
app_port: 8000
tags:
  - openenv
  - reinforcement-learning
  - sre
  - incident-response
---

# IncidentEnv - Production Incident Root Cause Analysis

An [OpenEnv](https://github.com/meta-pytorch/OpenEnv) environment where AI agents act as Site Reliability Engineers (SREs) investigating production incidents across distributed microservice architectures.

## Why This Environment?

Every tech company spends significant engineering effort on incident response. AI-powered root cause analysis is a top industry priority. This environment:

- **Fills a real gap** - No existing OpenEnv environment covers SRE/DevOps
- **Tests multi-hop reasoning** - Agents must trace causal chains across distributed systems
- **Distinguishes correlation from causation** - Red herrings test whether agents can separate symptoms from root causes
- **Dense reward signal** - Partial credit for investigation progress, not just final diagnosis

## Action Space

The agent issues text commands to investigate the incident:

| Command | Description | Example |
|---------|-------------|---------|
| `search_logs(service, query)` | Search logs for a service | `search_logs("api-gateway", "error 500")` |
| `get_metrics(service, metric)` | Get metric data | `get_metrics("auth-service", "latency_p99")` |
| `check_config(service)` | View service configuration | `check_config("database")` |
| `trace_request(request_id)` | Trace request across services | `trace_request("req-abc123")` |
| `list_services()` | List all services | `list_services()` |
| `get_alerts()` | View active alerts | `get_alerts()` |
| `check_dependencies(service)` | View dependency graph | `check_dependencies("api-gateway")` |
| `diagnose(root_cause, affected, severity, remediation)` | Submit final diagnosis | `diagnose("db port wrong", "api,db", "high", "fix port")` |

## Observation Space

Each step returns:

- `result` - Output from the last command (logs, metrics, config, etc.)
- `result_type` - Type of output: logs, metrics, config, trace, alerts, etc.
- `active_alerts` - Current incident alerts
- `step_number` / `max_steps` - Progress tracking
- `services_investigated` - Which services the agent has looked at
- `investigation_progress` - 0.0-1.0 progress indicator

## Tasks

### Task 1: Database Connection Timeout (Easy, max 20 steps)

**Scenario:** API endpoints returning 500 errors after a config change set the wrong database port.

- 4 services, single root cause
- Straightforward investigation: logs -> config -> diagnosis
- Expected score: 0.7-0.9

### Task 2: Silent Configuration Drift Under Load (Medium, max 35 steps)

**Scenario:** Intermittent 504 timeouts during peak traffic with a 4-hop causal chain.

- 10+ services, 3 red herrings
- Root cause: postgres replica lag -> cache invalidation storm -> redis CPU -> auth slow -> 504s
- Elasticsearch alert is a convincing red herring (scheduled rebuild)
- Expected score: 0.3-0.5

### Task 3: Phantom Deployment Corruption (Hard, max 50 steps)

**Scenario:** ~8% of requests failing with cryptic errors. Partial rollback left one node running incompatible code.

- 12 services, 3 red herrings
- Root cause: failed rollback on node-2 left it running v2.1.0-rc1 (others on v2.0.3)
- Health check passes (checks HTTP 200, not business logic)
- Expected score: 0.15-0.35

## Reward Function

Dense per-step rewards encourage systematic investigation:

| Action | Reward |
|--------|--------|
| First investigation of an affected service | +0.02 |
| Finding key evidence | +0.03 to +0.05 |
| Invalid/malformed command | -0.01 |
| Repeated identical command | -0.02 |
| Max steps without diagnosis | -0.05 |
| Final diagnosis | 0.0-1.0 (rubric-graded) |

## Setup

### Local Development

```bash
# Install dependencies
pip install -e ".[dev]"

# Run the server
uvicorn incident_env.server.app:app --reload --port 8000

# Run baseline inference (requires LLM API)
# Option A: OpenAI-compatible API (Groq, Together, vLLM, etc.)
API_BASE_URL=https://api.groq.com/openai/v1 \
MODEL_NAME=moonshotai/kimi-k2-instruct \
HF_TOKEN=your_api_key \
python -m incident_env.inference

# Option B: HF Inference API (no API_BASE_URL needed)
MODEL_NAME=meta-llama/Llama-3.1-70B-Instruct \
HF_TOKEN=hf_your_token \
python -m incident_env.inference

# Run a single task
python -m incident_env.inference easy_db_timeout
```

### Docker

```bash
docker build -t incident-env .
docker run -p 8000:8000 incident-env
```

### HF Spaces

```bash
openenv push incident_env
```

## Environment Variables (for inference.py)

| Variable | Description | Default |
|----------|-------------|---------|
| `HF_TOKEN` | Your Hugging Face / API key (primary) | (empty) |
| `API_BASE_URL` | The API endpoint for the LLM | `https://router.huggingface.co/v1` |
| `MODEL_NAME` | The model identifier to use for inference | `meta-llama/Llama-3.1-70B-Instruct` |
| `IMAGE_NAME` | Docker image name (for container mode) | (optional) |

Note: `OPENAI_API_KEY` and `API_KEY` are also accepted as fallbacks for `HF_TOKEN`.

## Baseline Performance Scores

Tested via Groq with structured `[START]/[STEP]/[END]` logging (temperature=0.1):

| Task | Difficulty | Kimi K2 (1T) | Llama 3.3 70B | Max Steps |
|------|-----------|-------------|--------------|-----------|
| `easy_db_timeout` | Easy | **1.00** (13 steps) | 1.00 (15 steps) | 20 |
| `medium_config_drift` | Medium | **0.85** (18 steps) | 0.50 (25 steps) | 35 |
| `hard_phantom_deploy` | Hard | **0.80** (10 steps) | 0.00 (11 steps) | 50 |
| **Average** | | **0.88** | 0.50 | |

The scores demonstrate clear difficulty progression and model differentiation:
- **Easy**: Both models solve it — straightforward log -> config -> diagnosis
- **Medium**: Kimi K2 traces the full 4-hop causal chain (replica lag -> cache invalidation storm -> redis CPU -> auth slow -> 504s); Llama 3.3 finds the root cause but misses the cascade
- **Hard**: Kimi K2 identifies the failed rollback on node-2, version mismatch, and proposes schema-aware health checks; Llama 3.3 diagnoses too quickly with only a surface-level symptom

Example structured output:
```
[START] task=easy_db_timeout env=incident_env model=moonshotai/kimi-k2-instruct
[STEP] step=1 action=get_alerts() reward=0.00 done=false error=null
[STEP] step=2 action=list_services() reward=0.00 done=false error=null
...
[STEP] step=13 action=diagnose("user-service config port 5433...") reward=1.00 done=true error=null
[END] success=true steps=13 score=1.00 rewards=0.00,0.00,0.02,0.07,...,1.00
```

## Architecture

```
incident_env/
├── models.py                    # Pydantic Action/Observation/State
├── client.py                    # EnvClient subclass
├── inference.py                 # Baseline LLM inference script
├── openenv.yaml                 # OpenEnv manifest
├── pyproject.toml               # Python project config
└── server/
    ├── app.py                   # FastAPI create_app
    ├── environment.py           # Core environment logic
    ├── graders.py               # Rubric-based grading engine
    ├── simulator.py             # Command parser & data lookup
    ├── Dockerfile               # Container definition
    ├── requirements.txt         # Server dependencies
    └── tasks/
        ├── base.py              # Task dataclass
        ├── easy_db_timeout.py   # Task 1: DB connection timeout
        ├── medium_config_drift.py # Task 2: Config drift cascade
        └── hard_phantom_deploy.py # Task 3: Phantom deployment

```

## Design Decisions

1. **All data is static Python dicts** - No databases, no external services, no randomness. Fully deterministic and reproducible.
2. **Fuzzy keyword matching for grading** - Different phrasings of the same root cause both score.
3. **Red herring system** - Deliberately includes misleading signals to test causal reasoning.
4. **Pure Python, no heavy deps** - No pandas/numpy. Runs on vcpu=2, 8GB memory.
5. **Dense reward shaping** - Per-step rewards for investigation progress, not just diagnosis.

## License

MIT
