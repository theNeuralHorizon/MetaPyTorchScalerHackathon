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

import asyncio
import os
import re
import sys
from typing import List, Optional

from openai import OpenAI

# ---------------------------------------------------------------------------
# Command extraction
# ---------------------------------------------------------------------------

_CMD_EXTRACT_RE = re.compile(r'(\w+\(.*\))')
_THINK_RE = re.compile(r'<think>.*?</think>', re.DOTALL)


def _clean_command(raw: str) -> str:
    """Extract a single clean command from potentially messy LLM output."""
    text = raw.strip()
    text = _THINK_RE.sub("", text).strip()

    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.startswith("python"):
            text = text[6:].strip()

    for line in text.split("\n"):
        line = line.strip()
        if line:
            text = line
            break
    else:
        return "get_alerts()"

    m = _CMD_EXTRACT_RE.search(text)
    if m:
        return m.group(1)

    return text if text else "get_alerts()"


# ---------------------------------------------------------------------------
# Environment config
# ---------------------------------------------------------------------------

API_BASE_URL = os.getenv("API_BASE_URL", "https://router.huggingface.co/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "meta-llama/Llama-3.1-70B-Instruct")
HF_TOKEN = os.getenv("HF_TOKEN")
IMAGE_NAME = os.getenv("IMAGE_NAME") or os.getenv("LOCAL_IMAGE_NAME")

if HF_TOKEN is None:
    raise ValueError("HF_TOKEN environment variable is required")

TASK_IDS = ["easy_db_timeout", "medium_config_drift", "hard_phantom_deploy"]
BENCHMARK = "incident_env"
SUCCESS_THRESHOLD = 0.1

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are an expert SRE investigating a production incident.

Investigation commands:
- search_logs("service", "query")
- get_metrics("service", "metric")
- check_config("service")
- trace_request("request_id")
- list_services()
- get_alerts()
- check_dependencies("service")

Intervention commands:
- restart_service("service") — restart a misbehaving service
- rollback_deploy("service") — rollback a recent deployment
- scale_service("service", "replicas") — scale up a service

Access control:
- request_access("service") — some services require elevated access before investigation

Diagnosis:
- diagnose("root_cause", "affected_services", "severity", "remediation")

ABSOLUTE RULE: Output EXACTLY ONE command per message. Nothing else. No explanation. No multiple commands.

Investigation approach:
1. Start: get_alerts() then list_services()
2. For each alerted/degraded service: search_logs then get_metrics
3. If access is denied, use request_access() first
4. Trace backwards from the symptom: what caused THIS failure? Then what caused THAT?
5. Check configs for misconfigurations
6. Check deployment-service or infrastructure services for recent changes
7. Distinguish causes from consequences: scheduled jobs (cron, rebuilds) are usually unrelated; retries are symptoms not causes
8. If errors are intermittent, trace failing requests to specific nodes; check per-node metrics and versions
9. Health checks may only check HTTP status, not business logic — don't trust them blindly
10. Once you identify the root cause, consider using restart_service or rollback_deploy to fix it
11. Investigate at least 5 services before diagnosing

When calling diagnose():
- root_cause: full causal chain (e.g. "X failed causing Y which caused Z"), not just a symptom
- affected_services: comma-separated, ALL services in the chain
- severity: "critical" for widespread outage, "high" for degraded
- remediation: immediate fix AND preventive measure (e.g. fix config AND add circuit breaker/rate limiting/better health checks)
"""

# ---------------------------------------------------------------------------
# Structured stdout logging
# ---------------------------------------------------------------------------


def log_start(task: str, env: str, model: str) -> None:
    print(f"[START] task={task} env={env} model={model}", flush=True)


def log_step(step: int, action: str, reward: float, done: bool, error: Optional[str]) -> None:
    # Clamp reward to strict (0, 1) for validator compliance
    reward = min(0.99, max(0.01, reward))
    done_val = str(done).lower()
    error_val = error if error else "null"
    action_clean = action.replace("\n", " ").encode("ascii", "replace").decode()
    print(
        f"[STEP] step={step} action={action_clean} reward={reward:.2f} done={done_val} error={error_val}",
        flush=True,
    )


def log_end(success: bool, steps: int, rewards: List[float]) -> None:
    # Ensure rewards list is never empty — validator needs at least one value
    if not rewards:
        rewards = [0.01]
    # Clamp all rewards to strict (0, 1) — validator rejects 0.0 and 1.0
    clamped = [min(0.99, max(0.01, r)) for r in rewards]
    rewards_str = ",".join(f"{r:.2f}" for r in clamped)
    # Compute score as last reward (diagnosis score or timeout)
    score = clamped[-1]
    print(
        f"[END] success={str(success).lower()} steps={steps} score={score:.2f} rewards={rewards_str}",
        flush=True,
    )


# ---------------------------------------------------------------------------
# LLM client (always OpenAI)
# ---------------------------------------------------------------------------


def get_model_response(client: OpenAI, messages: list) -> str:
    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            max_tokens=256,
            temperature=0.1,
        )
        text = (response.choices[0].message.content or "").strip()
        return text if text else "get_alerts()"
    except Exception as exc:
        print(f"[DEBUG] Model request failed: {exc}", flush=True)
        return "get_alerts()"


# ---------------------------------------------------------------------------
# Docker mode (async EnvClient — used when IMAGE_NAME is set)
# ---------------------------------------------------------------------------


async def _run_docker_task(task_id: str) -> float:
    """Run one task via async EnvClient connected to Docker container."""
    from incident_env import IncidentEnv, IncidentAction

    client = OpenAI(base_url=API_BASE_URL, api_key=HF_TOKEN)
    env = await IncidentEnv.from_docker_image(IMAGE_NAME)

    rewards: List[float] = []
    steps_taken = 0
    score = 0.01  # Never 0.0 — validator requires strict (0, 1)
    success = False

    log_start(task=task_id, env=BENCHMARK, model=MODEL_NAME)

    try:
        result = await env.reset(task_id=task_id)
        obs = result.observation
        max_steps = getattr(obs, "max_steps", 50)

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"INCIDENT REPORT:\n{obs.result}\n\nBegin your investigation."},
        ]

        for step in range(1, max_steps + 1):
            command = get_model_response(client, messages)
            command = _clean_command(command)

            result = await env.step(IncidentAction(command=command))
            obs = result.observation
            reward = float(result.reward) if result.reward else 0.0
            done = result.done
            error = getattr(obs, "last_command_status", "success")
            error = error if "error" in error else None

            # Clamp reward to strict (0, 1) before storing
            reward = min(0.99, max(0.01, reward))
            rewards.append(reward)
            steps_taken = step

            log_step(step=step, action=command, reward=reward, done=done, error=error)

            messages.append({"role": "assistant", "content": command})

            urgency = ""
            remaining = max_steps - step
            if remaining <= 3:
                urgency = f"\n\nURGENT: You have only {remaining} steps left! You MUST call diagnose() NOW with your best assessment."
            elif remaining <= 6:
                urgency = f"\n\nWARNING: Only {remaining} steps remaining. Start formulating your diagnosis soon."

            messages.append({
                "role": "user",
                "content": (
                    f"Result (step {step}/{max_steps}):\n"
                    f"{getattr(obs, 'result', '')}\n\n"
                    f"Investigation progress: {getattr(obs, 'investigation_progress', 0):.0%}\n"
                    f"Services investigated: {', '.join(getattr(obs, 'services_investigated', [])) or 'none'}"
                    f"{urgency}"
                ),
            })

            if done:
                break

        score = rewards[-1] if rewards else 0.01
        score = min(max(score, 0.01), 0.99)
        success = score >= SUCCESS_THRESHOLD

    finally:
        try:
            await env.close()
        except Exception as e:
            print(f"[DEBUG] env.close() error: {e}", flush=True)
        log_end(success=success, steps=steps_taken, rewards=rewards)

    return score


# ---------------------------------------------------------------------------
# Local mode (direct Python import — used when IMAGE_NAME is not set)
# ---------------------------------------------------------------------------


def _run_local_task(task_id: str) -> float:
    """Run one task via direct Python import (no Docker)."""
    from incident_env.server.environment import IncidentEnvironment
    from incident_env.models import IncidentAction

    client = OpenAI(base_url=API_BASE_URL, api_key=HF_TOKEN)
    env = IncidentEnvironment()

    rewards: List[float] = []
    steps_taken = 0
    score = 0.01  # Never 0.0 — validator requires strict (0, 1)
    success = False

    log_start(task=task_id, env=BENCHMARK, model=MODEL_NAME)

    try:
        obs = env.reset(task_id=task_id)
        max_steps = obs.max_steps

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"INCIDENT REPORT:\n{obs.result}\n\nBegin your investigation."},
        ]

        for step in range(1, max_steps + 1):
            command = get_model_response(client, messages)
            command = _clean_command(command)

            obs = env.step(IncidentAction(command=command))
            reward = float(obs.reward) if obs.reward else 0.0
            done = bool(obs.done)
            error = obs.last_command_status if "error" in obs.last_command_status else None

            # Clamp reward to strict (0, 1) before storing
            reward = min(0.99, max(0.01, reward))
            rewards.append(reward)
            steps_taken = step

            log_step(step=step, action=command, reward=reward, done=done, error=error)

            messages.append({"role": "assistant", "content": command})

            urgency = ""
            remaining = max_steps - step
            if remaining <= 3:
                urgency = f"\n\nURGENT: You have only {remaining} steps left! You MUST call diagnose() NOW with your best assessment."
            elif remaining <= 6:
                urgency = f"\n\nWARNING: Only {remaining} steps remaining. Start formulating your diagnosis soon."

            messages.append({
                "role": "user",
                "content": (
                    f"Result (step {step}/{max_steps}):\n"
                    f"{obs.result}\n\n"
                    f"Investigation progress: {obs.investigation_progress:.0%}\n"
                    f"Services investigated: {', '.join(obs.services_investigated) or 'none'}"
                    f"{urgency}"
                ),
            })

            if done:
                break

        score = rewards[-1] if rewards else 0.01
        score = min(max(score, 0.01), 0.99)
        success = score >= SUCCESS_THRESHOLD

    finally:
        log_end(success=success, steps=steps_taken, rewards=rewards)

    return score


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    tasks = sys.argv[1:] if len(sys.argv) > 1 else TASK_IDS

    scores: dict[str, float] = {}
    for task_id in tasks:
        try:
            if IMAGE_NAME:
                score = asyncio.run(_run_docker_task(task_id))
            else:
                score = _run_local_task(task_id)
        except Exception as exc:
            print(f"[DEBUG] Task {task_id} failed: {exc}", flush=True)
            score = 0.01
            log_end(success=False, steps=0, rewards=[0.01])
        scores[task_id] = score

    # Summary
    print("\n" + "=" * 60, flush=True)
    print("FINAL SCORES:", flush=True)
    for tid, sc in scores.items():
        print(f"  {tid}: {sc:.4f}", flush=True)
    avg = sum(scores.values()) / len(scores) if scores else 0
    print(f"  AVERAGE: {avg:.4f}", flush=True)
    print("=" * 60, flush=True)


if __name__ == "__main__":
    main()
