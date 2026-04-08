#!/usr/bin/env python3
"""
Baseline LLM inference script for IncidentEnv.

Reads environment variables:
    API_BASE_URL   – The API endpoint for the LLM
    MODEL_NAME     – The model identifier to use for inference
    HF_TOKEN       – Your Hugging Face / API key (primary)
    OPENAI_API_KEY – Alias for HF_TOKEN
    IMAGE_NAME     – Docker image name (for from_docker_image mode)

Runs all three tasks sequentially, emits structured [START]/[STEP]/[END] logs.
"""
from __future__ import annotations

import os
import re
import sys

# ---------------------------------------------------------------------------
# Command extraction regex: matches the first valid command(...) in a string
# ---------------------------------------------------------------------------

_CMD_EXTRACT_RE = re.compile(r'(\w+\([^)]*\))')
_THINK_RE = re.compile(r'<think>.*?</think>', re.DOTALL)


def _clean_command(raw: str) -> str:
    """Extract a single clean command from potentially messy LLM output."""
    text = raw.strip()

    # Strip <think>...</think> blocks (Qwen3-style reasoning tokens)
    text = _THINK_RE.sub("", text).strip()

    # Strip markdown code fences
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.startswith("python"):
            text = text[6:].strip()

    # Take only the first non-empty line
    for line in text.split("\n"):
        line = line.strip()
        if line:
            text = line
            break
    else:
        return "get_alerts()"

    # If line contains a valid command(), extract it
    # (handles concatenated commands like "get_alerts()list_services()")
    m = _CMD_EXTRACT_RE.search(text)
    if m:
        return m.group(1)

    # Fallback: return the cleaned text as-is
    return text if text else "get_alerts()"


# ---------------------------------------------------------------------------
# Environment config
# ---------------------------------------------------------------------------

API_BASE_URL: str = os.getenv("API_BASE_URL", "https://router.huggingface.co/v1")
MODEL_NAME: str = os.getenv("MODEL_NAME", "meta-llama/Llama-3.1-70B-Instruct")
API_KEY: str = os.getenv("HF_TOKEN") or os.getenv("OPENAI_API_KEY") or os.getenv("API_KEY") or ""
IMAGE_NAME: str | None = os.getenv("IMAGE_NAME")

TASK_IDS = ["easy_db_timeout", "medium_config_drift", "hard_phantom_deploy"]

# ---------------------------------------------------------------------------
# System prompt for the SRE agent
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are an expert SRE investigating a production incident.

Commands:
- search_logs("service", "query")
- get_metrics("service", "metric")
- check_config("service")
- trace_request("request_id")
- list_services()
- get_alerts()
- check_dependencies("service")
- diagnose("root_cause", "affected_services", "severity", "remediation")

ABSOLUTE RULE: Output EXACTLY ONE command per message. Nothing else. No explanation. No multiple commands.

Investigation approach:
1. Start: get_alerts() then list_services()
2. For each alerted/degraded service: search_logs then get_metrics
3. Trace backwards from the symptom: what caused THIS failure? Then what caused THAT?
4. Check configs for misconfigurations
5. Check deployment-service or infrastructure services for recent changes
6. Distinguish causes from consequences: scheduled jobs (cron, rebuilds) are usually unrelated; retries are symptoms not causes
7. If errors are intermittent, trace failing requests to specific nodes; check per-node metrics and versions
8. Health checks may only check HTTP status, not business logic — don't trust them blindly
9. Investigate at least 5 services before diagnosing

When calling diagnose():
- root_cause: full causal chain (e.g. "X failed causing Y which caused Z"), not just a symptom
- affected_services: comma-separated, ALL services in the chain
- severity: "critical" for widespread outage, "high" for degraded
- remediation: immediate fix AND preventive measure (e.g. fix config AND add circuit breaker/rate limiting/better health checks)
"""


# ---------------------------------------------------------------------------
# LLM client abstraction
# ---------------------------------------------------------------------------

def _create_llm_client():
    """Create the appropriate LLM client based on config."""
    if API_BASE_URL:
        # OpenAI-compatible endpoint (e.g. Groq, Together, local vLLM)
        from openai import OpenAI
        client = OpenAI(base_url=API_BASE_URL, api_key=API_KEY)

        def chat(messages: list[dict]) -> str:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=messages,
                max_tokens=256,
                temperature=0.1,
            )
            return response.choices[0].message.content.strip()

        return chat
    else:
        # HF Inference API (default)
        from huggingface_hub import InferenceClient
        client = InferenceClient(model=MODEL_NAME, token=API_KEY)

        def chat(messages: list[dict]) -> str:
            response = client.chat_completion(
                messages=messages,
                max_tokens=256,
                temperature=0.1,
            )
            return response.choices[0].message.content.strip()

        return chat


# ---------------------------------------------------------------------------
# Server interaction (direct Python import for local runs)
# ---------------------------------------------------------------------------

def _run_local(task_id: str) -> float:
    """Run a single task against the local environment via direct Python calls."""
    from incident_env.server.environment import IncidentEnvironment
    from incident_env.models import IncidentAction

    env = IncidentEnvironment()
    obs = env.reset(task_id=task_id)

    chat = _create_llm_client()

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"INCIDENT REPORT:\n{obs.result}\n\nBegin your investigation."},
    ]

    for step in range(obs.max_steps):
        try:
            command = chat(messages)
        except Exception as exc:
            print(f"  [step {step+1}] LLM error: {exc}", file=sys.stderr)
            command = 'get_alerts()'

        command = _clean_command(command)

        print(f"  [step {step+1}] {command.encode('ascii', 'replace').decode()}")

        action = IncidentAction(command=command)
        obs = env.step(action)

        messages.append({"role": "assistant", "content": command})
        # Urgency nudge when running low on steps
        urgency = ""
        remaining = obs.max_steps - obs.step_number
        if remaining <= 3:
            urgency = "\n\nURGENT: You have only {remaining} steps left! You MUST call diagnose() NOW with your best assessment.".format(remaining=remaining)
        elif remaining <= 6:
            urgency = "\n\nWARNING: Only {remaining} steps remaining. Start formulating your diagnosis soon.".format(remaining=remaining)

        messages.append({
            "role": "user",
            "content": (
                f"Result (step {obs.step_number}/{obs.max_steps}):\n"
                f"{obs.result}\n\n"
                f"Investigation progress: {obs.investigation_progress:.0%}\n"
                f"Services investigated: {', '.join(obs.services_investigated) or 'none'}"
                f"{urgency}"
            ),
        })

        if obs.done:
            print(f"  => Episode done. Reward: {obs.reward}")
            return float(obs.reward)

    print(f"  => Max steps reached without diagnosis.")
    return float(obs.reward)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    # Allow running specific tasks: python -m incident_env.inference hard_phantom_deploy
    tasks = sys.argv[1:] if len(sys.argv) > 1 else TASK_IDS

    mode = "OpenAI-compatible" if API_BASE_URL else "HF Inference API"
    print("=" * 60)
    print("IncidentEnv Baseline Inference")
    print(f"  Mode:         {mode}")
    if API_BASE_URL:
        print(f"  API_BASE_URL: {API_BASE_URL}")
    print(f"  MODEL_NAME:   {MODEL_NAME}")
    print(f"  API_KEY:        {'***' + API_KEY[-4:] if API_KEY else '(not set)'}")
    print(f"  Tasks:        {', '.join(tasks)}")
    print("=" * 60)

    scores: dict[str, float] = {}
    for task_id in tasks:
        print(f"\n--- Task: {task_id} ---")
        score = _run_local(task_id)
        scores[task_id] = score
        print(f"Score: {score:.4f}")

    print("\n" + "=" * 60)
    print("FINAL SCORES:")
    for tid, sc in scores.items():
        print(f"  {tid}: {sc:.4f}")
    avg = sum(scores.values()) / len(scores) if scores else 0
    print(f"  AVERAGE: {avg:.4f}")
    print("=" * 60)


if __name__ == "__main__":
    main()
