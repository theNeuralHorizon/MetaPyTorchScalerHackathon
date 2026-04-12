"""
Task 2 (Medium): Silent Configuration Drift Under Load
=======================================================
Intermittent 504 Gateway Timeouts during peak traffic.  10-service architecture
with a 4-hop causal chain and 3 convincing red herrings.

Root cause chain:
  postgres-replica replication lag → catalog-service reads stale data →
  cache invalidation storm on redis-cluster → auth-service slow → 504s

Red herrings:
  1. elasticsearch high latency (scheduled index rebuild – normal)
  2. order-service connection pool warnings (config change – separate issue)
  3. rabbitmq queue depth (consequence of retries, not cause)
"""
from __future__ import annotations

from .base import RubricItem, Task


def get_task() -> Task:
    return Task(
        task_id="medium_config_drift",
        difficulty="medium",
        description=(
            "PRODUCTION ALERT: Intermittent 504 Gateway Timeouts affecting ~6% of "
            "requests during peak traffic hours. Multiple services showing degraded "
            "performance. Elasticsearch query latency elevated. Order service "
            "connection pool warnings active. Investigate and identify root cause."
        ),
        max_steps=35,
        # ------------------------------------------------------------------
        # Service topology (10 services)
        # ------------------------------------------------------------------
        services=[
            {
                "name": "cdn",
                "version": "edge-2.4",
                "status": "healthy",
                "description": "Content delivery network – static asset caching",
                "dependencies": ["load-balancer"],
            },
            {
                "name": "load-balancer",
                "version": "1.9.0",
                "status": "degraded",
                "description": "L7 load balancer distributing traffic to API gateways",
                "dependencies": ["api-gateway-1", "api-gateway-2"],
            },
            {
                "name": "api-gateway-1",
                "version": "3.2.1",
                "status": "degraded",
                "description": "API gateway instance 1 – routes to backend services",
                "dependencies": ["auth-service", "catalog-service", "order-service", "notification-service"],
            },
            {
                "name": "api-gateway-2",
                "version": "3.2.1",
                "status": "degraded",
                "description": "API gateway instance 2 – routes to backend services",
                "dependencies": ["auth-service", "catalog-service", "order-service", "notification-service"],
            },
            {
                "name": "auth-service",
                "version": "2.5.0",
                "status": "degraded",
                "description": "Handles authentication, token validation, session mgmt",
                "dependencies": ["redis-cluster"],
            },
            {
                "name": "catalog-service",
                "version": "4.1.2",
                "status": "degraded",
                "description": "Product catalog reads – uses postgres replica + redis cache",
                "dependencies": ["postgres-replica", "redis-cluster", "search-engine"],
            },
            {
                "name": "search-engine",
                "version": "1.3.0",
                "status": "degraded",
                "description": "Full-text product search, backed by Elasticsearch",
                "dependencies": ["elasticsearch"],
            },
            {
                "name": "elasticsearch",
                "version": "8.11.1",
                "status": "degraded",
                "description": "Search index for products (NOTE: scheduled rebuild in progress)",
                "dependencies": [],
            },
            {
                "name": "order-service",
                "version": "3.0.4",
                "status": "warning",
                "description": "Order processing and checkout",
                "dependencies": ["postgres-primary"],
            },
            {
                "name": "postgres-primary",
                "version": "15.4",
                "status": "healthy",
                "description": "Primary PostgreSQL – handles writes",
                "dependencies": [],
            },
            {
                "name": "postgres-replica",
                "version": "15.4",
                "status": "degraded",
                "description": "Read-replica of postgres-primary – serves catalog reads",
                "dependencies": ["postgres-primary"],
            },
            {
                "name": "redis-cluster",
                "version": "7.2.3",
                "status": "degraded",
                "description": "Shared Redis cluster for caching and session tokens",
                "dependencies": [],
            },
            {
                "name": "notification-service",
                "version": "1.2.0",
                "status": "warning",
                "description": "Sends emails, push notifications via RabbitMQ workers",
                "dependencies": ["rabbitmq"],
            },
            {
                "name": "rabbitmq",
                "version": "3.12.8",
                "status": "warning",
                "description": "Message broker for async notification delivery",
                "dependencies": ["email-worker"],
            },
            {
                "name": "email-worker",
                "version": "1.0.3",
                "status": "healthy",
                "description": "Consumes notification queue, sends emails via SMTP",
                "dependencies": [],
            },
        ],
        dependencies={
            "cdn": ["load-balancer"],
            "load-balancer": ["api-gateway-1", "api-gateway-2"],
            "api-gateway-1": ["auth-service", "catalog-service", "order-service", "notification-service"],
            "api-gateway-2": ["auth-service", "catalog-service", "order-service", "notification-service"],
            "auth-service": ["redis-cluster"],
            "catalog-service": ["postgres-replica", "redis-cluster", "search-engine"],
            "search-engine": ["elasticsearch"],
            "order-service": ["postgres-primary"],
            "postgres-primary": [],
            "postgres-replica": ["postgres-primary"],
            "redis-cluster": [],
            "notification-service": ["rabbitmq"],
            "rabbitmq": ["email-worker"],
            "email-worker": [],
        },
        # ------------------------------------------------------------------
        # Alerts
        # ------------------------------------------------------------------
        alerts=[
            {
                "id": "alert-101",
                "severity": "high",
                "service": "load-balancer",
                "message": "504 error rate 6.1% during peak hours (threshold: 2%)",
                "timestamp": "2026-04-01T14:22:00Z",
                "duration_minutes": 38,
            },
            {
                "id": "alert-102",
                "severity": "high",
                "service": "elasticsearch",
                "message": "Query latency p99 > 3s (threshold: 1s)",
                "timestamp": "2026-04-01T14:18:00Z",
                "duration_minutes": 42,
            },
            {
                "id": "alert-103",
                "severity": "medium",
                "service": "order-service",
                "message": "Connection pool utilisation 80% (warning threshold)",
                "timestamp": "2026-04-01T14:30:00Z",
                "duration_minutes": 30,
            },
        ],
        # ------------------------------------------------------------------
        # Logs
        # ------------------------------------------------------------------
        logs={
            "cdn": [
                "[INFO]  2026-04-01T14:00:00Z  CDN cache hit ratio 94.2% – nominal",
                "[INFO]  2026-04-01T14:22:05Z  Origin 504 errors forwarded to clients",
            ],
            "load-balancer": [
                "[INFO]  2026-04-01T14:00:00Z  Load balancer healthy, 2 backends active",
                "[WARN]  2026-04-01T14:22:00Z  504 error rate 6.1% – alerting",
                "[ERROR] 2026-04-01T14:22:05Z  api-gateway-1 upstream timeout 4200ms",
                "[ERROR] 2026-04-01T14:22:08Z  api-gateway-2 upstream timeout 3800ms",
                "[INFO]  2026-04-01T14:22:10Z  Both gateways returning 504 intermittently",
                "[WARN]  2026-04-01T14:35:00Z  504 rate steady at 6.1%, no improvement",
            ],
            "api-gateway-1": [
                "[INFO]  2026-04-01T14:00:00Z  Gateway started, all upstreams connected",
                "[ERROR] 2026-04-01T14:22:01Z  auth-service timeout after 3000ms – returning 504",
                "[ERROR] 2026-04-01T14:22:04Z  auth-service timeout after 3200ms – returning 504",
                "[INFO]  2026-04-01T14:22:05Z  catalog-service responded 200 (890ms)",
                "[ERROR] 2026-04-01T14:22:08Z  auth-service timeout after 3100ms",
                "[INFO]  2026-04-01T14:22:10Z  order-service responded 200 (420ms)",
                "[ERROR] 2026-04-01T14:30:01Z  auth-service timeout after 2900ms",
            ],
            "api-gateway-2": [
                "[INFO]  2026-04-01T14:00:00Z  Gateway started, all upstreams connected",
                "[ERROR] 2026-04-01T14:22:02Z  auth-service timeout after 3100ms – returning 504",
                "[ERROR] 2026-04-01T14:22:06Z  auth-service timeout after 2800ms – returning 504",
                "[INFO]  2026-04-01T14:22:07Z  catalog-service responded 200 (920ms)",
                "[ERROR] 2026-04-01T14:22:09Z  auth-service timeout after 3400ms",
            ],
            "auth-service": [
                "[INFO]  2026-04-01T14:00:00Z  auth-service healthy, redis connected",
                "[WARN]  2026-04-01T14:20:00Z  Redis GET latency increasing: 450ms (threshold 100ms)",
                "[ERROR] 2026-04-01T14:22:00Z  Redis GET latency 2800ms – token validation slow",
                "[ERROR] 2026-04-01T14:22:01Z  Token cache miss rate 85% (normal: 5%)",
                "[ERROR] 2026-04-01T14:22:05Z  Redis SLOWLOG: GET auth:token:* took 2400ms",
                "[WARN]  2026-04-01T14:25:00Z  Circuit breaker OPEN for redis reads",
                "[ERROR] 2026-04-01T14:30:00Z  Redis latency still elevated: 2600ms",
            ],
            "redis-cluster": [
                "[INFO]  2026-04-01T14:00:00Z redis: cluster_state=ok nodes=3 memory_pct=42 ops_per_sec=8200",
                "[WARN]  2026-04-01T14:18:00Z redis: cpu_pct=78 ops_per_sec=22100 connected_clients=148",
                "[ERROR] 2026-04-01T14:20:00Z redis: cpu_pct=92 cmd_queue_depth=15200 latency_avg_ms=180",
                "[ERROR] 2026-04-01T14:20:01Z redis.slowlog: cmd=DEL pattern='cache:product:*' duration_ms=450 keys=1200",
                "[ERROR] 2026-04-01T14:20:02Z redis.slowlog: cmd=DEL pattern='cache:catalog:*' duration_ms=380 keys=1200",
                "[ERROR] 2026-04-01T14:21:00Z redis: cache_invalidations_per_sec=2400 normal=80 ratio=30.0",
                "[WARN]  2026-04-01T14:22:00Z redis: eviction_policy=allkeys-lru evictions_per_sec=340 memory_pct=89",
                "[ERROR] 2026-04-01T14:25:00Z redis: cpu_pct=94 slowlog_entries=47 pattern=cache_invalidation",
            ],
            "catalog-service": [
                "[INFO]  2026-04-01T14:00:00Z catalog: startup db_host=postgres-replica pool_size=20 status=connected",
                "[WARN]  2026-04-01T14:18:00Z catalog.read: version_mismatch product_id=4821 expected_v=147 got_v=142 source=postgres-replica",
                "[WARN]  2026-04-01T14:18:05Z catalog.cache: invalidate reason=stale_read keys_affected=847 batch_id=inv-4821",
                "[ERROR] 2026-04-01T14:18:10Z cache_invalidator: batch_delete count=2400 source=catalog-stale-checker version_mismatch=true",
                "[WARN]  2026-04-01T14:19:00Z catalog.read: data_age_s=2100 product_id=9102 expected_v=148 got_v=141",
                "[ERROR] 2026-04-01T14:20:00Z cache_invalidator: batch_delete count=2400 source=catalog-stale-checker consecutive_batch=5",
                "[ERROR] 2026-04-01T14:22:00Z cache_invalidator: rate_exceeded batches=12 window_s=240 threshold=2 action=log_warning",
                "[WARN]  2026-04-01T14:25:00Z catalog.read: fallback=postgres-primary reason=replica_lag_exceeded max_lag_s=1800",
            ],
            "postgres-replica": [
                "[INFO]  2026-04-01T14:00:00Z  PostgreSQL replica started, streaming replication active",
                "[WARN]  2026-04-01T14:10:00Z  Replication lag: 120 seconds (threshold: 30s)",
                "[ERROR] 2026-04-01T14:15:00Z  Replication lag: 890 seconds – WAL receiver stalled",
                "[ERROR] 2026-04-01T14:18:00Z  Replication lag: 1,892 seconds (31.5 minutes)",
                "[ERROR] 2026-04-01T14:18:01Z  WAL receiver: waiting for primary to send data",
                "[ERROR] 2026-04-01T14:22:00Z  Replication lag: 2,140 seconds – replication slot inactive",
                "[WARN]  2026-04-01T14:30:00Z  bytes_behind: 245MB, replication slot 'replica_slot_1' inactive",
            ],
            "postgres-primary": [
                "[INFO]  2026-04-01T14:00:00Z  PostgreSQL primary healthy, 156 active connections",
                "[INFO]  2026-04-01T14:10:00Z  WAL archiving running normally",
                "[WARN]  2026-04-01T14:15:00Z  Replication slot 'replica_slot_1' not consumed – WAL accumulating",
                "[WARN]  2026-04-01T14:22:00Z  WAL size for slot 'replica_slot_1': 245MB",
                "[INFO]  2026-04-01T14:30:00Z  Primary performance nominal – no connection issues",
            ],
            "search-engine": [
                "[INFO]  2026-04-01T14:00:00Z  search-engine healthy, ES cluster green",
                "[WARN]  2026-04-01T14:18:00Z  ES query latency elevated: p99 3200ms",
                "[INFO]  2026-04-01T14:18:01Z  Elasticsearch index rebuild in progress (scheduled daily)",
                "[WARN]  2026-04-01T14:22:00Z  Slow queries during index rebuild – expected behavior",
            ],
            "elasticsearch": [
                "[INFO]  2026-04-01T14:00:00Z es: cluster=green nodes=3 shards=45 status=ok version=8.11.1",
                "[INFO]  2026-04-01T14:15:00Z es.index: action=rebuild index=products_v3 trigger=cron schedule='0 14 * * *'",
                "[WARN]  2026-04-01T14:18:00Z es.io: disk_io_pct=60 index_rebuild=products_v3 query_latency_impact=expected",
                "[INFO]  2026-04-01T14:18:01Z es.scheduler: job=index_rebuild_daily status=running cron='0 14 * * *' next_run=2026-04-02T14:00:00Z",
                "[WARN]  2026-04-01T14:22:00Z es.query: latency_p99_ms=3200 during_rebuild=true index=products_v3",
                "[INFO]  2026-04-01T14:45:00Z es.index: action=rebuild_complete index=products_v3 duration_s=1800 latency_normalizing=true",
            ],
            "order-service": [
                "[INFO]  2026-04-01T14:00:00Z  order-service started, postgres-primary connected",
                "[WARN]  2026-04-01T14:30:00Z  Connection pool: 8/10 active (warning threshold 80%)",
                "[INFO]  2026-04-01T14:30:01Z  Pool size recently changed from 20 to 10 (ticket OPS-2341)",
                "[INFO]  2026-04-01T14:30:02Z  Order processing latency nominal: p99 210ms",
                "[WARN]  2026-04-01T14:35:00Z  Connection pool still at 80% – but no query failures",
            ],
            "notification-service": [
                "[INFO]  2026-04-01T14:00:00Z  notification-service connected to RabbitMQ",
                "[WARN]  2026-04-01T14:25:00Z  Increased message rate – likely from order retries",
                "[INFO]  2026-04-01T14:30:00Z  Processing notifications normally, no failures",
            ],
            "rabbitmq": [
                "[INFO]  2026-04-01T14:00:00Z  RabbitMQ 3.12.8 running, queues healthy",
                "[WARN]  2026-04-01T14:25:00Z  Queue 'notifications' depth: 4,500 messages (normal: 200)",
                "[INFO]  2026-04-01T14:25:01Z  Consumer rate nominal – producers outpacing due to retries",
                "[INFO]  2026-04-01T14:30:00Z  Queue depth stabilising at 3,800",
            ],
            "email-worker": [
                "[INFO]  2026-04-01T14:00:00Z  email-worker consuming from notifications queue",
                "[INFO]  2026-04-01T14:30:00Z  SMTP delivery rate nominal, no errors",
            ],
        },
        # ------------------------------------------------------------------
        # Metrics
        # ------------------------------------------------------------------
        metrics={
            "load-balancer": {
                "error_rate_504": {
                    "current": "6.1%", "normal": "0.05%", "trend": "spiked 38 min ago, steady",
                    "history_5m": ["0.05%", "0.8%", "3.2%", "5.8%", "6.1%"],
                    "collected_at": "2026-04-01T14:38:00Z",
                },
                "latency_p99": {
                    "current": "4200ms", "normal": "250ms",
                    "history_5m": ["250ms", "1100ms", "2800ms", "3900ms", "4200ms"],
                    "collected_at": "2026-04-01T14:38:00Z",
                },
                "requests_per_sec": {"current": "1,200", "normal": "1,100"},
            },
            "api-gateway-1": {
                "error_rate": {"current": "6.2%", "normal": "0.1%", "breakdown": "all 504s from auth-service timeout"},
                "latency_p99": {"current": "3800ms", "normal": "200ms"},
            },
            "api-gateway-2": {
                "error_rate": {"current": "5.9%", "normal": "0.1%", "breakdown": "all 504s from auth-service timeout"},
                "latency_p99": {"current": "3600ms", "normal": "200ms"},
            },
            "auth-service": {
                "latency_p99": {"current": "2800ms", "normal": "50ms", "trend": "elevated since 14:20"},
                "cache_hit_rate": {"current": "15%", "normal": "95%", "note": "massive drop due to redis slowness"},
                "redis_latency_ms": {"current": "2600", "normal": "2"},
            },
            "redis-cluster": {
                "cpu_percent": {
                    "current": "92%", "normal": "15%", "trend": "spiked at 14:18, sustained",
                    "history_5m": ["15%", "45%", "78%", "89%", "92%"],
                    "collected_at": "2026-04-01T14:38:00Z",
                },
                "commands_per_sec": {"current": "45,000", "normal": "8,000"},
                "cache_invalidations_per_sec": {
                    "current": "2,400", "normal": "80",
                    "history_5m": ["80", "340", "1200", "2100", "2400"],
                    "collected_at": "2026-04-01T14:38:00Z",
                },
                "memory_used_percent": {"current": "78%", "normal": "42%"},
                "slowlog_entries_last_5min": {"current": "342", "normal": "2"},
            },
            "catalog-service": {
                "stale_reads_per_sec": {"current": "150", "normal": "0"},
                "cache_invalidation_batches_per_sec": {"current": "12", "normal": "0.1"},
                "response_time_p99": {"current": "890ms", "normal": "120ms"},
            },
            "postgres-replica": {
                "replication_lag_seconds": {
                    "current": "2,140", "normal": "0.5", "trend": "growing since 14:10",
                    "history_5m": ["120", "890", "1,450", "1,892", "2,140"],
                    "collected_at": "2026-04-01T14:38:00Z",
                },
                "bytes_behind": {"current": "245MB", "normal": "< 1MB"},
                "slot_status": {"current": "inactive", "normal": "active"},
            },
            "postgres-primary": {
                "connections_active": {"current": "156", "normal": "150"},
                "queries_per_sec": {"current": "920", "normal": "850"},
                "wal_size_mb": {"current": "245", "note": "accumulated for inactive replica slot"},
            },
            "elasticsearch": {
                "query_latency_p99": {
                    "current": "3,200ms",
                    "normal": "200ms",
                    "note": "EXPECTED during scheduled daily index rebuild (14:00-14:45 UTC)",
                },
                "index_rebuild_status": {"current": "in_progress", "note": "products_v3 – daily cron at 14:00"},
            },
            "order-service": {
                "connection_pool_usage": {"current": "80%", "normal": "40%", "note": "pool resized from 20→10 (OPS-2341)"},
                "latency_p99": {"current": "210ms", "normal": "180ms", "note": "within acceptable range"},
                "error_rate": {"current": "0.3%", "normal": "0.2%"},
            },
            "rabbitmq": {
                "queue_depth_notifications": {
                    "current": "4,500",
                    "normal": "200",
                    "note": "elevated from order retry storm, consumers keeping up",
                },
            },
        },
        # ------------------------------------------------------------------
        # Configs
        # ------------------------------------------------------------------
        configs={
            "load-balancer": {
                "upstream_timeout_ms": 4000,
                "health_check_interval_s": 10,
                "backends": ["api-gateway-1:8080", "api-gateway-2:8080"],
                "last_changed": "2026-03-25T10:00:00Z",
            },
            "auth-service": {
                "redis_host": "redis-cluster",
                "redis_port": 6379,
                "token_ttl_s": 3600,
                "redis_timeout_ms": 3000,
                "circuit_breaker_threshold": 5,
                "last_changed": "2026-03-28T14:00:00Z",
            },
            "catalog-service": {
                "read_source": "postgres-replica",
                "cache_backend": "redis-cluster",
                "cache_ttl_s": 300,
                "stale_threshold_s": 60,
                "invalidation_batch_size": 200,
                "fallback_to_primary": True,
                "last_changed": "2026-03-30T09:00:00Z",
            },
            "postgres-replica": {
                "primary_host": "postgres-primary",
                "replication_slot": "replica_slot_1",
                "max_replication_lag_s": 30,
                "wal_receiver_status": "waiting",
                "last_changed": "2026-03-20T16:00:00Z",
                "note": "Replication slot became inactive after primary WAL rotation at 14:08",
            },
            "postgres-primary": {
                "max_connections": 300,
                "wal_level": "replica",
                "max_wal_senders": 5,
                "replication_slots": {
                    "replica_slot_1": {"active": False, "wal_retained_mb": 245},
                },
                "last_changed": "2026-03-20T16:00:00Z",
            },
            "order-service": {
                "db_host": "postgres-primary",
                "db_port": 5432,
                "connection_pool_size": 10,
                "previous_pool_size": 20,
                "change_ticket": "OPS-2341",
                "change_note": "Reduced pool size to free connections for analytics job",
                "last_changed": "2026-04-01T12:00:00Z",
            },
            "elasticsearch": {
                "rebuild_schedule": "0 14 * * *",
                "rebuild_index": "products_v3",
                "note": "Daily scheduled rebuild, causes temporary latency spike",
                "last_changed": "2026-03-01T10:00:00Z",
            },
            "redis-cluster": {
                "maxmemory_policy": "allkeys-lru",
                "maxmemory": "8gb",
                "cluster_nodes": 3,
                "slowlog_threshold_us": 10000,
                "last_changed": "2026-03-28T14:00:00Z",
            },
        },
        # ------------------------------------------------------------------
        # Traces
        # ------------------------------------------------------------------
        traces={
            "req-x7y8z9": [
                {"span_id": "span-101", "service": "load-balancer", "operation": "route", "status": "error", "duration_ms": 4210, "error": "upstream timeout"},
                {"span_id": "span-102", "service": "api-gateway-1", "operation": "authenticate", "status": "error", "duration_ms": 3050, "error": "auth-service timeout"},
                {"span_id": "span-103", "service": "auth-service", "operation": "validate_token", "status": "error", "duration_ms": 2810, "error": "redis GET timeout"},
            ],
            "req-m1n2o3": [
                {"span_id": "span-104", "service": "load-balancer", "operation": "route", "status": "ok", "duration_ms": 920},
                {"span_id": "span-105", "service": "api-gateway-2", "operation": "get_catalog", "status": "ok", "duration_ms": 890},
                {"span_id": "span-106", "service": "catalog-service", "operation": "read_products", "status": "ok", "duration_ms": 840, "note": "Fell back to primary after stale replica read"},
            ],
            "req-p4q5r6": [
                {"span_id": "span-107", "service": "load-balancer", "operation": "route", "status": "ok", "duration_ms": 430},
                {"span_id": "span-108", "service": "api-gateway-1", "operation": "place_order", "status": "ok", "duration_ms": 210},
                {"span_id": "span-109", "service": "order-service", "operation": "create_order", "status": "ok", "duration_ms": 180},
            ],
        },
        # ------------------------------------------------------------------
        # Ground truth & grading
        # ------------------------------------------------------------------
        root_cause={
            "summary": (
                "postgres-replica has a stale/inactive replication slot causing "
                "30+ minute replication lag. catalog-service reads stale data from "
                "the replica, triggers massive cache invalidation storms on "
                "redis-cluster. Redis CPU spikes to 92% from invalidation flood, "
                "slowing all reads including auth-service token lookups. Auth "
                "latency spikes cause api-gateway timeouts → user-facing 504s."
            ),
            "chain": [
                "postgres-replica replication lag (inactive slot)",
                "catalog-service stale reads → cache invalidation storm",
                "redis-cluster CPU spike from invalidation flood",
                "auth-service latency spike from slow redis",
                "api-gateway 504 timeouts",
            ],
        },
        grading_rubric=[
            RubricItem(
                field="root_cause",
                keywords=["replica", "replication lag", "replication slot", "stale", "wal", "postgres-replica"],
                weight=0.325,
                coverage_services=["postgres-replica"],
            ),
            RubricItem(
                field="root_cause",
                keywords=["cache invalidation", "invalidation storm", "invalidation flood", "cache storm"],
                weight=0.15,
                coverage_services=["redis-cluster", "catalog-service"],
            ),
            RubricItem(
                field="root_cause",
                keywords=["redis", "cpu", "slow", "redis-cluster"],
                weight=0.10,
                coverage_services=["redis-cluster"],
            ),
            RubricItem(
                field="root_cause",
                keywords=["auth", "token", "auth-service"],
                weight=0.10,
                coverage_services=["auth-service"],
            ),
            # Removed: elasticsearch "red herring" rubric item — was teaching the answer.
            # Red herrings are now handled by false-positive penalty in grader.
            RubricItem(
                field="severity",
                keywords=["high", "critical"],
                weight=0.05,
            ),
            RubricItem(
                field="remediation",
                keywords=["replication", "replica", "slot", "resync", "fix replication", "restart replica", "recreate slot", "rebuild replica", "reinitialize", "failover", "promote"],
                weight=0.175,
                coverage_services=["postgres-replica"],
            ),
            RubricItem(
                field="remediation",
                keywords=["rate limit", "circuit breaker", "invalidation limit", "throttle invalidation", "backoff"],
                weight=0.10,
            ),
        ],
        affected_services=[
            "postgres-replica",
            "catalog-service",
            "redis-cluster",
            "auth-service",
            "api-gateway-1",
            "api-gateway-2",
            "load-balancer",
        ],
        red_herrings=[
            "elasticsearch",
            "order-service",
            "rabbitmq",
        ],
        symptom_keywords=[
            "504",
            "timeout",
            "replication lag",
            "cache invalidation",
            "CPU 92%",
            "stale",
            "redis slow",
            "auth timeout",
        ],
        key_evidence_keywords=[
            "replication lag",
            "replica_slot_1",
            "inactive",
            "1,892",
            "2,140",
            "cache_invalidations_per_sec=2400",
            "batch_delete count=2400",
            "version_mismatch",
            "rate_exceeded",
            "stale_read",
        ],
        locked_services=[],  # Medium: all services accessible (access control only on hard)
        correct_intervention={"restart": "postgres-replica"},
    )
