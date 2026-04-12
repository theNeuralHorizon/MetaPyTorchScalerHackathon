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
        return handler(args, task)
    except Exception as exc:  # noqa: BLE001
        return CommandResult(output=f"Error executing {cmd}: {exc}", result_type="error")


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------

import time
import random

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

    # Simulate network latency and noise
    time.sleep(0.5)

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

    # Simulate latency
    time.sleep(0.3)

    if metric:
        val = svc_metrics.get(metric)
        if val is None:
            avail = ", ".join(sorted(svc_metrics))
            return CommandResult(
                output=f"Metric '{metric}' not found for {service}. Available: {avail}",
                result_type="error",
            )
        text = f"=== {service} / {metric} ===\n{_fmt_dict(val) if isinstance(val, dict) else _fmt_list(val) if isinstance(val, list) else val}"
    else:
        text = f"=== Metrics for {service} ===\n"
        for m, val in svc_metrics.items():
             text += f"\n-- {m} --\n{_fmt_dict(val) if isinstance(val, dict) else _fmt_list(val) if isinstance(val, list) else val}"

    is_key = any(kw.lower() in text.lower() for kw in task.key_evidence_keywords)
    return CommandResult(output=text, result_type="metrics", service_touched=service, is_key_evidence=is_key)

def _get_metrics_window(args: list[str], task: Task) -> CommandResult:
    if len(args) < 4:
        return CommandResult(output='Usage: get_metrics_window("service", "metric", "start_time", "end_time")', result_type="error")
    # For now, just return get_metrics but let agent think it used time window
    return _get_metrics([args[0], args[1]], task)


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

def _query_topology(args: list[str], task: Task) -> CommandResult:
    if len(args) < 1:
        return CommandResult(output='Usage: query_topology("service")', result_type="error")
    service = args[0]
    
    # dependencies defines downstream (what this service calls)
    downstream = task.dependencies.get(service)
    
    if downstream is None and service not in [s["name"] for s in task.services]:
        available = ", ".join(sorted([s["name"] for s in task.services]))
        return CommandResult(output=f"Service '{service}' not found. Available: {available}", result_type="error")
    
    downstream = downstream or []
    upstream = [s for s, d in task.dependencies.items() if service in d]
    
    text = f"=== Topology for {service} ===\n"
    text += f"Upstream (Calling this service):\n{_fmt_list(upstream) if upstream else '  (none)'}\n\n"
    text += f"Downstream (Called by this service):\n{_fmt_list(downstream) if downstream else '  (none)'}"
    
    time.sleep(0.5)
    return CommandResult(output=text, result_type="topology", service_touched=service)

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
    time.sleep(0.2)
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
    return _query_topology(args, task)


def _diagnose(args: list[str], task: Task) -> CommandResult:
    """
    diagnose()
    No arguments needed anymore, graded solely on investigation payload.
    """
    return CommandResult(
        output="Diagnosis submitted. Grading based on investigation trace...",
        result_type="diagnosis",
        is_diagnosis=True,
        diagnosis_payload={},
    )


# ---------------------------------------------------------------------------
# Handler registry
# ---------------------------------------------------------------------------

_HANDLERS: dict[str, Any] = {
    "search_logs": _search_logs,
    "get_metrics": _get_metrics,
    "get_metrics_window": _get_metrics_window,
    "check_config": _check_config,
    "trace_request": _trace_request,
    "list_services": _list_services,
    "get_alerts": _get_alerts,
    "check_dependencies": _check_dependencies,
    "query_topology": _query_topology,
    "diagnose": _diagnose,
}
