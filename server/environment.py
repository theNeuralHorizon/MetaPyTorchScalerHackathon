"""
Core IncidentEnvironment – implements OpenEnv's Environment protocol.

Handles reset, step, and state.  All heavy lifting (command parsing, data
lookup, grading) is delegated to ``simulator`` and ``graders``.
"""
from __future__ import annotations

import uuid
from typing import Any

from openenv.core import Environment

from models import IncidentAction, IncidentObservation, IncidentState
from .graders import grade_diagnosis
from .simulator import execute as run_command
from .tasks.base import Task

# Lazy task loaders
_TASK_LOADERS: dict[str, Any] = {
    "easy_db_timeout": lambda: __import__(
        "server.tasks.easy_db_timeout", fromlist=["get_task"]
    ).get_task(),
    "medium_config_drift": lambda: __import__(
        "server.tasks.medium_config_drift", fromlist=["get_task"]
    ).get_task(),
    "hard_phantom_deploy": lambda: __import__(
        "server.tasks.hard_phantom_deploy", fromlist=["get_task"]
    ).get_task(),
}

TASK_IDS: list[str] = list(_TASK_LOADERS)

AVAILABLE_COMMANDS: list[str] = [
    'search_logs("service", "query")',
    'get_metrics("service", "metric")',
    'get_metrics_window("service", "metric", "start_time", "end_time")',
    'check_config("service")',
    'trace_request("request_id")',
    'list_services()',
    'get_alerts()',
    'check_dependencies("service")',
    'query_topology("service")',
    'diagnose()',
]


def _load_task(task_id: str) -> Task:
    loader = _TASK_LOADERS.get(task_id)
    if loader is None:
        raise ValueError(f"Unknown task_id '{task_id}'. Available: {', '.join(TASK_IDS)}")
    return loader()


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
        self._investigated = set()
        self._evidence_found = set()
        self._red_herrings_visited = set()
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
            reward=0.0,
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
            # Auto-reset with default task if step called before reset
            # (happens in HTTP mode where each request gets a fresh instance)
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

        # Resource penalty for excessive observation
        if raw.startswith("search_logs") or raw.startswith("get_metrics"):
            step_reward -= 0.01

        # Execute the command via the simulator
        result = run_command(raw, self._task)

        # --- Diagnosis path ---
        if result.is_diagnosis:
            outcome_dict = self._compute_outcome()
            score = grade_diagnosis(outcome_dict, self._task)
            self._state.current_score = score
            self._state.root_cause_found = score >= 0.5
            self._done = True
            return self._terminal_observation(
                score,
                f"Diagnosis graded. Score: {score:.2f}/1.00",
            )

        # --- Error path ---
        if result.result_type == "error":
            step_reward -= 0.01
            return self._obs(step_reward, result.output, "error", "error: malformed or unknown command")

        # --- Normal investigation ---
        if result.service_touched and result.service_touched not in self._investigated:
            self._investigated.add(result.service_touched)
            if result.service_touched in self._task.affected_services:
                step_reward += 0.01  # Small reward for investigating affected service
            elif result.service_touched in self._task.red_herrings:
                self._red_herrings_visited.add(result.service_touched)
                step_reward -= 0.005  # Tiny penalty for chasing red herrings

        # Always check if an already-investigated service was a red herring anyway (e.g. from traces)
        if result.service_touched and result.service_touched in self._task.red_herrings:
            self._red_herrings_visited.add(result.service_touched)

        if result.is_key_evidence and result.output not in self._evidence_found:
            self._evidence_found.add(result.output[:80])
            step_reward += 0.01  # Small reward for finding key evidence

        self._cumulative_reward += step_reward
        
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
    # Internal helpers
    # ------------------------------------------------------------------

    def _compute_outcome(self) -> dict[str, Any]:
        return {
            "services_investigated": list(self._investigated),
            "evidence_found": list(self._evidence_found),
            "red_herrings_visited": list(self._red_herrings_visited)
        }

    def _investigation_progress(self) -> float:
        if self._task is None:
            return 0.0
        # Count ALL investigated services / ALL available services.
        # Does NOT reveal which services are affected (no information leak).
        total_services = len(self._task.services)
        if total_services == 0:
            return 0.0
        return round(min(1.0, len(self._investigated) / total_services), 2)

    def _obs(
        self,
        reward: float,
        result: str,
        result_type: str,
        status: str,
    ) -> IncidentObservation:
        assert self._task is not None
        return IncidentObservation(
            done=False,
            reward=round(reward, 4),
            task_id=self._task.task_id,
            task_description=self._task.description,
            result=result,
            result_type=result_type,
            active_alerts=[],  # Only sent on reset; agents should use get_alerts()
            available_commands=[],  # Only sent on reset; static list
            step_number=self._state.step_count,
            max_steps=self._task.max_steps,
            last_command_status=status,
            services_investigated=sorted(self._investigated),
            investigation_progress=self._investigation_progress(),
        )

    def _terminal_observation(self, reward: float, result: str) -> IncidentObservation:
        assert self._task is not None
        return IncidentObservation(
            done=True,
            reward=round(reward, 4),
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
