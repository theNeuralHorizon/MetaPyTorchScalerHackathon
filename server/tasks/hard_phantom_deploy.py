"""
Task 3 (Hard): Phantom Deployment Corruption
=============================================
Intermittent 503 errors affecting ~8% of requests.  A partial rollback left
node-2 running an incompatible code version.  3 red herrings and the need
to trace requests to the specific failing node make this genuinely hard.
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
        services=[
            {"name": "load-balancer", "version": "2.3.0", "status": "degraded", "description": "L4/L7 load balancer with round-robin", "dependencies": ["node-1", "node-2", "node-3", "node-4"]},
            {"name": "node-1", "version": "2.0.3", "status": "healthy", "description": "Application server instance 1", "dependencies": ["api-service"]},
            {"name": "node-2", "version": "2.1.0-rc1", "status": "healthy", "description": "Application server instance 2 (NOTE: health check passing)", "dependencies": ["api-service"]},
            {"name": "node-3", "version": "2.0.3", "status": "warning", "description": "Application server instance 3", "dependencies": ["api-service"]},
            {"name": "node-4", "version": "2.0.3", "status": "healthy", "description": "Application server instance 4", "dependencies": ["api-service"]},
            {"name": "api-service", "version": "2.0.3", "status": "healthy", "description": "Shared API service layer", "dependencies": ["payment-service", "inventory-service", "postgres-db"]},
            {"name": "payment-service", "version": "1.4.2", "status": "degraded", "description": "Payment gateway", "dependencies": ["stripe-api"]},
            {"name": "inventory-service", "version": "2.1.0", "status": "healthy", "description": "Inventory mgmt", "dependencies": ["postgres-db"]},
            {"name": "postgres-db", "version": "15.4", "status": "healthy", "description": "Primary database", "dependencies": []},
            {"name": "deployment-service", "version": "3.0.1", "status": "healthy", "description": "CI/CD deployment orchestrator", "dependencies": ["node-1", "node-2", "node-3", "node-4"]},
            {"name": "dns-service", "version": "1.0.0", "status": "healthy", "description": "Internal DNS", "dependencies": []},
            {"name": "stripe-api", "version": "external", "status": "healthy", "description": "Stripe API", "dependencies": []},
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
        logs={
            "load-balancer": [
                '{"timestamp": "2026-04-01T08:00:00Z", "level": "INFO", "message": "Load balancer started, 4 backends: node-1,2,3,4"}',
                '{"timestamp": "2026-04-01T08:00:01Z", "level": "INFO", "message": "Health checks: all 4 nodes PASSING"}',
                '{"timestamp": "2026-04-01T10:15:00Z", "level": "WARN", "message": "503 error rate 8.2% – alerting"}',
                '{"timestamp": "2026-04-01T10:15:05Z", "level": "ERROR", "message": "node-2 returned 503 for request req-h1i2j3"}',
                '{"timestamp": "2026-04-01T10:15:06Z", "level": "INFO", "message": "node-1 returned 200 for request req-k4l5m6"}',
                '{"timestamp": "2026-04-01T10:15:10Z", "level": "ERROR", "message": "node-2 returned 503 for request req-n7o8p9"}',
                '{"timestamp": "2026-04-01T10:15:11Z", "level": "INFO", "message": "node-4 returned 200 for request req-q1r2s3"}',
                '{"timestamp": "2026-04-01T10:20:00Z", "level": "ERROR", "message": "node-2 returned 503 for request req-t4u5v6"}',
                '{"timestamp": "2026-04-01T10:20:01Z", "level": "INFO", "message": "node-3 returned 200 for request req-w7x8y9 (slow: 2100ms)"}',
                '{"timestamp": "2026-04-01T10:30:00Z", "level": "INFO", "message": "Health checks: all 4 nodes still PASSING"}',
                '{"timestamp": "2026-04-01T11:00:00Z", "level": "WARN", "message": "503 rate steady at ~8%, pattern: all 503s from node-2"}',
            ],
            "node-1": [
                '{"timestamp": "2026-04-01T08:00:00Z", "level": "INFO", "message": "Application v2.0.3 started, schema v45 validated"}',
                '{"timestamp": "2026-04-01T10:15:00Z", "level": "INFO", "message": "Request handled successfully (28ms)"}',
                '{"timestamp": "2026-04-01T10:30:00Z", "level": "INFO", "message": "Health check OK – version 2.0.3"}',
            ],
            "node-2": [
                '{"timestamp": "2026-04-01T08:12:00Z", "level": "INFO", "message": "Application v2.1.0-rc1 started"}',
                '{"timestamp": "2026-04-01T08:12:01Z", "level": "WARN", "message": "Schema version check: expected v47 for v2.1.0-rc1, database has v45"}',
                '{"timestamp": "2026-04-01T08:12:01Z", "level": "ERROR", "message": "SchemaVersionError: expected v47, got v45 – migration not applied"}',
                '{"timestamp": "2026-04-01T08:12:02Z", "level": "WARN", "message": "Running in degraded mode – some endpoints will fail"}',
                '{"timestamp": "2026-04-01T08:12:03Z", "level": "INFO", "message": "Health endpoint /health responding OK (does not check schema)"}',
                '{"timestamp": "2026-04-01T10:15:05Z", "level": "ERROR", "message": "InternalError: column \'user_preferences_v2\' does not exist (schema v47 required)"}',
                '{"timestamp": "2026-04-01T10:15:10Z", "level": "ERROR", "message": "InternalError: incompatible schema version – request failed"}',
                '{"timestamp": "2026-04-01T10:20:00Z", "level": "ERROR", "message": "InternalError: column \'user_preferences_v2\' does not exist"}',
                '{"timestamp": "2026-04-01T10:30:00Z", "level": "ERROR", "message": "503 returned for business logic endpoint, health check still OK"}',
                '{"timestamp": "2026-04-01T10:30:01Z", "level": "INFO", "message": "Health check /health: 200 OK (schema not validated in health check)"}',
            ],
            "node-3": [
                '{"timestamp": "2026-04-01T08:00:00Z", "level": "INFO", "message": "Application v2.0.3 started, schema v45 validated"}',
                '{"timestamp": "2026-04-01T10:00:00Z", "level": "INFO", "message": "Scheduled batch job \'daily-report-generation\' started (cron)"}',
                '{"timestamp": "2026-04-01T10:00:01Z", "level": "WARN", "message": "Batch job consuming 85% CPU – expected for report generation"}',
                '{"timestamp": "2026-04-01T10:15:00Z", "level": "INFO", "message": "Request handled successfully (1800ms – slow due to CPU contention)"}',
                '{"timestamp": "2026-04-01T10:30:00Z", "level": "INFO", "message": "Batch job still running (60% complete)"}',
                '{"timestamp": "2026-04-01T11:00:00Z", "level": "INFO", "message": "Batch job completed – CPU returning to normal"}',
            ],
            "node-4": [
                '{"timestamp": "2026-04-01T08:00:00Z", "level": "INFO", "message": "Application v2.0.3 started, schema v45 validated"}',
                '{"timestamp": "2026-04-01T10:15:00Z", "level": "INFO", "message": "Request handled successfully (25ms)"}',
                '{"timestamp": "2026-04-01T10:30:00Z", "level": "INFO", "message": "Health check OK – version 2.0.3"}',
            ],
            "deployment-service": [
                '{"timestamp": "2026-04-01T08:05:00Z", "level": "INFO", "message": "Deploy v2.1.0-rc1 initiated by ci-bot (PR #847)"}',
                '{"timestamp": "2026-04-01T08:06:00Z", "level": "INFO", "message": "Rolling deploy started: node-1 → node-2 → node-3 → node-4"}',
                '{"timestamp": "2026-04-01T08:07:00Z", "level": "INFO", "message": "node-1: deploy v2.1.0-rc1 complete"}',
                '{"timestamp": "2026-04-01T08:08:00Z", "level": "INFO", "message": "node-2: deploy v2.1.0-rc1 complete"}',
                '{"timestamp": "2026-04-01T08:09:00Z", "level": "ERROR", "message": "CI pipeline FAILED – integration tests on v2.1.0-rc1"}',
                '{"timestamp": "2026-04-01T08:09:01Z", "level": "WARN", "message": "ROLLBACK initiated for v2.1.0-rc1 → v2.0.3"}',
                '{"timestamp": "2026-04-01T08:10:00Z", "level": "INFO", "message": "node-1: rollback to v2.0.3 COMPLETE"}',
                '{"timestamp": "2026-04-01T08:11:00Z", "level": "WARN", "message": "node-2: rollback to v2.0.3 TIMED OUT after 60s"}',
                '{"timestamp": "2026-04-01T08:11:01Z", "level": "ERROR", "message": "WARNING: node-2 rollback failed – node may be running v2.1.0-rc1"}',
                '{"timestamp": "2026-04-01T08:12:00Z", "level": "INFO", "message": "node-3: rollback to v2.0.3 COMPLETE (was not yet upgraded)"}',
                '{"timestamp": "2026-04-01T08:12:01Z", "level": "INFO", "message": "node-4: rollback to v2.0.3 COMPLETE (was not yet upgraded)"}',
                '{"timestamp": "2026-04-01T08:12:02Z", "level": "WARN", "message": "Rollback summary: 3/4 nodes on v2.0.3, node-2 status UNKNOWN"}',
                '{"timestamp": "2026-04-01T08:12:03Z", "level": "INFO", "message": "Deployment service health check: node-2 /health returns 200 – marking as OK"}',
            ],
            "api-service": [
                '{"timestamp": "2026-04-01T08:00:00Z", "level": "INFO", "message": "api-service started, DB connected, schema v45"}',
                '{"timestamp": "2026-04-01T10:15:00Z", "level": "INFO", "message": "Processing requests normally"}',
            ],
            "payment-service": [
                '{"timestamp": "2026-04-01T08:00:00Z", "level": "INFO", "message": "payment-service started, Stripe API connected"}',
                '{"timestamp": "2026-04-01T10:20:00Z", "level": "WARN", "message": "Increased request rate: 340 req/s (normal: 280)"}',
                '{"timestamp": "2026-04-01T10:20:01Z", "level": "WARN", "message": "Latency p99 elevated: 420ms (normal: 300ms)"}',
            ],
            "inventory-service": [
                '{"timestamp": "2026-04-01T08:00:00Z", "level": "INFO", "message": "inventory-service started, DB connected"}',
                '{"timestamp": "2026-04-01T10:30:00Z", "level": "INFO", "message": "All operations nominal"}',
            ],
            "postgres-db": [
                '{"timestamp": "2026-04-01T08:00:00Z", "level": "INFO", "message": "PostgreSQL 15.4 started, schema version v45"}',
                '{"timestamp": "2026-04-01T08:00:01Z", "level": "INFO", "message": "Last migration applied: v45 (2026-03-28)"}',
                '{"timestamp": "2026-04-01T08:00:02Z", "level": "INFO", "message": "Migration v47 exists but NOT applied (requires v2.1.0 release)"}',
                '{"timestamp": "2026-04-01T10:30:00Z", "level": "INFO", "message": "Database healthy, 89 active connections, no errors"}',
            ],
            "dns-service": [
                '{"timestamp": "2026-04-01T07:00:00Z", "level": "INFO", "message": "DNS TTL updated from 300s to 60s for *.internal domain"}',
                '{"timestamp": "2026-04-01T07:00:01Z", "level": "INFO", "message": "Change ticket: NET-1122, purpose: faster failover"}',
                '{"timestamp": "2026-04-01T10:30:00Z", "level": "INFO", "message": "DNS resolution normal, no lookup failures"}',
            ],
        },
        metrics={
            "load-balancer": {
                "error_rate_503": [
                    {"timestamp": "2026-04-01T08:00:00Z", "value": "0.1%"},
                    {"timestamp": "2026-04-01T11:00:00Z", "value": "8.2%", "trend": "steady for 2 hours"},
                ],
                "requests_per_sec": [
                    {"timestamp": "2026-04-01T08:00:00Z", "value": "1400"},
                    {"timestamp": "2026-04-01T11:00:00Z", "value": "1450"},
                ],
                "per_node_error_rate": [
                    {"timestamp": "2026-04-01T11:00:00Z", "node-1": "0.0%", "node-2": "32.8%", "node-3": "0.0%", "node-4": "0.0%", "note": "ALL 503 errors originate from node-2"},
                ],
            },
            "node-1": {
                "version": [{"timestamp": "2026-04-01T11:00:00Z", "value": "2.0.3"}],
                "cpu_percent": [
                    {"timestamp": "2026-04-01T08:00:00Z", "value": "30%"},
                    {"timestamp": "2026-04-01T11:00:00Z", "value": "35%"},
                ],
                "error_rate": [{"timestamp": "2026-04-01T11:00:00Z", "value": "0.0%"}],
            },
            "node-2": {
                "version": [{"timestamp": "2026-04-01T11:00:00Z", "value": "2.1.0-rc1", "expected": "2.0.3", "MISMATCH": True}],
                "cpu_percent": [
                    {"timestamp": "2026-04-01T08:00:00Z", "value": "30%"},
                    {"timestamp": "2026-04-01T11:00:00Z", "value": "28%"},
                ],
                "error_rate": [
                    {"timestamp": "2026-04-01T08:00:00Z", "value": "0.1%"},
                    {"timestamp": "2026-04-01T11:00:00Z", "value": "32.8%", "note": "business logic fails, health check OK"},
                ],
                "health_check": [{"timestamp": "2026-04-01T11:00:00Z", "status": "PASSING"}],
            },
            "node-3": {
                "version": [{"timestamp": "2026-04-01T11:00:00Z", "value": "2.0.3"}],
                "cpu_percent": [
                    {"timestamp": "2026-04-01T08:00:00Z", "value": "30%"},
                    {"timestamp": "2026-04-01T10:30:00Z", "value": "95%", "note": "scheduled batch job running"},
                ],
                "error_rate": [{"timestamp": "2026-04-01T11:00:00Z", "value": "0.0%"}]
            },
            "node-4": {
                "version": [{"timestamp": "2026-04-01T11:00:00Z", "value": "2.0.3"}],
                "cpu_percent": [
                    {"timestamp": "2026-04-01T08:00:00Z", "value": "30%"},
                    {"timestamp": "2026-04-01T11:00:00Z", "value": "32%"},
                ],
                "error_rate": [{"timestamp": "2026-04-01T11:00:00Z", "value": "0.0%"}],
            },
            "payment-service": {
                "latency_p99": [
                    {"timestamp": "2026-04-01T08:00:00Z", "value": "300ms"},
                    {"timestamp": "2026-04-01T11:00:00Z", "value": "420ms", "note": "elevated from retried requests"},
                ],
                "requests_per_sec": [
                    {"timestamp": "2026-04-01T08:00:00Z", "value": "280"},
                    {"timestamp": "2026-04-01T11:00:00Z", "value": "340"},
                ],
            },
            "deployment-service": {
                "last_deploy": [
                    {
                        "timestamp": "2026-04-01T08:12:00Z",
                        "version": "2.1.0-rc1",
                        "status": "ROLLED_BACK",
                        "rollback_status": {
                            "node-1": "COMPLETE",
                            "node-2": "TIMED_OUT",
                            "node-3": "COMPLETE",
                            "node-4": "COMPLETE"
                        }
                    }
                ]
            },
            "postgres-db": {
                "schema_version": [
                    {"timestamp": "2026-04-01T11:00:00Z", "value": "v45"}
                ],
                "connections_active": [
                    {"timestamp": "2026-04-01T08:00:00Z", "value": "85"},
                    {"timestamp": "2026-04-01T11:00:00Z", "value": "89"},
                ],
            },
        },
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
        root_cause={
            "summary": "partial rollback missing node-2, now running incompatible v2.1.0-rc1"
        },
        grading_rubric=[
            RubricItem(
                metric="evidence_found",
                keywords=["TIMED_OUT", "rollback timed out", "v2.1.0-rc1", "version mismatch"],
                weight=0.45,
            ),
            RubricItem(
                metric="services_investigated",
                keywords=["deployment-service"],
                weight=0.20,
            ),
            RubricItem(
                metric="services_investigated",
                keywords=["node-2"],
                weight=0.25,
            ),
            RubricItem(
                metric="services_investigated",
                keywords=["load-balancer"],
                weight=0.10,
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
            "schema v47",
            "schema v45",
            "version mismatch",
        ],
    )
