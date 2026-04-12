"""
Task 1 (Easy): Database Connection Timeout
==========================================
API endpoints returning 500 errors.  Single root cause – wrong DB port in
user-service config after a manual config change.  A methodical agent should
solve this in 5-10 steps: alerts → api-gateway logs → user-service logs →
user-service config → diagnose.
"""
from __future__ import annotations

from .base import RubricItem, Task


def get_task() -> Task:
    return Task(
        task_id="easy_db_timeout",
        difficulty="easy",
        description=(
            "PRODUCTION ALERT: api-gateway 500 error rate spiked to 12% "
            "(threshold 5%) starting 14 minutes ago. User-facing API calls are "
            "failing. On-call SRE needed immediately."
        ),
        max_steps=20,
        # ------------------------------------------------------------------
        # Service topology
        # ------------------------------------------------------------------
        services=[
            {
                "name": "web-frontend",
                "version": "3.4.1",
                "status": "healthy",
                "description": "React SPA served via CDN",
                "dependencies": ["api-gateway"],
            },
            {
                "name": "api-gateway",
                "version": "2.1.0",
                "status": "degraded",
                "description": "Main entry-point, routes to internal services",
                "dependencies": ["user-service", "product-service"],
            },
            {
                "name": "user-service",
                "version": "1.8.3",
                "status": "down",
                "description": "Handles user auth, profiles, and sessions",
                "dependencies": ["postgres-db", "redis-cache"],
            },
            {
                "name": "product-service",
                "version": "2.0.1",
                "status": "healthy",
                "description": "Product catalog reads",
                "dependencies": ["postgres-db"],
            },
            {
                "name": "postgres-db",
                "version": "15.2",
                "status": "healthy",
                "description": "Primary relational database, listening on port 5432",
                "dependencies": [],
            },
            {
                "name": "redis-cache",
                "version": "7.0.11",
                "status": "healthy",
                "description": "Session and query cache",
                "dependencies": [],
            },
        ],
        dependencies={
            "web-frontend": ["api-gateway"],
            "api-gateway": ["user-service", "product-service"],
            "user-service": ["postgres-db", "redis-cache"],
            "product-service": ["postgres-db"],
            "postgres-db": [],
            "redis-cache": [],
        },
        # ------------------------------------------------------------------
        # Initial alerts
        # ------------------------------------------------------------------
        alerts=[
            {
                "id": "alert-001",
                "severity": "critical",
                "service": "api-gateway",
                "message": "500 error rate is 12.3% (threshold: 5%)",
                "timestamp": "2026-04-01T09:47:02Z",
                "duration_minutes": 14,
            },
            {
                "id": "alert-002",
                "severity": "high",
                "service": "user-service",
                "message": "Health check failing – connection refused",
                "timestamp": "2026-04-01T09:47:15Z",
                "duration_minutes": 14,
            },
        ],
        # ------------------------------------------------------------------
        # Pre-generated logs  (all entries are static strings)
        # ------------------------------------------------------------------
        logs={
            "web-frontend": [
                "[INFO]  2026-04-01T09:46:58Z  Static assets served from CDN – OK",
                "[INFO]  2026-04-01T09:47:01Z  User login page loaded",
                "[WARN]  2026-04-01T09:47:14Z  API call /api/v1/user returned 500",
                "[WARN]  2026-04-01T09:48:03Z  API call /api/v1/user returned 500 (retry 1)",
                "[ERROR] 2026-04-01T09:49:21Z  Max retries exceeded for /api/v1/user",
            ],
            "api-gateway": [
                "[INFO]  2026-04-01T09:45:00Z  Gateway started, all upstreams healthy",
                "[INFO]  2026-04-01T09:46:55Z  GET /api/v1/products – 200 OK (32ms)",
                "[ERROR] 2026-04-01T09:47:02Z  upstream user-service returned HTTP 500",
                "[ERROR] 2026-04-01T09:47:02Z  connection timeout to user-service after 5000ms",
                "[ERROR] 2026-04-01T09:47:05Z  upstream user-service returned HTTP 500",
                "[ERROR] 2026-04-01T09:47:09Z  upstream user-service returned HTTP 500",
                "[INFO]  2026-04-01T09:47:12Z  GET /api/v1/products – 200 OK (28ms)",
                "[ERROR] 2026-04-01T09:48:00Z  500 error rate 12.3%, alerting on-call",
                "[ERROR] 2026-04-01T09:48:30Z  upstream user-service returned HTTP 500",
            ],
            "user-service": [
                "[INFO]  2026-04-01T09:40:00Z  user-service started",
                "[INFO]  2026-04-01T09:40:01Z  Attempting DB connection: host=postgres-db port=5433",
                "[ERROR] 2026-04-01T09:40:01Z  FATAL: could not connect to database at postgres-db:5433",
                "[ERROR] 2026-04-01T09:40:01Z  connection refused (postgres-db:5433) – is the server running?",
                "[ERROR] 2026-04-01T09:40:04Z  DB connection retry 1/5 failed – postgres-db:5433",
                "[ERROR] 2026-04-01T09:40:09Z  DB connection retry 2/5 failed – postgres-db:5433",
                "[ERROR] 2026-04-01T09:40:14Z  DB connection retry 3/5 failed – postgres-db:5433",
                "[ERROR] 2026-04-01T09:40:19Z  DB connection retry 4/5 failed – postgres-db:5433",
                "[ERROR] 2026-04-01T09:40:24Z  DB connection retry 5/5 failed – postgres-db:5433",
                "[FATAL] 2026-04-01T09:40:24Z  All DB retries exhausted. Service unhealthy.",
                "[ERROR] 2026-04-01T09:47:02Z  Incoming request rejected – database unavailable",
                "[ERROR] 2026-04-01T09:47:05Z  Incoming request rejected – database unavailable",
            ],
            "postgres-db": [
                "[INFO]  2026-04-01T09:00:00Z  PostgreSQL 15.2 started, listening on port 5432",
                "[INFO]  2026-04-01T09:30:00Z  Checkpoint completed – 0 buffers written",
                "[INFO]  2026-04-01T09:45:00Z  Autovacuum: processing table public.users",
                "[INFO]  2026-04-01T09:47:00Z  connections_active=48, connections_idle=2",
                "[INFO]  2026-04-01T09:47:00Z  No errors in last 30 minutes",
            ],
            "product-service": [
                "[INFO]  2026-04-01T09:45:00Z  product-service healthy, DB connected on port 5432",
                "[INFO]  2026-04-01T09:47:00Z  GET /products – 200 OK (15ms)",
                "[INFO]  2026-04-01T09:47:30Z  GET /products – 200 OK (18ms)",
            ],
            "redis-cache": [
                "[INFO]  2026-04-01T09:00:00Z redis-server: v7.0.11 started pid=1 port=6379",
                "[INFO]  2026-04-01T09:30:00Z memory: used_mb=198 rss_mb=210 peak_mb=210 fragmentation_ratio=1.06",
                "[WARN]  2026-04-01T09:46:00Z memory: used_mb=312 threshold_mb=300 policy=allkeys-lru trigger=threshold_exceeded",
                "[WARN]  2026-04-01T09:46:30Z eviction: active_evictions=14 keys_expired=23 keys_evicted=8 reason=maxmemory",
                "[WARN]  2026-04-01T09:47:00Z memory: used_mb=318 rss_mb=335 fragmentation_ratio=1.05 trend=increasing",
                "[INFO]  2026-04-01T09:47:30Z connections: active=3 rejected=0 total_received=847",
                "[INFO]  2026-04-01T09:48:00Z keyspace: db0_keys=42891 expires=12044 avg_ttl_ms=340200",
            ],
        },
        # ------------------------------------------------------------------
        # Metrics (formatted as string summaries for easy LLM reading)
        # ------------------------------------------------------------------
        metrics={
            "api-gateway": {
                "error_rate": {
                    "current": "12.3%",
                    "normal": "0.1%",
                    "trend": "spiked 14 minutes ago, stable at ~12%",
                    "breakdown": "all errors are 500s routed to user-service",
                    "history_5m": ["0.1%", "0.1%", "2.1%", "8.4%", "12.3%"],
                    "collected_at": "2026-04-01T09:48:00Z",
                },
                "latency_p99": {
                    "current": "5200ms",
                    "normal": "180ms",
                    "trend": "elevated since 09:47",
                    "history_5m": ["180ms", "180ms", "1200ms", "3800ms", "5200ms"],
                    "collected_at": "2026-04-01T09:48:00Z",
                },
                "requests_per_sec": {
                    "current": "340",
                    "normal": "350",
                    "note": "product-service requests serving normally",
                    "collected_at": "2026-04-01T09:48:00Z",
                },
            },
            "user-service": {
                "error_rate": {
                    "current": "100%",
                    "normal": "0.2%",
                    "trend": "100% since service restart at 09:40",
                },
                "db_connection_errors": {
                    "current": "5 (exhausted retries)",
                    "normal": "0",
                    "trend": "5 errors at startup, service marked unhealthy",
                },
                "health_check": {
                    "current": "FAILING",
                    "normal": "OK",
                },
            },
            "postgres-db": {
                "connections_active": {
                    "current": "48",
                    "normal": "50",
                    "note": "No connections from user-service (0 vs expected 10)",
                },
                "queries_per_sec": {
                    "current": "820",
                    "normal": "850",
                    "note": "All traffic from product-service and other services",
                },
                "replication_lag": {"current": "0ms", "normal": "0ms"},
            },
            "redis-cache": {
                "hit_rate": {"current": "94.2%", "normal": "95%", "history_5m": ["95.1%", "94.8%", "94.5%", "94.3%", "94.2%"]},
                "memory_used_mb": {
                    "current": "318",
                    "normal": "200",
                    "trend": "increasing since 09:30",
                    "history_5m": ["198", "245", "289", "312", "318"],
                    "collected_at": "2026-04-01T09:48:00Z",
                    "note": "above threshold (300MB), evictions active",
                },
                "connected_clients": {"current": "3", "normal": "15", "note": "user-service not connected"},
                "evictions_per_sec": {"current": "8", "normal": "0", "trend": "started 09:46"},
            },
        },
        # ------------------------------------------------------------------
        # Configs  (the smoking gun is user-service.database.port = 5433)
        # ------------------------------------------------------------------
        configs={
            "api-gateway": {
                "listen_port": 8080,
                "timeout_ms": 5000,
                "upstreams": {
                    "user-service": "http://user-service:8081",
                    "product-service": "http://product-service:8082",
                },
                "last_changed": "2026-03-28T14:00:00Z",
                "changed_by": "ci-deploy-bot",
            },
            "user-service": {
                "listen_port": 8081,
                "database": {
                    "host": "postgres-db",
                    "port": 5433,  # <<< WRONG – should be 5432
                    "name": "users_db",
                    "pool_size": 10,
                    "connect_timeout_ms": 5000,
                },
                "redis": {"host": "redis-cache", "port": 6379},
                "last_changed": "2026-04-01T09:38:47Z",
                "changed_by": "kshitij.infra",
                "change_ticket": "INFRA-4421",
                "change_note": "Updated DB pool settings for traffic spike – also adjusted port",
            },
            "postgres-db": {
                "listen_addresses": "*",
                "port": 5432,
                "max_connections": 200,
                "ssl": "on",
                "last_changed": "2026-03-15T10:00:00Z",
            },
            "product-service": {
                "listen_port": 8082,
                "database": {
                    "host": "postgres-db",
                    "port": 5432,
                    "name": "products_db",
                    "pool_size": 8,
                },
                "last_changed": "2026-03-20T09:00:00Z",
            },
            "redis-cache": {
                "port": 6379,
                "maxmemory": "512mb",
                "maxmemory_policy": "allkeys-lru",
                "save": "900 1 300 10",
                "bind": "0.0.0.0",
                "last_changed": "2026-03-25T16:00:00Z",
                "note": "Memory threshold set to 300MB for alerting, not a hard limit",
            },
        },
        # ------------------------------------------------------------------
        # Distributed traces (a few requests to trace)
        # ------------------------------------------------------------------
        traces={
            "req-a1b2c3": [
                {
                    "span_id": "span-001",
                    "service": "api-gateway",
                    "operation": "route_request",
                    "status": "error",
                    "duration_ms": 5012,
                    "timestamp": "2026-04-01T09:47:02Z",
                    "error": "upstream timeout",
                },
                {
                    "span_id": "span-002",
                    "service": "user-service",
                    "operation": "handle_request",
                    "status": "error",
                    "duration_ms": 5010,
                    "timestamp": "2026-04-01T09:47:02Z",
                    "error": "database unavailable",
                },
            ],
            "req-d4e5f6": [
                {
                    "span_id": "span-003",
                    "service": "api-gateway",
                    "operation": "route_request",
                    "status": "ok",
                    "duration_ms": 28,
                    "timestamp": "2026-04-01T09:47:12Z",
                    "note": "Routed to product-service (healthy)",
                },
                {
                    "span_id": "span-004",
                    "service": "product-service",
                    "operation": "get_products",
                    "status": "ok",
                    "duration_ms": 15,
                    "timestamp": "2026-04-01T09:47:12Z",
                },
            ],
        },
        # ------------------------------------------------------------------
        # Ground truth and grading
        # ------------------------------------------------------------------
        root_cause={
            "summary": "user-service database port misconfigured as 5433 instead of 5432",
            "service": "user-service",
            "config_key": "database.port",
            "wrong_value": 5433,
            "correct_value": 5432,
            "changed_by": "kshitij.infra",
            "change_ticket": "INFRA-4421",
        },
        grading_rubric=[
            RubricItem(
                field="root_cause",
                keywords=["port", "5433", "5432", "wrong port", "misconfigured", "database port", "config"],
                weight=0.4,
                coverage_services=["user-service", "postgres-db"],
            ),
            RubricItem(
                field="affected_services",
                keywords=["user-service", "user service"],
                weight=0.15,
            ),
            RubricItem(
                field="affected_services",
                keywords=["postgres", "database", "db"],
                weight=0.05,
            ),
            RubricItem(
                field="affected_services",
                keywords=["api-gateway", "api gateway"],
                weight=0.1,
            ),
            RubricItem(
                field="severity",
                keywords=["high", "critical"],
                weight=0.1,
            ),
            RubricItem(
                field="remediation",
                keywords=["port", "5432", "fix config", "change port", "update config", "correct port", "config change"],
                weight=0.2,
                coverage_services=["user-service"],
            ),
        ],
        affected_services=["user-service", "api-gateway"],
        red_herrings=["redis-cache"],
        symptom_keywords=[
            "connection refused",
            "5433",
            "FATAL",
            "database unavailable",
            "connection timeout",
            "500",
            "error rate",
        ],
        key_evidence_keywords=[
            "5433",
            "wrong port",
            "port 5433",
            "database.port",
            "INFRA-4421",
        ],
        locked_services=[],  # Easy: all services accessible
        correct_intervention={"restart": "user-service"},
    )
