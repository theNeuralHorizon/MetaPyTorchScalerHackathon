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
BENCHMARK = "incident_env"
SUCCESS_THRESHOLD = 0.1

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
# Structured stdout logging ([START]/[STEP]/[END])
# ---------------------------------------------------------------------------

def log_start(task: str, env: str, model: str) -> None:
    print(f"[START] task={task} env={env} model={model}", flush=True)


def log_step(step: int, action: str, reward: float, done: bool, error: str | None) -> None:
    done_val = str(done).lower()
    error_val = error if error else "null"
    # Sanitize action for single-line output
    action_clean = action.replace("\n", " ").encode("ascii", "replace").decode()
    print(
        f"[STEP] step={step} action={action_clean} reward={reward:.2f} done={done_val} error={error_val}",
        flush=True,
    )


def log_end(success: bool, steps: int, score: float, rewards: list[float]) -> None:
    rewards_str = ",".join(f"{r:.2f}" for r in rewards)
    print(
        f"[END] success={str(success).lower()} steps={steps} score={score:.2f} rewards={rewards_str}",
        flush=True,
    )


# ---------------------------------------------------------------------------
# Core episode loop (works with any env that has .reset()/.step()/.close())
# ---------------------------------------------------------------------------

MAX_STEPS_FALLBACK = 50  # used if obs doesn't report max_steps


def _run_episode(task_id: str, env_reset, env_step, env_close, max_steps: int) -> float:
    """
    Run one episode. env_reset/env_step/env_close are callables that
    abstract over sync (local) vs async (docker) mode.
    """
    chat = _create_llm_client()
    from incident_env.models import IncidentAction

    obs, initial_reward, initial_done = env_reset(task_id)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"INCIDENT REPORT:\n{obs.result}\n\nBegin your investigation."},
    ]

    rewards: list[float] = []
    steps_taken = 0
    score = 0.0
    success = False

    log_start(task=task_id, env=BENCHMARK, model=MODEL_NAME)

    try:
        for step in range(1, max_steps + 1):
            try:
                command = chat(messages)
            except Exception as exc:
                print(f"[DEBUG] LLM error at step {step}: {exc}", flush=True)
                command = "get_alerts()"

            command = _clean_command(command)

            obs, reward, done, error = env_step(IncidentAction(command=command))

            rewards.append(reward)
            steps_taken = step

            log_step(step=step, action=command, reward=reward, done=done, error=error)

            messages.append({"role": "assistant", "content": command})

            # Urgency nudge when running low on steps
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

        score = rewards[-1] if rewards else 0.0
        score = min(max(score, 0.0), 1.0)
        success = score >= SUCCESS_THRESHOLD

    finally:
        try:
            env_close()
        except Exception as e:
            print(f"[DEBUG] env close error: {e}", flush=True)
        log_end(success=success, steps=steps_taken, score=score, rewards=rewards)

    return score


# ---------------------------------------------------------------------------
# Local mode (direct Python import, no Docker)
# ---------------------------------------------------------------------------

def _run_local(task_id: str) -> float:
    """Run via direct Python import — used when IMAGE_NAME is not set."""
    from incident_env.server.environment import IncidentEnvironment

    env = IncidentEnvironment()

    def reset(tid: str):
        obs = env.reset(task_id=tid)
        return obs, 0.0, False

    def step(action):
        obs = env.step(action)
        reward = float(obs.reward) if obs.reward else 0.0
        done = bool(obs.done)
        error = obs.last_command_status if "error" in obs.last_command_status else None
        return obs, reward, done, error

    max_steps = env._task.max_steps if env._task else MAX_STEPS_FALLBACK

    # Reset first to get max_steps
    obs = env.reset(task_id=task_id)
    max_steps = obs.max_steps

    # Re-create env for clean state
    env = IncidentEnvironment()

    return _run_episode(task_id, reset, step, lambda: None, max_steps)


# ---------------------------------------------------------------------------
# Docker / HF Space mode (async EnvClient)
# ---------------------------------------------------------------------------

async def _run_docker(task_id: str) -> float:
    """Run via async EnvClient connected to a Docker container or HF Space."""
    from incident_env import IncidentEnv, IncidentAction

    env = await IncidentEnv.from_docker_image(IMAGE_NAME)

    result = await env.reset(task_id=task_id)
    initial_obs = result.observation
    max_steps = initial_obs.max_steps

    # Close and recreate for clean episode
    await env.close()
    env = await IncidentEnv.from_docker_image(IMAGE_NAME)

    def reset(tid: str):
        # Will be called inside _run_episode — we need sync wrappers
        import asyncio
        loop = asyncio.get_event_loop()
        r = loop.run_until_complete(env.reset(task_id=tid))
        return r.observation, float(r.reward or 0.0), r.done

    def step(action):
        import asyncio
        loop = asyncio.get_event_loop()
        r = loop.run_until_complete(env.step(action))
        obs = r.observation
        reward = float(r.reward) if r.reward else 0.0
        done = r.done
        error = obs.last_command_status if "error" in obs.last_command_status else None
        return obs, reward, done, error

    def close():
        import asyncio
        loop = asyncio.get_event_loop()
        loop.run_until_complete(env.close())

    return _run_episode(task_id, reset, step, close, max_steps)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    import asyncio

    tasks = sys.argv[1:] if len(sys.argv) > 1 else TASK_IDS

    scores: dict[str, float] = {}
    for task_id in tasks:
        if IMAGE_NAME:
            score = asyncio.run(_run_docker(task_id))
        else:
            score = _run_local(task_id)
        scores[task_id] = score

    # Summary (non-structured, for human readability)
    print("\n" + "=" * 60, flush=True)
    print("FINAL SCORES:", flush=True)
    for tid, sc in scores.items():
        print(f"  {tid}: {sc:.4f}", flush=True)
    avg = sum(scores.values()) / len(scores) if scores else 0
    print(f"  AVERAGE: {avg:.4f}", flush=True)
    print("=" * 60, flush=True)


if __name__ == "__main__":
    main()
