"""
Seed-based data variation and temporal dynamics.

Applies deterministic perturbations to task data based on a seed,
ensuring same seed → same episode data while preventing memorization.
"""
from __future__ import annotations

import copy
import random
import re
from typing import Any

from .tasks.base import Task


def apply_seed_variation(task: Task, seed: int) -> Task:
    """
    Create a varied copy of the task with seed-based perturbations.

    Variations applied:
    - Metric values: ±5% noise on numeric values
    - Log ordering: shuffled within each service (preserving timestamps)
    - Timestamp offsets: ±0-15 minute shift on base times

    Root cause, rubric, and key evidence keywords are UNCHANGED.
    Same seed always produces the same variation.
    """
    rng = random.Random(seed)
    varied = copy.deepcopy(task)

    # --- Perturb metric values ---
    for service, metrics in varied.metrics.items():
        _perturb_metrics(metrics, rng)

    # --- Shuffle log ordering within each service ---
    for service, logs in varied.logs.items():
        # Only shuffle if there are multiple entries
        if len(logs) > 2:
            # Keep first and last logs in place, shuffle middle
            middle = logs[1:-1]
            rng.shuffle(middle)
            varied.logs[service] = [logs[0]] + middle + [logs[-1]]

    # --- Add timestamp jitter to alerts ---
    offset_minutes = rng.randint(-5, 5)
    for alert in varied.alerts:
        alert["duration_minutes"] = max(1, alert.get("duration_minutes", 14) + offset_minutes)

    return varied


def _perturb_metrics(metrics: dict[str, Any], rng: random.Random) -> None:
    """Apply ±5% noise to numeric metric values in-place."""
    for key, value in metrics.items():
        if isinstance(value, dict):
            _perturb_metrics(value, rng)
        elif isinstance(value, str):
            # Try to perturb numeric strings like "12.3%", "5200ms", "340"
            metrics[key] = _perturb_numeric_string(value, rng)
        elif isinstance(value, (int, float)):
            noise = 1.0 + rng.uniform(-0.05, 0.05)
            if isinstance(value, int):
                metrics[key] = max(0, int(value * noise))
            else:
                metrics[key] = round(value * noise, 2)
        elif isinstance(value, list):
            # Perturb list items (e.g., history arrays)
            metrics[key] = [
                _perturb_numeric_string(str(v), rng) if isinstance(v, str) else v
                for v in value
            ]


def _perturb_numeric_string(s: str, rng: random.Random) -> str:
    """Add ±5% noise to a numeric string like '12.3%' or '5200ms'."""
    # Match patterns like "12.3%", "5200ms", "340", "94.2%"
    m = re.match(r'^(\d+\.?\d*)(%.*)$', s)
    if m:
        val = float(m.group(1))
        suffix = m.group(2)
        noise = 1.0 + rng.uniform(-0.05, 0.05)
        new_val = round(val * noise, 1)
        return f"{new_val}{suffix}"

    m = re.match(r'^(\d+)(ms|s|MB|GB|kb|KB)$', s)
    if m:
        val = int(m.group(1))
        suffix = m.group(2)
        noise = 1.0 + rng.uniform(-0.05, 0.05)
        return f"{max(0, int(val * noise))}{suffix}"

    m = re.match(r'^(\d+)$', s)
    if m:
        val = int(m.group(1))
        noise = 1.0 + rng.uniform(-0.05, 0.05)
        return str(max(0, int(val * noise)))

    return s  # No match, return unchanged


def apply_step_degradation(
    base_metrics: dict[str, Any],
    step_count: int,
    affected_services: list[str],
    service: str,
) -> dict[str, Any]:
    """
    Apply temporal degradation to metrics based on step count.
    Affected services get progressively worse; healthy services stay stable.
    """
    if step_count <= 0 or service not in affected_services:
        return base_metrics

    degraded = copy.deepcopy(base_metrics)
    drift_factor = 1.0 + (step_count * 0.015)  # 1.5% worse per step

    for key, value in degraded.items():
        if isinstance(value, dict) and "current" in value:
            current = value["current"]
            if isinstance(current, str):
                # Try to degrade numeric values
                m = re.match(r'^(\d+\.?\d*)(%.*)$', current)
                if m:
                    val = float(m.group(1))
                    suffix = m.group(2)
                    value["current"] = f"{round(val * drift_factor, 1)}{suffix}"
                    continue

                m = re.match(r'^(\d+)(ms|s)$', current)
                if m:
                    val = int(m.group(1))
                    suffix = m.group(2)
                    value["current"] = f"{int(val * drift_factor)}{suffix}"

    return degraded
