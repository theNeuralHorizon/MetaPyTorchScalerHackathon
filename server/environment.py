"""
Core IncidentEnvironment – implements OpenEnv's Environment protocol.

Handles reset, step, and state.  All heavy lifting (command parsing, data
lookup, grading) is delegated to ``simulator`` and ``graders``.
"""
from __future__ import annotations

import importlib
import re
import uuid
from typing import Any

from openenv.core import Environment

from ..models import IncidentAction, IncidentObservation, IncidentState
from .dynamics import apply_seed_variation
from .graders import grade_diagnosis
from .simulator import execute as run_command
from .tasks.base import Task

# ---------------------------------------------------------------------------
# Task registry (replaces __import__ magic)
# ---------------------------------------------------------------------------

TASK_REGISTRY: dict[str, str] = {
    "easy_db_timeout": "incident_env.server.tasks.easy_db_timeout",
    "medium_config_drift": "incident_env.server.tasks.medium_config_drift",
    "hard_phantom_deploy": "incident_env.server.tasks.hard_phantom_deploy",
}

TASK_IDS: list[str] = list(TASK_REGISTRY)

AVAILABLE_COMMANDS: list[str] = [
    'search_logs("service", "query")',
    'get_metrics("service", "metric")',
    'check_config("service")',
    'trace_request("request_id")',
    'list_services()',
    'get_alerts()',
    'check_dependencies("service")',
    'restart_service("service")',
    'rollback_deploy("service")',
    'scale_service("service", "replicas")',
    'request_access("service")',
    'diagnose("root_cause", "affected_services", "severity", "remediation")',
]


def _load_task(task_id: str) -> Task:
    module_path = TASK_REGISTRY.get(task_id)
    if module_path is None:
        raise ValueError(f"Unknown task_id '{task_id}'. Available: {', '.join(TASK_IDS)}")
    module = importlib.import_module(module_path)
    return module.get_task()


class IncidentEnvironment(Environment[IncidentAction, IncidentObservation, IncidentState]):
    """
    Production Incident Root Cause Analysis environment.

    The agent receives alerts and uses investigation commands to trace the
    root cause of a production incident, then submits a diagnosis.
    """

    def __init__(self) -> None:
        self._task: Task | None = None
        self._state: IncidentState = IncidentState()
        self._investigated: set[str] = set()
        self._evidence_found: set[str] = set()
        self._red_herrings_visited: set[str] = set()
        self._unlocked_services: set[str] = set()
        self._interventions: list[str] = []
        self._cumulative_reward: float = 0.0
        self._last_command: str = ""
        self._done: bool = False

    # ------------------------------------------------------------------
    # OpenEnv protocol
    # ------------------------------------------------------------------

    def reset(
        self,
        *,
        seed: int | None = None,
        episode_id: str | None = None,
        **kwargs: Any,
    ) -> IncidentObservation:
        task_id = kwargs.get("task_id", TASK_IDS[0])
        self._task = _load_task(task_id)

        # Apply seed-based variation for data diversity
        if seed is not None:
            self._task = apply_seed_variation(self._task, seed)

        self._investigated = set()
        self._evidence_found = set()
        self._red_herrings_visited = set()
        self._unlocked_services = set()
        self._interventions = []
        self._cumulative_reward = 0.0
        self._last_command = ""
        self._done = False

        ep_id = episode_id or str(uuid.uuid4())
        self._state = IncidentState(
            episode_id=ep_id,
            step_count=0,
            task_id=task_id,
            current_score=0.0,
            root_cause_found=False,
        )

        # Build initial observation with alerts
        alerts_text = "=== INCIDENT ALERT ===\n"
        for a in self._task.alerts:
            alerts_text += (
                f"[{a['severity'].upper()}] {a['service']}: {a['message']} "
                f"(since {a['timestamp']})\n"
            )
        alerts_text += "\nUse the available commands to investigate and submit a diagnosis."

        return IncidentObservation(
            done=False,
            reward=0.01,  # Strict (0,1) — validator rejects 0.0
            task_id=task_id,
            task_description=self._task.description,
            result=alerts_text,
            result_type="alerts",
            active_alerts=self._task.alerts,
            available_commands=AVAILABLE_COMMANDS,
            step_number=0,
            max_steps=self._task.max_steps,
            last_command_status="success",
            services_investigated=list(self._investigated),
            investigation_progress=0.0,
        )

    def step(self, action: IncidentAction, **kwargs: Any) -> IncidentObservation:
        if self._task is None:
            self.reset()

        if self._done:
            return self._terminal_observation(0.0, "Episode already finished.")

        self._state.step_count += 1
        raw = action.command.strip()

        if not raw:
            return self._obs(-0.01, "No command provided. Use one of the available commands.", "error", "error: empty command")

        # Penalty for repeated identical command
        step_reward = 0.0
        if raw == self._last_command:
            step_reward -= 0.02
        self._last_command = raw

        # --- Access control check (partial observability) ---
        # If a command targets a locked service, deny unless unlocked
        access_match = re.match(r'request_access\(["\']([^"\']+)["\']\)', raw)
        if access_match:
            service = access_match.group(1)
            if service in self._task.locked_services:
                self._unlocked_services.add(service)

        # Check if command targets a locked service ([\w-]+ handles hyphenated names)
        service_match = re.match(r'[\w-]+\(["\']([^"\']+)["\']', raw)
        cmd_name = raw.split("(")[0] if "(" in raw else ""
        if (
            service_match
            and cmd_name in ("search_logs", "get_metrics", "check_config")
            and service_match.group(1) in self._task.locked_services
            and service_match.group(1) not in self._unlocked_services
        ):
            return self._obs(
                -0.01,
                f"Access denied for '{service_match.group(1)}'. "
                f"Run request_access(\"{service_match.group(1)}\") first to get elevated access.",
                "error",
                "error: access denied",
            )

        # Execute the command via the simulator
        result = run_command(raw, self._task)

        # --- Track interventions ---
        if result.result_type == "intervention":
            intervention_key = f"{cmd_name}:{result.service_touched or 'unknown'}"
            self._interventions.append(intervention_key)
            # Small reward for correct intervention
            correct = self._task.correct_intervention
            if (
                (cmd_name == "restart_service" and result.service_touched == correct.get("restart"))
                or (cmd_name == "rollback_deploy" and result.service_touched == correct.get("rollback"))
            ):
                step_reward += 0.03
            return self._obs(step_reward, result.output, result.result_type, "success")

        # --- Diagnosis path ---
        if result.is_diagnosis:
            if result.diagnosis_payload is None:
                return self._obs(step_reward, result.output, result.result_type, "error")

            # Compute investigation outcome (decoupled from diagnosis text)
            outcome = self._compute_outcome()
            score = grade_diagnosis(
                result.diagnosis_payload, self._task, self._investigated, outcome
            )
            self._state.current_score = score
            self._state.root_cause_found = score >= 0.5
            self._done = True

            # Return correct answer as feedback (like reasoning_gym)
            feedback = f"Diagnosis graded. Score: {score:.2f}/1.00\n\n"
            feedback += f"=== Actual Root Cause ===\n{self._task.root_cause.get('summary', 'N/A')}\n"
            feedback += f"=== Affected Services ===\n{', '.join(self._task.affected_services)}\n"
            feedback += f"=== Investigation Summary ===\n"
            feedback += f"Services investigated: {len(self._investigated)}\n"
            feedback += f"Key evidence found: {len(self._evidence_found)}\n"
            feedback += f"Red herrings visited: {len(self._red_herrings_visited)}\n"
            feedback += f"Investigation efficiency: {self._state.step_count}/{self._task.max_steps} steps used"

            return self._terminal_observation(score, feedback)

        # --- Error path ---
        if result.result_type == "error":
            step_reward -= 0.01
            return self._obs(step_reward, result.output, "error", "error: malformed or unknown command")

        # --- Normal investigation ---
        if result.service_touched and result.service_touched not in self._investigated:
            self._investigated.add(result.service_touched)
            if result.service_touched in self._task.affected_services:
                step_reward += 0.01
            elif result.service_touched in self._task.red_herrings:
                self._red_herrings_visited.add(result.service_touched)
                step_reward -= 0.005

        # Track red herrings even if already investigated
        if result.service_touched and result.service_touched in self._task.red_herrings:
            self._red_herrings_visited.add(result.service_touched)

        if result.is_key_evidence and result.output not in self._evidence_found:
            self._evidence_found.add(result.output[:80])
            step_reward += 0.01

        self._cumulative_reward += step_reward

        # Update state outcome metrics
        self._state.services_investigated_count = len(self._investigated)
        self._state.evidence_found_count = len(self._evidence_found)
        self._state.red_herrings_visited_count = len(self._red_herrings_visited)

        # Max-steps timeout
        if self._state.step_count >= self._task.max_steps:
            self._done = True
            return self._terminal_observation(
                -0.05,
                "Maximum investigation steps reached without a diagnosis. "
                "Episode terminated with penalty.",
            )

        return self._obs(step_reward, result.output, result.result_type, "success")

    @property
    def state(self) -> IncidentState:
        return self._state

    # ------------------------------------------------------------------
    # Outcome computation (decoupled from reward — inspired by carla_env)
    # ------------------------------------------------------------------

    def _compute_outcome(self) -> dict[str, Any]:
        """
        Compute investigation outcome metrics independently of diagnosis text.
        Used by the grader for investigation-quality bonuses.
        """
        if self._task is None:
            raise RuntimeError("Environment not initialized. Call reset() first.")
        affected_investigated = self._investigated & set(self._task.affected_services)
        return {
            "services_investigated": sorted(self._investigated),
            "evidence_found": list(self._evidence_found),
            "red_herrings_visited": list(self._red_herrings_visited),
            "interventions_attempted": list(self._interventions),
            "investigation_efficiency": round(
                self._state.step_count / self._task.max_steps, 3
            ),
            "causal_chain_traced": len(affected_investigated) >= 2,
            "affected_coverage": round(
                len(affected_investigated) / max(1, len(self._task.affected_services)), 3
            ),
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _investigation_progress(self) -> float:
        if self._task is None:
            return 0.0
        total_services = len(self._task.services)
        if total_services == 0:
            return 0.0
        return round(min(1.0, len(self._investigated) / total_services), 2)

    @staticmethod
    def _clamp_reward(reward: float) -> float:
        """Clamp reward to strict (0, 1) — validator rejects 0.0 and 1.0."""
        return round(min(0.99, max(0.01, reward)), 4)

    def _obs(
        self,
        reward: float,
        result: str,
        result_type: str,
        status: str,
    ) -> IncidentObservation:
        if self._task is None:
            raise RuntimeError("Environment not initialized. Call reset() first.")
        return IncidentObservation(
            done=False,
            reward=self._clamp_reward(reward),
            task_id=self._task.task_id,
            task_description=self._task.description,
            result=result,
            result_type=result_type,
            active_alerts=[],
            available_commands=[],
            step_number=self._state.step_count,
            max_steps=self._task.max_steps,
            last_command_status=status,
            services_investigated=sorted(self._investigated),
            investigation_progress=self._investigation_progress(),
        )

    def _terminal_observation(self, reward: float, result: str) -> IncidentObservation:
        if self._task is None:
            raise RuntimeError("Environment not initialized. Call reset() first.")
        return IncidentObservation(
            done=True,
            reward=self._clamp_reward(reward),
            task_id=self._task.task_id,
            task_description=self._task.description,
            result=result,
            result_type="info",
            active_alerts=[],
            available_commands=[],
            step_number=self._state.step_count,
            max_steps=self._task.max_steps,
            last_command_status="success",
            services_investigated=sorted(self._investigated),
            investigation_progress=self._investigation_progress(),
        )
