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
                "dependencies": ["user-service", "product-service", "image-service"],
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
            {
                "name": "image-service",
                "version": "1.1.0",
                "status": "warning",
                "description": "Handles user avatar uploads and resizing",
                "dependencies": ["redis-cache"],
            },
        ],
        dependencies={
            "web-frontend": ["api-gateway"],
            "api-gateway": ["user-service", "product-service", "image-service"],
            "user-service": ["postgres-db", "redis-cache"],
            "product-service": ["postgres-db"],
            "postgres-db": [],
            "redis-cache": [],
            "image-service": ["redis-cache"],
        },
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
            {
                "id": "alert-003",
                "severity": "medium",
                "service": "image-service",
                "message": "Memory warning: heap usage > 85%",
                "timestamp": "2026-04-01T09:42:00Z",
                "duration_minutes": 19,
            },
        ],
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
                "[INFO]  2026-04-01T09:00:00Z  Redis 7.0.11 started",
                "[INFO]  2026-04-01T09:47:00Z  memory_used=214MB, hit_rate=94.2%",
                "[INFO]  2026-04-01T09:47:00Z  No connection errors",
            ],
            "image-service": [
                "[INFO]  2026-04-01T09:40:00Z  image-service started",
                "[WARN]  2026-04-01T09:42:00Z  Memory usage exceeded 85% threshold",
                "[WARN]  2026-04-01T09:45:00Z  GC pause 1.2s",
                "[INFO]  2026-04-01T09:46:00Z  Memory usage stabilized at 86%",
                "[INFO]  2026-04-01T09:47:00Z  Processing avatar uploads normally",
           ],
        },
        metrics={
            "api-gateway": {
                "error_rate": [
                    {"timestamp": "2026-04-01T09:30:00Z", "value": "0.1%"},
                    {"timestamp": "2026-04-01T09:47:00Z", "value": "2.4%"},
                    {"timestamp": "2026-04-01T09:48:00Z", "value": "12.3%"},
                ],
                "latency_p99": [
                    {"timestamp": "2026-04-01T09:30:00Z", "value": "180ms"},
                    {"timestamp": "2026-04-01T09:48:00Z", "value": "5200ms"},
                ],
                "requests_per_sec": [
                    {"timestamp": "2026-04-01T09:48:00Z", "value": "340"},
                ],
            },
            "user-service": {
                "error_rate": [
                    {"timestamp": "2026-04-01T09:39:00Z", "value": "0.2%"},
                    {"timestamp": "2026-04-01T09:40:00Z", "value": "100%"},
                ],
                "db_connection_errors": [
                    {"timestamp": "2026-04-01T09:40:24Z", "value": "5"},
                ],
                "health_check": [
                    {"timestamp": "2026-04-01T09:40:24Z", "status": "FAILING"},
                ],
            },
            "postgres-db": {
                "connections_active": [
                    {"timestamp": "2026-04-01T09:48:00Z", "value": "48"},
                ],
                "queries_per_sec": [
                    {"timestamp": "2026-04-01T09:48:00Z", "value": "820"},
                ],
                "replication_lag": [
                    {"timestamp": "2026-04-01T09:48:00Z", "value": "0ms"},
                ],
            },
            "redis-cache": {
                "hit_rate": [
                    {"timestamp": "2026-04-01T09:48:00Z", "value": "94.2%"},
                ],
                "memory_used_mb": [
                    {"timestamp": "2026-04-01T09:48:00Z", "value": "214"},
                ],
                "connected_clients": [
                    {"timestamp": "2026-04-01T09:48:00Z", "value": "3"},
                ],
            },
            "image-service": {
                "heap_usage": [
                    {"timestamp": "2026-04-01T09:40:00Z", "value": "40%"},
                    {"timestamp": "2026-04-01T09:42:00Z", "value": "85%"},
                    {"timestamp": "2026-04-01T09:46:00Z", "value": "86%"},
                ]
            }
        },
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
        },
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
                metric="evidence_found",
                keywords=["5433", "wrong port", "port 5433", "database.port", "INFRA-4421"],
                weight=0.4,
            ),
            RubricItem(
                metric="services_investigated",
                keywords=["user-service", "user service"],
                weight=0.3,
            ),
            RubricItem(
                metric="services_investigated",
                keywords=["postgres", "database", "db", "postgres-db"],
                weight=0.1,
            ),
            RubricItem(
                metric="services_investigated",
                keywords=["api-gateway", "api gateway"],
                weight=0.2,
            ),
        ],
        affected_services=["user-service", "api-gateway"],
        red_herrings=["image-service"],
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
    )
