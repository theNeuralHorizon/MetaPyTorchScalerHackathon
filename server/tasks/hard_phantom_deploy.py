"""
Task 3 (Hard): Phantom Deployment Corruption
=============================================
Intermittent 503 errors affecting ~8% of requests.  A partial rollback left
node-2 running an incompatible code version.  3 red herrings and the need
to trace requests to the specific failing node make this genuinely hard.

Root cause:
  Deployment v2.1.0-rc1 was partially rolled back.  node-2 rollback timed
  out → running corrupt/incompatible code.  Load balancer health checks pass
  (health endpoint works, business logic broken).

Red herrings:
  1. node-3 high CPU from a scheduled cron batch job
  2. payment-service increased latency (consequence of retried requests)
  3. DNS TTL change (looks suspicious, completely unrelated)
"""
from __future__ import annotations

from .base import RubricItem, Task


def get_task() -> Task:
    return Task(
        task_id="hard_phantom_deploy",
        difficulty="hard",
        description=(
            "PRODUCTION ALERT: Intermittent 503 errors affecting ~8% of requests "
            "for the last 2 hours. Extremely hard to reproduce – some requests "
            "succeed, some fail with cryptic internal errors. node-3 CPU at 95%. "
            "payment-service latency elevated. A DNS TTL change was made 3 hours ago. "
            "Multiple teams investigating, no root cause found yet."
        ),
        max_steps=50,
        # ------------------------------------------------------------------
        # Service topology
        # ------------------------------------------------------------------
        services=[
            {
                "name": "load-balancer",
                "version": "2.3.0",
                "status": "degraded",
                "description": "L4/L7 load balancer with round-robin across 4 app nodes",
                "dependencies": ["node-1", "node-2", "node-3", "node-4"],
            },
            {
                "name": "node-1",
                "version": "2.0.3",
                "status": "healthy",
                "description": "Application server instance 1",
                "dependencies": ["api-service"],
            },
            {
                "name": "node-2",
                "version": "2.1.0-rc1",
                "status": "healthy",
                "description": "Application server instance 2 (NOTE: health check passing)",
                "dependencies": ["api-service"],
            },
            {
                "name": "node-3",
                "version": "2.0.3",
                "status": "warning",
                "description": "Application server instance 3 (high CPU from batch job)",
                "dependencies": ["api-service"],
            },
            {
                "name": "node-4",
                "version": "2.0.3",
                "status": "healthy",
                "description": "Application server instance 4",
                "dependencies": ["api-service"],
            },
            {
                "name": "api-service",
                "version": "2.0.3",
                "status": "healthy",
                "description": "Shared API service layer",
                "dependencies": ["payment-service", "inventory-service", "postgres-db"],
            },
            {
                "name": "payment-service",
                "version": "1.4.2",
                "status": "degraded",
                "description": "Payment processing gateway",
                "dependencies": ["stripe-api"],
            },
            {
                "name": "inventory-service",
                "version": "2.1.0",
                "status": "healthy",
                "description": "Inventory and stock management",
                "dependencies": ["postgres-db"],
            },
            {
                "name": "postgres-db",
                "version": "15.4",
                "status": "healthy",
                "description": "Primary database, schema version v45",
                "dependencies": [],
            },
            {
                "name": "deployment-service",
                "version": "3.0.1",
                "status": "healthy",
                "description": "CI/CD deployment orchestrator – manages rolling deployments",
                "dependencies": ["node-1", "node-2", "node-3", "node-4"],
            },
            {
                "name": "dns-service",
                "version": "1.0.0",
                "status": "healthy",
                "description": "Internal DNS resolution service",
                "dependencies": [],
            },
            {
                "name": "stripe-api",
                "version": "external",
                "status": "healthy",
                "description": "External Stripe payment API",
                "dependencies": [],
            },
        ],
        dependencies={
            "load-balancer": ["node-1", "node-2", "node-3", "node-4"],
            "node-1": ["api-service"],
            "node-2": ["api-service"],
            "node-3": ["api-service"],
            "node-4": ["api-service"],
            "api-service": ["payment-service", "inventory-service", "postgres-db"],
            "payment-service": ["stripe-api"],
            "inventory-service": ["postgres-db"],
            "postgres-db": [],
            "deployment-service": ["node-1", "node-2", "node-3", "node-4"],
            "dns-service": [],
            "stripe-api": [],
        },
        # ------------------------------------------------------------------
        # Alerts
        # ------------------------------------------------------------------
        alerts=[
            {
                "id": "alert-201",
                "severity": "critical",
                "service": "load-balancer",
                "message": "503 error rate 8.2% (threshold: 1%)",
                "timestamp": "2026-04-01T10:15:00Z",
                "duration_minutes": 120,
            },
            {
                "id": "alert-202",
                "severity": "high",
                "service": "node-3",
                "message": "CPU usage 95% (threshold: 80%)",
                "timestamp": "2026-04-01T10:30:00Z",
                "duration_minutes": 105,
            },
            {
                "id": "alert-203",
                "severity": "medium",
                "service": "payment-service",
                "message": "Latency p99 increased 40% above baseline",
                "timestamp": "2026-04-01T10:45:00Z",
                "duration_minutes": 90,
            },
        ],
        # ------------------------------------------------------------------
        # Logs
        # ------------------------------------------------------------------
        logs={
            "load-balancer": [
                "[INFO]  2026-04-01T08:00:00Z  Load balancer started, 4 backends: node-1,2,3,4",
                "[INFO]  2026-04-01T08:00:01Z  Health checks: all 4 nodes PASSING",
                "[WARN]  2026-04-01T10:15:00Z  503 error rate 8.2% – alerting",
                "[ERROR] 2026-04-01T10:15:05Z  node-2 returned 503 for request req-h1i2j3",
                "[INFO]  2026-04-01T10:15:06Z  node-1 returned 200 for request req-k4l5m6",
                "[ERROR] 2026-04-01T10:15:10Z  node-2 returned 503 for request req-n7o8p9",
                "[INFO]  2026-04-01T10:15:11Z  node-4 returned 200 for request req-q1r2s3",
                "[ERROR] 2026-04-01T10:20:00Z  node-2 returned 503 for request req-t4u5v6",
                "[INFO]  2026-04-01T10:20:01Z  node-3 returned 200 for request req-w7x8y9 (slow: 2100ms)",
                "[INFO]  2026-04-01T10:30:00Z  Health checks: all 4 nodes still PASSING",
                "[WARN]  2026-04-01T11:00:00Z  503 rate steady at ~8%, pattern: all 503s from node-2",
            ],
            "node-1": [
                "[INFO]  2026-04-01T08:00:00Z  Application v2.0.3 started, schema v45 validated",
                "[INFO]  2026-04-01T10:15:00Z  Request handled successfully (28ms)",
                "[INFO]  2026-04-01T10:30:00Z  Health check OK – version 2.0.3",
                "[INFO]  2026-04-01T11:00:00Z  All requests processing normally",
            ],
            "node-2": [
                "[INFO]  2026-04-01T08:12:00Z app: version=2.1.0-rc1 pid=1 startup=complete",
                "[WARN]  2026-04-01T08:12:01Z schema: check=fail expected_v=47 actual_v=45 migration_applied=false",
                "[ERROR] 2026-04-01T08:12:01Z SchemaVersionError: expected=v47 got=v45 table=user_preferences action=abort_query",
                "[WARN]  2026-04-01T08:12:02Z app: mode=degraded healthy_endpoints=[/health,/status] failing_endpoints=[/api/*]",
                "[INFO]  2026-04-01T08:12:03Z healthcheck: GET /health status=200 latency_ms=2",
                "[ERROR] 2026-04-01T10:15:05Z db.query: error=column_not_found column=user_preferences_v2 schema_required=v47 schema_actual=v45",
                "[ERROR] 2026-04-01T10:15:10Z request: path=/api/orders status=503 error=schema_version_mismatch duration_ms=12",
                "[ERROR] 2026-04-01T10:20:00Z db.query: error=column_not_found column=user_preferences_v2 request_id=req-t4u5v6",
                "[ERROR] 2026-04-01T10:30:00Z request: path=/api/users status=503 healthcheck_status=200 error=business_logic_fail",
                "[INFO]  2026-04-01T10:30:01Z healthcheck: GET /health status=200 latency_ms=2 schema_check=disabled",
            ],
            "node-3": [
                "[INFO]  2026-04-01T08:00:00Z app: version=2.0.3 pid=1 schema_v=45 startup=complete",
                "[INFO]  2026-04-01T10:00:00Z scheduler: job=daily-report-generation trigger=cron schedule='0 10 * * *' status=started",
                "[WARN]  2026-04-01T10:00:01Z system: cpu_pct=85 process=daily-report-generation pid=4821 expected=true",
                "[INFO]  2026-04-01T10:15:00Z request: path=/api/users status=200 latency_ms=1800 note=cpu_contention",
                "[INFO]  2026-04-01T10:30:00Z scheduler: job=daily-report-generation progress_pct=60 cpu_pct=92",
                "[INFO]  2026-04-01T11:00:00Z scheduler: job=daily-report-generation status=completed duration_s=3600 cpu_normalizing=true",
                "[INFO]  2026-04-01T11:00:01Z app: version=2.0.3 requests_ok=true error_rate=0.0",
            ],
            "node-4": [
                "[INFO]  2026-04-01T08:00:00Z  Application v2.0.3 started, schema v45 validated",
                "[INFO]  2026-04-01T10:15:00Z  Request handled successfully (25ms)",
                "[INFO]  2026-04-01T10:30:00Z  Health check OK – version 2.0.3",
            ],
            "deployment-service": [
                "[INFO]  2026-04-01T08:05:00Z deploy: action=start version=v2.1.0-rc1 trigger=ci-bot pr=847 strategy=rolling",
                "[INFO]  2026-04-01T08:06:00Z deploy: rolling_order=[node-1,node-2,node-3,node-4] batch_size=1",
                "[INFO]  2026-04-01T08:07:00Z deploy.node: node=node-1 version=v2.1.0-rc1 status=complete duration_s=55",
                "[INFO]  2026-04-01T08:08:00Z deploy.node: node=node-2 version=v2.1.0-rc1 status=complete duration_s=48",
                "[ERROR] 2026-04-01T08:09:00Z ci: pipeline=integration_tests version=v2.1.0-rc1 status=FAILED exit_code=1",
                "[WARN]  2026-04-01T08:09:01Z rollback: action=initiated from=v2.1.0-rc1 to=v2.0.3 reason=ci_failure",
                "[INFO]  2026-04-01T08:10:00Z rollback.node: node=node-1 to=v2.0.3 status=COMPLETE duration_s=42",
                "[WARN]  2026-04-01T08:11:00Z rollback.node: node=node-2 to=v2.0.3 status=TIMED_OUT timeout_s=60",
                "[ERROR] 2026-04-01T08:11:01Z rollback: node=node-2 error=timeout running_version=v2.1.0-rc1 action=manual_intervention_required",
                "[INFO]  2026-04-01T08:12:00Z rollback.node: node=node-3 to=v2.0.3 status=COMPLETE note=not_yet_upgraded",
                "[INFO]  2026-04-01T08:12:01Z rollback.node: node=node-4 to=v2.0.3 status=COMPLETE note=not_yet_upgraded",
                "[WARN]  2026-04-01T08:12:02Z rollback: summary nodes_ok=3 nodes_failed=1 failed=[node-2] overall=PARTIAL",
                "[INFO]  2026-04-01T08:12:03Z healthcheck: node=node-2 endpoint=/health status=200 version_check=disabled",
                "[ERROR] 2026-04-01T08:12:04Z deploy.config: health_check_mode=http_only schema_validation=disabled version_pin=disabled",
            ],
            "api-service": [
                "[INFO]  2026-04-01T08:00:00Z  api-service started, DB connected, schema v45",
                "[INFO]  2026-04-01T10:15:00Z  Processing requests normally",
            ],
            "payment-service": [
                "[INFO]  2026-04-01T08:00:00Z payment: startup stripe_api=connected status=healthy pid=1",
                "[WARN]  2026-04-01T10:20:00Z payment: req_per_sec=340 normal=280 delta_pct=21.4 source=upstream_retries",
                "[WARN]  2026-04-01T10:20:01Z payment: latency_p99_ms=420 normal_ms=300 elevated=true",
                "[INFO]  2026-04-01T10:20:02Z payment: load_analysis retry_ratio=0.18 unique_requests=280 retried_requests=60",
                "[INFO]  2026-04-01T10:30:00Z payment: errors=0 status=healthy throughput_elevated=true cause=upstream_retries",
            ],
            "inventory-service": [
                "[INFO]  2026-04-01T08:00:00Z  inventory-service started, DB connected",
                "[INFO]  2026-04-01T10:30:00Z  All operations nominal",
            ],
            "postgres-db": [
                "[INFO]  2026-04-01T08:00:00Z  PostgreSQL 15.4 started, schema version v45",
                "[INFO]  2026-04-01T08:00:01Z  Last migration applied: v45 (2026-03-28)",
                "[INFO]  2026-04-01T08:00:02Z  Migration v47 exists but NOT applied (requires v2.1.0 release)",
                "[INFO]  2026-04-01T10:30:00Z  Database healthy, 89 active connections, no errors",
            ],
            "dns-service": [
                "[INFO]  2026-04-01T07:00:00Z  DNS TTL updated from 300s to 60s for *.internal domain",
                "[INFO]  2026-04-01T07:00:01Z  Change ticket: NET-1122, purpose: faster failover",
                "[INFO]  2026-04-01T10:30:00Z  DNS resolution normal, no lookup failures",
            ],
        },
        # ------------------------------------------------------------------
        # Metrics
        # ------------------------------------------------------------------
        metrics={
            "load-balancer": {
                "error_rate_503": {
                    "current": "8.2%", "normal": "0.1%", "trend": "steady for 2 hours",
                    "history_5m": ["8.1%", "8.3%", "8.0%", "8.2%", "8.2%"],
                    "collected_at": "2026-04-01T10:45:00Z",
                },
                "requests_per_sec": {"current": "1,450", "normal": "1,400"},
                "per_node_error_rate": {
                    "node-1": "0.0%",
                    "node-2": "32.8%",
                    "node-3": "0.0%",
                    "node-4": "0.0%",
                    "note": "ALL 503 errors originate from node-2 (round-robin means ~25% of traffic hits node-2, 32.8% of those fail)",
                },
            },
            "node-1": {
                "version": {"current": "2.0.3"},
                "cpu_percent": {"current": "35%", "normal": "30%"},
                "error_rate": {"current": "0.0%"},
            },
            "node-2": {
                "version": {"current": "2.1.0-rc1", "expected": "2.0.3", "MISMATCH": True},
                "cpu_percent": {"current": "28%", "normal": "30%"},
                "error_rate": {
                    "current": "32.8%", "normal": "0.1%", "note": "business logic fails, health check OK",
                    "history_5m": ["32.5%", "33.1%", "32.8%", "32.6%", "32.8%"],
                    "collected_at": "2026-04-01T10:45:00Z",
                },
                "health_check": {"current": "PASSING", "note": "health endpoint does NOT validate schema version"},
            },
            "node-3": {
                "version": {"current": "2.0.3"},
                "cpu_percent": {"current": "95%", "normal": "30%", "note": "scheduled batch job running (daily cron)"},
                "error_rate": {"current": "0.0%", "note": "requests slow but succeed"},
            },
            "node-4": {
                "version": {"current": "2.0.3"},
                "cpu_percent": {"current": "32%", "normal": "30%"},
                "error_rate": {"current": "0.0%"},
            },
            "payment-service": {
                "latency_p99": {"current": "420ms", "normal": "300ms", "note": "elevated from retried requests, not an error"},
                "requests_per_sec": {"current": "340", "normal": "280", "note": "increase from client retries after 503s"},
                "error_rate": {"current": "0.1%", "normal": "0.1%"},
            },
            "deployment-service": {
                "last_deploy": {
                    "version": "2.1.0-rc1",
                    "status": "ROLLED_BACK",
                    "timestamp": "2026-04-01T08:05:00Z",
                    "rollback_status": {
                        "node-1": "COMPLETE",
                        "node-2": "TIMED_OUT",
                        "node-3": "COMPLETE",
                        "node-4": "COMPLETE",
                    },
                },
            },
            "postgres-db": {
                "schema_version": {"current": "v45", "note": "v47 migration NOT applied (for v2.1.0-rc1)"},
                "connections_active": {"current": "89", "normal": "85"},
            },
        },
        # ------------------------------------------------------------------
        # Configs
        # ------------------------------------------------------------------
        configs={
            "load-balancer": {
                "algorithm": "round-robin",
                "backends": ["node-1:8080", "node-2:8080", "node-3:8080", "node-4:8080"],
                "health_check_path": "/health",
                "health_check_interval_s": 10,
                "note": "Health check only validates HTTP 200 on /health, does NOT check app version",
                "last_changed": "2026-03-25T10:00:00Z",
            },
            "node-1": {"version": "2.0.3", "schema_version": "v45", "status": "running"},
            "node-2": {
                "version": "2.1.0-rc1",
                "schema_version": "v47 (REQUIRED but NOT in database)",
                "status": "running (degraded – schema mismatch)",
                "rollback_status": "TIMED_OUT",
                "note": "This node was not successfully rolled back from v2.1.0-rc1 to v2.0.3",
            },
            "node-3": {"version": "2.0.3", "schema_version": "v45", "status": "running", "batch_job": "daily-report-generation (cron: 0 10 * * *)"},
            "node-4": {"version": "2.0.3", "schema_version": "v45", "status": "running"},
            "deployment-service": {
                "last_deploy_version": "2.1.0-rc1",
                "rollback_initiated": "2026-04-01T08:09:01Z",
                "rollback_results": {
                    "node-1": "complete",
                    "node-2": "TIMED_OUT",
                    "node-3": "complete",
                    "node-4": "complete",
                },
                "current_target_version": "2.0.3",
                "note": "node-2 rollback timed out – manual intervention required",
            },
            "dns-service": {
                "ttl_change": {
                    "old_ttl": 300,
                    "new_ttl": 60,
                    "change_time": "2026-04-01T07:00:00Z",
                    "ticket": "NET-1122",
                    "reason": "Faster failover for disaster recovery",
                },
                "note": "DNS change is unrelated to the 503 errors",
            },
            "postgres-db": {
                "schema_version": "v45",
                "pending_migrations": ["v46", "v47"],
                "note": "v47 adds column 'user_preferences_v2' needed by v2.1.0-rc1",
            },
        },
        # ------------------------------------------------------------------
        # Traces
        # ------------------------------------------------------------------
        traces={
            "req-h1i2j3": [
                {"span_id": "span-201", "service": "load-balancer", "operation": "route", "status": "error", "duration_ms": 45, "target": "node-2"},
                {"span_id": "span-202", "service": "node-2", "operation": "handle_request", "status": "error", "duration_ms": 12, "error": "InternalError: incompatible schema version v47 vs v45"},
            ],
            "req-k4l5m6": [
                {"span_id": "span-203", "service": "load-balancer", "operation": "route", "status": "ok", "duration_ms": 32, "target": "node-1"},
                {"span_id": "span-204", "service": "node-1", "operation": "handle_request", "status": "ok", "duration_ms": 28},
                {"span_id": "span-205", "service": "api-service", "operation": "process", "status": "ok", "duration_ms": 22},
            ],
            "req-n7o8p9": [
                {"span_id": "span-206", "service": "load-balancer", "operation": "route", "status": "error", "duration_ms": 38, "target": "node-2"},
                {"span_id": "span-207", "service": "node-2", "operation": "handle_request", "status": "error", "duration_ms": 8, "error": "SchemaVersionError: column 'user_preferences_v2' not found"},
            ],
            "req-q1r2s3": [
                {"span_id": "span-208", "service": "load-balancer", "operation": "route", "status": "ok", "duration_ms": 29, "target": "node-4"},
                {"span_id": "span-209", "service": "node-4", "operation": "handle_request", "status": "ok", "duration_ms": 25},
            ],
            "req-t4u5v6": [
                {"span_id": "span-210", "service": "load-balancer", "operation": "route", "status": "error", "duration_ms": 41, "target": "node-2"},
                {"span_id": "span-211", "service": "node-2", "operation": "handle_request", "status": "error", "duration_ms": 10, "error": "InternalError: schema mismatch – expected v47, database has v45"},
            ],
            "req-w7x8y9": [
                {"span_id": "span-212", "service": "load-balancer", "operation": "route", "status": "ok", "duration_ms": 2150, "target": "node-3"},
                {"span_id": "span-213", "service": "node-3", "operation": "handle_request", "status": "ok", "duration_ms": 2100, "note": "slow due to CPU contention from batch job"},
            ],
        },
        # ------------------------------------------------------------------
        # Ground truth & grading
        # ------------------------------------------------------------------
        root_cause={
            "summary": (
                "A deployment of v2.1.0-rc1 was partially rolled back after CI "
                "failure. node-2 rollback timed out, leaving it running v2.1.0-rc1 "
                "which requires schema v47 (database is at v45). The load balancer "
                "health check only validates /health HTTP 200 and does not check "
                "application version or schema compatibility, so node-2 continues "
                "receiving ~25% of traffic. All requests routed to node-2 fail with "
                "SchemaVersionError."
            ),
            "key_facts": [
                "node-2 running v2.1.0-rc1 (others on v2.0.3)",
                "rollback to v2.0.3 timed out on node-2",
                "schema v47 required by v2.1.0-rc1 but not applied (db at v45)",
                "health check does not validate business logic or schema",
            ],
        },
        grading_rubric=[
            RubricItem(
                field="root_cause",
                keywords=["rollback", "failed rollback", "timed out", "partial rollback", "rollback timed out", "node-2 rollback"],
                weight=0.35,
                coverage_services=["deployment-service", "node-2"],
            ),
            RubricItem(
                field="root_cause",
                keywords=["version mismatch", "v2.1.0", "2.1.0-rc1", "wrong version", "incompatible version"],
                weight=0.10,
                coverage_services=["node-2"],
            ),
            RubricItem(
                field="root_cause",
                keywords=["node-2", "node 2"],
                weight=0.10,
            ),
            # Removed: node-3 "batch job/red herring" item — was teaching the answer.
            # Removed: payment "retry/symptom" item — was teaching the answer.
            # Red herrings handled by false-positive penalty in grader.
            RubricItem(
                field="affected_services",
                keywords=["deployment", "deploy"],
                weight=0.10,
            ),
            RubricItem(
                field="severity",
                keywords=["critical"],
                weight=0.05,
            ),
            RubricItem(
                field="remediation",
                keywords=["redeploy", "force rollback", "restart node-2", "deploy v2.0.3", "re-deploy", "manual rollback"],
                weight=0.175,
                coverage_services=["deployment-service"],
            ),
            RubricItem(
                field="remediation",
                keywords=["health check", "schema validation", "version check", "deep health", "business logic health"],
                weight=0.125,
                coverage_services=["load-balancer", "node-2"],
            ),
        ],
        affected_services=[
            "node-2",
            "deployment-service",
            "load-balancer",
        ],
        red_herrings=[
            "node-3",
            "payment-service",
            "dns-service",
        ],
        symptom_keywords=[
            "503",
            "SchemaVersionError",
            "incompatible schema",
            "v2.1.0-rc1",
            "rollback timed out",
            "column not found",
            "user_preferences_v2",
        ],
        key_evidence_keywords=[
            "TIMED_OUT",
            "rollback timed out",
            "node-2",
            "v2.1.0-rc1",
            "v2.0.3",
            "expected_v=47",
            "schema_required=v47",
            "schema v45",
            "schema_version_mismatch",
            "version_mismatch",
        ],
        locked_services=["deployment-service"],  # Requires access request
        correct_intervention={"rollback": "node-2"},
    )
