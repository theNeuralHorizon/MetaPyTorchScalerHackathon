"""
Command parser and data-lookup engine.

Parses the free-text command string issued by the agent, routes it to the
correct handler, and returns formatted results from the current task's static
data.  All data is pre-generated – the simulator performs string matching on
dicts, not live system calls.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .tasks.base import Task

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_CMD_RE = re.compile(
    r'^(?P<cmd>\w+)\((?P<args>.*)\)\s*$',
    re.DOTALL,
)

_STR_ARG_RE = re.compile(r'''['"]([^'"]*?)['"]''')


def _parse_command(raw: str) -> tuple[str, list[str]]:
    """Return ``(command_name, [arg1, arg2, ...])``.  Raises ValueError on junk."""
    raw = raw.strip()
    m = _CMD_RE.match(raw)
    if not m:
        raise ValueError(f"Malformed command: {raw!r}. Expected format: command_name(\"arg1\", \"arg2\")")
    cmd = m.group("cmd")
    args_str = m.group("args").strip()
    if not args_str:
        return cmd, []
    return cmd, _STR_ARG_RE.findall(args_str)


def _fmt_list(items: list[Any], *, indent: int = 2) -> str:
    pad = " " * indent
    return "\n".join(f"{pad}- {item}" for item in items)


def _fmt_dict(d: dict[str, Any], *, indent: int = 2) -> str:
    pad = " " * indent
    lines: list[str] = []
    for k, v in d.items():
        if isinstance(v, dict):
            lines.append(f"{pad}{k}:")
            lines.append(_fmt_dict(v, indent=indent + 2))
        elif isinstance(v, list):
            lines.append(f"{pad}{k}:")
            lines.append(_fmt_list(v, indent=indent + 2))
        else:
            lines.append(f"{pad}{k}: {v}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Result wrapper
# ---------------------------------------------------------------------------

@dataclass
class CommandResult:
    output: str
    result_type: str  # logs | metrics | config | trace | alerts | services | dependencies | diagnosis | error
    service_touched: str | None = None  # which service was investigated (for reward)
    is_key_evidence: bool = False  # if the output contains key evidence
    is_diagnosis: bool = False
    diagnosis_payload: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

MAX_OUTPUT_LENGTH = 8192  # Cap output to prevent unbounded text in RL training


def _truncate(text: str) -> str:
    """Truncate output if it exceeds MAX_OUTPUT_LENGTH."""
    if len(text) <= MAX_OUTPUT_LENGTH:
        return text
    return text[:MAX_OUTPUT_LENGTH] + f"\n... [truncated, {len(text)} chars total]"


def execute(raw_command: str, task: Task) -> CommandResult:
    """
    Parse *raw_command* and return a :class:`CommandResult` with the lookup
    output from *task*'s static data.
    """
    try:
        cmd, args = _parse_command(raw_command)
    except ValueError as exc:
        return CommandResult(output=str(exc), result_type="error")

    handler = _HANDLERS.get(cmd)
    if handler is None:
        avail = ", ".join(sorted(_HANDLERS))
        return CommandResult(
            output=f"Unknown command '{cmd}'. Available commands: {avail}",
            result_type="error",
        )

    try:
        result = handler(args, task)
        # Truncate output to prevent unbounded text
        result.output = _truncate(result.output)
        return result
    except Exception as exc:  # noqa: BLE001
        return CommandResult(output=f"Error executing {cmd}: {exc}", result_type="error")


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------

def _search_logs(args: list[str], task: Task) -> CommandResult:
    if len(args) < 1:
        return CommandResult(output="Usage: search_logs(\"service\", \"query\")", result_type="error")
    service = args[0]
    query = args[1].lower() if len(args) > 1 else ""

    entries = task.logs.get(service)
    if entries is None:
        available = ", ".join(sorted(task.logs))
        return CommandResult(
            output=f"Service '{service}' not found. Available: {available}",
            result_type="error",
        )

    if query:
        filtered = [e for e in entries if query in e.lower()]
    else:
        filtered = list(entries)

    if not filtered:
        text = f"No log entries matching '{query}' for {service}."
    else:
        text = f"=== Logs for {service}" + (f" (filter: '{query}')" if query else "") + f" ===\n"
        text += "\n".join(filtered)

    is_key = any(kw.lower() in "\n".join(filtered).lower() for kw in task.key_evidence_keywords)
    return CommandResult(output=text, result_type="logs", service_touched=service, is_key_evidence=is_key)


def _get_metrics(args: list[str], task: Task) -> CommandResult:
    if len(args) < 1:
        return CommandResult(output='Usage: get_metrics("service", "metric")', result_type="error")
    service = args[0]
    metric = args[1] if len(args) > 1 else ""

    svc_metrics = task.metrics.get(service)
    if svc_metrics is None:
        available = ", ".join(sorted(task.metrics))
        return CommandResult(output=f"No metrics for '{service}'. Available: {available}", result_type="error")

    if metric:
        val = svc_metrics.get(metric)
        if val is None:
            avail = ", ".join(sorted(svc_metrics))
            return CommandResult(
                output=f"Metric '{metric}' not found for {service}. Available: {avail}",
                result_type="error",
            )
        text = f"=== {service} / {metric} ===\n{_fmt_dict(val) if isinstance(val, dict) else val}"
    else:
        text = f"=== Metrics for {service} ===\n{_fmt_dict(svc_metrics)}"

    is_key = any(kw.lower() in text.lower() for kw in task.key_evidence_keywords)
    return CommandResult(output=text, result_type="metrics", service_touched=service, is_key_evidence=is_key)


def _check_config(args: list[str], task: Task) -> CommandResult:
    if len(args) < 1:
        return CommandResult(output='Usage: check_config("service")', result_type="error")
    service = args[0]

    cfg = task.configs.get(service)
    if cfg is None:
        available = ", ".join(sorted(task.configs))
        return CommandResult(output=f"No config for '{service}'. Available: {available}", result_type="error")

    text = f"=== Configuration: {service} ===\n{_fmt_dict(cfg)}"
    is_key = any(kw.lower() in text.lower() for kw in task.key_evidence_keywords)
    return CommandResult(output=text, result_type="config", service_touched=service, is_key_evidence=is_key)


def _trace_request(args: list[str], task: Task) -> CommandResult:
    if len(args) < 1:
        return CommandResult(output='Usage: trace_request("request_id")', result_type="error")
    req_id = args[0]

    spans = task.traces.get(req_id)
    if spans is None:
        available = ", ".join(sorted(task.traces))
        return CommandResult(
            output=f"Trace '{req_id}' not found. Available request IDs: {available}",
            result_type="error",
        )

    lines = [f"=== Trace: {req_id} ==="]
    for span in spans:
        status = span.get("status", "?")
        svc = span.get("service", "?")
        op = span.get("operation", "?")
        dur = span.get("duration_ms", "?")
        line = f"  [{status.upper()}] {svc}.{op} ({dur}ms)"
        if "error" in span:
            line += f"  ERROR: {span['error']}"
        if "note" in span:
            line += f"  NOTE: {span['note']}"
        if "target" in span:
            line += f"  → {span['target']}"
        lines.append(line)

    text = "\n".join(lines)
    touched = None
    for span in spans:
        if span.get("status") == "error":
            touched = span.get("service")
            break

    is_key = any(kw.lower() in text.lower() for kw in task.key_evidence_keywords)
    return CommandResult(output=text, result_type="trace", service_touched=touched, is_key_evidence=is_key)


def _list_services(args: list[str], task: Task) -> CommandResult:
    lines = ["=== Services ==="]
    for svc in task.services:
        name = svc["name"]
        ver = svc.get("version", "?")
        status = svc.get("status", "?")
        desc = svc.get("description", "")
        lines.append(f"  {name} (v{ver}) [{status}] – {desc}")
    return CommandResult(output="\n".join(lines), result_type="services")


def _get_alerts(args: list[str], task: Task) -> CommandResult:
    if not task.alerts:
        return CommandResult(output="No active alerts.", result_type="alerts")
    lines = ["=== Active Alerts ==="]
    for a in task.alerts:
        lines.append(
            f"  [{a['severity'].upper()}] {a['service']}: {a['message']} "
            f"(since {a['timestamp']}, {a.get('duration_minutes', '?')} min)"
        )
    return CommandResult(output="\n".join(lines), result_type="alerts")


def _check_dependencies(args: list[str], task: Task) -> CommandResult:
    if len(args) < 1:
        return CommandResult(output='Usage: check_dependencies("service")', result_type="error")
    service = args[0]

    deps = task.dependencies.get(service)
    if deps is None:
        available = ", ".join(sorted(task.dependencies))
        return CommandResult(output=f"Service '{service}' not found. Available: {available}", result_type="error")

    text = f"=== Dependencies of {service} ===\n"
    if deps:
        text += _fmt_list(deps)
    else:
        text += "  (no downstream dependencies)"

    # Also show who depends ON this service
    dependents = [s for s, d in task.dependencies.items() if service in d]
    if dependents:
        text += f"\n\n=== Services that depend on {service} ===\n"
        text += _fmt_list(dependents)

    return CommandResult(output=text, result_type="dependencies", service_touched=service)


def _diagnose(args: list[str], task: Task) -> CommandResult:
    """
    diagnose("root_cause", "affected_services", "severity", "remediation")

    affected_services can be comma-separated within the string.
    """
    if len(args) < 4:
        return CommandResult(
            output=(
                'Usage: diagnose("root_cause_description", '
                '"service1,service2", "severity", "remediation_steps")'
            ),
            result_type="error",
        )
    root_cause = args[0]
    affected_raw = args[1]
    severity = args[2]
    remediation = args[3]

    affected_services = [s.strip() for s in affected_raw.split(",")]

    payload: dict[str, Any] = {
        "root_cause": root_cause,
        "affected_services": affected_services,
        "severity": severity,
        "remediation": remediation,
    }
    return CommandResult(
        output="Diagnosis submitted. Grading...",
        result_type="diagnosis",
        is_diagnosis=True,
        diagnosis_payload=payload,
    )


# ---------------------------------------------------------------------------
# Intervention commands (Phase 2 — agents can take corrective actions)
# ---------------------------------------------------------------------------

def _restart_service(args: list[str], task: Task) -> CommandResult:
    """Restart a service. Awards bonus if the correct service is restarted."""
    if len(args) < 1:
        return CommandResult(output='Usage: restart_service("service")', result_type="error")
    service = args[0]

    known = [s["name"] for s in task.services]
    if service not in known:
        return CommandResult(output=f"Service '{service}' not found. Available: {', '.join(known)}", result_type="error")

    correct = task.correct_intervention.get("restart", "")
    if service == correct:
        text = f"=== Restarting {service} ===\nService restart initiated. Status: restarting...\nPrevious errors should clear within 30 seconds.\nRestart was the CORRECT intervention for this incident."
    else:
        text = f"=== Restarting {service} ===\nService restart initiated. Status: restarting...\nNote: {service} was healthy before restart — this may not address the root cause."

    return CommandResult(output=text, result_type="intervention", service_touched=service)


def _rollback_deploy(args: list[str], task: Task) -> CommandResult:
    """Rollback a service deployment. Awards bonus for correct rollback."""
    if len(args) < 1:
        return CommandResult(output='Usage: rollback_deploy("service")', result_type="error")
    service = args[0]

    known = [s["name"] for s in task.services]
    if service not in known:
        return CommandResult(output=f"Service '{service}' not found. Available: {', '.join(known)}", result_type="error")

    correct = task.correct_intervention.get("rollback", "")
    if service == correct:
        text = f"=== Rolling back {service} ===\nRollback initiated: reverting to previous stable version.\nDeploy state: rolling_back → complete.\nRollback was the CORRECT intervention for this incident."
    else:
        svc_info = next((s for s in task.services if s["name"] == service), {})
        version = svc_info.get("version", "unknown")
        text = f"=== Rolling back {service} ===\nNo pending rollback for {service} (current version: v{version} is the latest stable).\nRollback had no effect."

    return CommandResult(output=text, result_type="intervention", service_touched=service)


def _scale_service(args: list[str], task: Task) -> CommandResult:
    """Scale a service. Doesn't fix root cause but may reduce symptoms."""
    if len(args) < 1:
        return CommandResult(output='Usage: scale_service("service", "replicas")', result_type="error")
    service = args[0]
    replicas = args[1] if len(args) > 1 else "3"

    known = [s["name"] for s in task.services]
    if service not in known:
        return CommandResult(output=f"Service '{service}' not found. Available: {', '.join(known)}", result_type="error")

    text = (
        f"=== Scaling {service} ===\n"
        f"Replicas: 1 → {replicas}\n"
        f"Status: scaling in progress...\n"
        f"Note: Scaling may reduce symptoms but does not address the root cause.\n"
        f"If the root cause is a configuration or deployment issue, scaling will not help."
    )
    return CommandResult(output=text, result_type="intervention", service_touched=service)


def _request_access(args: list[str], task: Task) -> CommandResult:
    """Request elevated access to a locked service."""
    if len(args) < 1:
        return CommandResult(output='Usage: request_access("service")', result_type="error")
    service = args[0]

    known = [s["name"] for s in task.services]
    if service not in known:
        return CommandResult(output=f"Service '{service}' not found. Available: {', '.join(known)}", result_type="error")

    if service in task.locked_services:
        text = (
            f"=== Access Granted ===\n"
            f"Elevated access to {service} approved (incident response override).\n"
            f"You can now investigate {service} using search_logs, get_metrics, and check_config."
        )
    else:
        text = f"=== Access ===\n{service} is already accessible. No additional permissions needed."

    return CommandResult(output=text, result_type="access", service_touched=service)


# ---------------------------------------------------------------------------
# Handler registry
# ---------------------------------------------------------------------------

_HANDLERS: dict[str, Any] = {
    "search_logs": _search_logs,
    "get_metrics": _get_metrics,
    "check_config": _check_config,
    "trace_request": _trace_request,
    "list_services": _list_services,
    "get_alerts": _get_alerts,
    "check_dependencies": _check_dependencies,
    "diagnose": _diagnose,
    # Intervention commands (Phase 2)
    "restart_service": _restart_service,
    "rollback_deploy": _rollback_deploy,
    "scale_service": _scale_service,
    "request_access": _request_access,
}
