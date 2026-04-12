"""
Task 2 (Medium): Silent Configuration Drift Under Load
=======================================================
Intermittent 504 Gateway Timeouts during peak traffic.  10-service architecture
with a 4-hop causal chain and 3 convincing red herrings.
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
        services=[
            {"name": "cdn", "version": "edge-2.4", "status": "healthy", "description": "Content delivery network", "dependencies": ["load-balancer"]},
            {"name": "load-balancer", "version": "1.9.0", "status": "degraded", "description": "L7 load balancer", "dependencies": ["api-gateway-1", "api-gateway-2"]},
            {"name": "api-gateway-1", "version": "3.2.1", "status": "degraded", "description": "API gateway 1", "dependencies": ["auth-service", "catalog-service", "order-service", "notification-service"]},
            {"name": "api-gateway-2", "version": "3.2.1", "status": "degraded", "description": "API gateway 2", "dependencies": ["auth-service", "catalog-service", "order-service", "notification-service"]},
            {"name": "auth-service", "version": "2.5.0", "status": "degraded", "description": "Auth service", "dependencies": ["redis-cluster"]},
            {"name": "catalog-service", "version": "4.1.2", "status": "degraded", "description": "Product catalog", "dependencies": ["postgres-replica", "redis-cluster", "search-engine"]},
            {"name": "search-engine", "version": "1.3.0", "status": "degraded", "description": "Search index", "dependencies": ["elasticsearch"]},
            {"name": "elasticsearch", "version": "8.11.1", "status": "degraded", "description": "Search DB", "dependencies": []},
            {"name": "order-service", "version": "3.0.4", "status": "warning", "description": "Order processing", "dependencies": ["postgres-primary"]},
            {"name": "postgres-primary", "version": "15.4", "status": "healthy", "description": "Primary PostgreSQL", "dependencies": []},
            {"name": "postgres-replica", "version": "15.4", "status": "degraded", "description": "Read-replica", "dependencies": ["postgres-primary"]},
            {"name": "redis-cluster", "version": "7.2.3", "status": "degraded", "description": "Redis cluster", "dependencies": []},
            {"name": "notification-service", "version": "1.2.0", "status": "warning", "description": "Notification service", "dependencies": ["rabbitmq"]},
            {"name": "rabbitmq", "version": "3.12.8", "status": "warning", "description": "Message broker", "dependencies": ["email-worker"]},
            {"name": "email-worker", "version": "1.0.3", "status": "healthy", "description": "Email sender", "dependencies": []},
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
        logs={
            "cdn": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "CDN cache hit ratio 94.2% – nominal"}',
                '{"timestamp": "2026-04-01T14:22:05Z", "level": "INFO", "message": "Origin 504 errors forwarded to clients"}',
            ],
            "load-balancer": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "Load balancer healthy, 2 backends active"}',
                '{"timestamp": "2026-04-01T14:22:00Z", "level": "WARN", "message": "504 error rate 6.1% – alerting"}',
                '{"timestamp": "2026-04-01T14:22:05Z", "level": "ERROR", "message": "api-gateway-1 upstream timeout 4200ms"}',
                '{"timestamp": "2026-04-01T14:22:08Z", "level": "ERROR", "message": "api-gateway-2 upstream timeout 3800ms"}',
                '{"timestamp": "2026-04-01T14:22:10Z", "level": "INFO", "message": "Both gateways returning 504 intermittently"}',
                '{"timestamp": "2026-04-01T14:35:00Z", "level": "WARN", "message": "504 rate steady at 6.1%, no improvement"}',
            ],
            "api-gateway-1": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "Gateway started, all upstreams connected"}',
                '{"timestamp": "2026-04-01T14:22:01Z", "level": "ERROR", "message": "auth-service timeout after 3000ms – returning 504"}',
                '{"timestamp": "2026-04-01T14:22:04Z", "level": "ERROR", "message": "auth-service timeout after 3200ms – returning 504"}',
                '{"timestamp": "2026-04-01T14:22:05Z", "level": "INFO", "message": "catalog-service responded 200 (890ms)"}',
                '{"timestamp": "2026-04-01T14:22:08Z", "level": "ERROR", "message": "auth-service timeout after 3100ms"}',
                '{"timestamp": "2026-04-01T14:22:10Z", "level": "INFO", "message": "order-service responded 200 (420ms)"}',
                '{"timestamp": "2026-04-01T14:30:01Z", "level": "ERROR", "message": "auth-service timeout after 2900ms"}',
            ],
            "api-gateway-2": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "Gateway started, all upstreams connected"}',
                '{"timestamp": "2026-04-01T14:22:02Z", "level": "ERROR", "message": "auth-service timeout after 3100ms – returning 504"}',
                '{"timestamp": "2026-04-01T14:22:06Z", "level": "ERROR", "message": "auth-service timeout after 2800ms – returning 504"}',
                '{"timestamp": "2026-04-01T14:22:07Z", "level": "INFO", "message": "catalog-service responded 200 (920ms)"}',
                '{"timestamp": "2026-04-01T14:22:09Z", "level": "ERROR", "message": "auth-service timeout after 3400ms"}',
            ],
            "auth-service": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "auth-service healthy, redis connected"}',
                '{"timestamp": "2026-04-01T14:20:00Z", "level": "WARN", "message": "Redis GET latency increasing: 450ms (threshold 100ms)"}',
                '{"timestamp": "2026-04-01T14:22:00Z", "level": "ERROR", "message": "Redis GET latency 2800ms – token validation slow"}',
                '{"timestamp": "2026-04-01T14:22:01Z", "level": "ERROR", "message": "Token cache miss rate 85% (normal: 5%)"}',
                '{"timestamp": "2026-04-01T14:22:05Z", "level": "ERROR", "message": "Redis SLOWLOG: GET auth:token:* took 2400ms"}',
                '{"timestamp": "2026-04-01T14:25:00Z", "level": "WARN", "message": "Circuit breaker OPEN for redis reads"}',
                '{"timestamp": "2026-04-01T14:30:00Z", "level": "ERROR", "message": "Redis latency still elevated: 2600ms"}',
            ],
            "redis-cluster": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "Redis cluster healthy, 3 nodes, memory 42%"}',
                '{"timestamp": "2026-04-01T14:18:00Z", "level": "WARN", "message": "CPU 78% – unusual for this time of day"}',
                '{"timestamp": "2026-04-01T14:20:00Z", "level": "ERROR", "message": "CPU 92% – command queue depth 15,200"}',
                '{"timestamp": "2026-04-01T14:20:01Z", "level": "ERROR", "message": "SLOWLOG: DEL pattern \'cache:product:*\' took 450ms"}',
                '{"timestamp": "2026-04-01T14:20:02Z", "level": "ERROR", "message": "SLOWLOG: DEL pattern \'cache:catalog:*\' took 380ms"}',
                '{"timestamp": "2026-04-01T14:21:00Z", "level": "ERROR", "message": "Cache invalidation rate: 2,400 keys/sec (normal: 80/sec)"}',
                '{"timestamp": "2026-04-01T14:22:00Z", "level": "WARN", "message": "Memory pressure increasing – evictions started"}',
                '{"timestamp": "2026-04-01T14:25:00Z", "level": "ERROR", "message": "CPU 94%, all SLOWLOG entries are invalidation patterns"}',
            ],
            "catalog-service": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "catalog-service started, postgres-replica connected"}',
                '{"timestamp": "2026-04-01T14:18:00Z", "level": "WARN", "message": "Stale product data detected: product_id=4821 last_updated mismatch"}',
                '{"timestamp": "2026-04-01T14:18:05Z", "level": "WARN", "message": "Stale read: got version 142, expected 147 – invalidating cache"}',
                '{"timestamp": "2026-04-01T14:18:10Z", "level": "ERROR", "message": "Batch cache invalidation triggered: 2,400 keys"}',
                '{"timestamp": "2026-04-01T14:19:00Z", "level": "WARN", "message": "Replica read returned data from 35 minutes ago"}',
                '{"timestamp": "2026-04-01T14:20:00Z", "level": "ERROR", "message": "Stale reads continuing – invalidating cache batch (2,400 keys)"}',
                '{"timestamp": "2026-04-01T14:22:00Z", "level": "ERROR", "message": "Cache invalidation storm: 12 batches in last 4 minutes"}',
                '{"timestamp": "2026-04-01T14:25:00Z", "level": "WARN", "message": "Falling back to postgres-primary for reads (replica too stale)"}',
            ],
            "postgres-replica": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "PostgreSQL replica started, streaming replication active"}',
                '{"timestamp": "2026-04-01T14:10:00Z", "level": "WARN", "message": "Replication lag: 120 seconds (threshold: 30s)"}',
                '{"timestamp": "2026-04-01T14:15:00Z", "level": "ERROR", "message": "Replication lag: 890 seconds – WAL receiver stalled"}',
                '{"timestamp": "2026-04-01T14:18:00Z", "level": "ERROR", "message": "Replication lag: 1,892 seconds (31.5 minutes)"}',
                '{"timestamp": "2026-04-01T14:18:01Z", "level": "ERROR", "message": "WAL receiver: waiting for primary to send data"}',
                '{"timestamp": "2026-04-01T14:22:00Z", "level": "ERROR", "message": "Replication lag: 2,140 seconds – replication slot inactive"}',
                '{"timestamp": "2026-04-01T14:30:00Z", "level": "WARN", "message": "bytes_behind: 245MB, replication slot \'replica_slot_1\' inactive"}',
            ],
            "postgres-primary": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "PostgreSQL primary healthy, 156 active connections"}',
                '{"timestamp": "2026-04-01T14:10:00Z", "level": "INFO", "message": "WAL archiving running normally"}',
                '{"timestamp": "2026-04-01T14:15:00Z", "level": "WARN", "message": "Replication slot \'replica_slot_1\' not consumed – WAL accumulating"}',
                '{"timestamp": "2026-04-01T14:22:00Z", "level": "WARN", "message": "WAL size for slot \'replica_slot_1\': 245MB"}',
                '{"timestamp": "2026-04-01T14:30:00Z", "level": "INFO", "message": "Primary performance nominal – no connection issues"}',
            ],
            "search-engine": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "search-engine healthy, ES cluster green"}',
                '{"timestamp": "2026-04-01T14:18:00Z", "level": "WARN", "message": "ES query latency elevated: p99 3200ms"}',
                '{"timestamp": "2026-04-01T14:18:01Z", "level": "INFO", "message": "Elasticsearch index rebuild in progress (scheduled daily)"}',
                '{"timestamp": "2026-04-01T14:22:00Z", "level": "WARN", "message": "Slow queries during index rebuild – expected behavior"}',
            ],
            "elasticsearch": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "Elasticsearch 8.11.1 started, cluster green"}',
                '{"timestamp": "2026-04-01T14:15:00Z", "level": "INFO", "message": "Scheduled index rebuild started: products_v3"}',
                '{"timestamp": "2026-04-01T14:18:00Z", "level": "WARN", "message": "Index rebuild consuming 60% I/O – query latency impacted"}',
                '{"timestamp": "2026-04-01T14:18:01Z", "level": "INFO", "message": "This is a scheduled daily operation (cron: 0 14 * * *)"}',
                '{"timestamp": "2026-04-01T14:22:00Z", "level": "WARN", "message": "Query latency p99: 3,200ms during rebuild (normal during rebuild)"}',
                '{"timestamp": "2026-04-01T14:45:00Z", "level": "INFO", "message": "Index rebuild complete – latency returning to normal"}',
            ],
            "order-service": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "order-service started, postgres-primary connected"}',
                '{"timestamp": "2026-04-01T14:30:00Z", "level": "WARN", "message": "Connection pool: 8/10 active (warning threshold 80%)"}',
                '{"timestamp": "2026-04-01T14:30:01Z", "level": "INFO", "message": "Pool size recently changed from 20 to 10 (ticket OPS-2341)"}',
                '{"timestamp": "2026-04-01T14:30:02Z", "level": "INFO", "message": "Order processing latency nominal: p99 210ms"}',
                '{"timestamp": "2026-04-01T14:35:00Z", "level": "WARN", "message": "Connection pool still at 80% – but no query failures"}',
            ],
            "notification-service": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "notification-service connected to RabbitMQ"}',
                '{"timestamp": "2026-04-01T14:25:00Z", "level": "WARN", "message": "Increased message rate – likely from order retries"}',
                '{"timestamp": "2026-04-01T14:30:00Z", "level": "INFO", "message": "Processing notifications normally, no failures"}',
            ],
            "rabbitmq": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "RabbitMQ 3.12.8 running, queues healthy"}',
                '{"timestamp": "2026-04-01T14:25:00Z", "level": "WARN", "message": "Queue \'notifications\' depth: 4,500 messages (normal: 200)"}',
                '{"timestamp": "2026-04-01T14:25:01Z", "level": "INFO", "message": "Consumer rate nominal – producers outpacing due to retries"}',
                '{"timestamp": "2026-04-01T14:30:00Z", "level": "INFO", "message": "Queue depth stabilising at 3,800"}',
            ],
            "email-worker": [
                '{"timestamp": "2026-04-01T14:00:00Z", "level": "INFO", "message": "email-worker consuming from notifications queue"}',
                '{"timestamp": "2026-04-01T14:30:00Z", "level": "INFO", "message": "SMTP delivery rate nominal, no errors"}',
            ],
        },
        metrics={
            "load-balancer": {
                "error_rate_504": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "0.05%"},
                    {"timestamp": "2026-04-01T14:22:00Z", "value": "6.1%"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "6.1%"},
                ],
                "latency_p99": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "250ms"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "4200ms"},
                ],
                "requests_per_sec": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "1100"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "1200"},
                ],
            },
            "api-gateway-1": {
                "error_rate": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "0.1%"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "6.2%", "breakdown": "all 504s from auth-service timeout"},
                ],
                "latency_p99": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "200ms"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "3800ms"},
                ],
            },
            "api-gateway-2": {
                "error_rate": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "0.1%"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "5.9%", "breakdown": "all 504s from auth-service timeout"},
                ],
                "latency_p99": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "200ms"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "3600ms"},
                ],
            },
            "auth-service": {
                "latency_p99": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "50ms"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "2800ms", "trend": "elevated since 14:20"},
                ],
                "cache_hit_rate": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "95%"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "15%", "note": "massive drop due to redis slowness"},
                ],
                "redis_latency_ms": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "2"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "2600"},
                ],
            },
            "redis-cluster": {
                "cpu_percent": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "15%"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "92%", "trend": "spiked at 14:18, sustained"},
                ],
                "commands_per_sec": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "8000"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "45000"},
                ],
                "cache_invalidations_per_sec": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "80"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "2400"},
                ],
                "memory_used_percent": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "42%"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "78%"},
                ],
                "slowlog_entries_last_5min": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "2"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "342"},
                ],
            },
            "catalog-service": {
                "stale_reads_per_sec": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "0"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "150"},
                ],
                "cache_invalidation_batches_per_sec": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "0.1"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "12"},
                ],
                "response_time_p99": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "120ms"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "890ms"},
                ],
            },
            "postgres-replica": {
                "replication_lag_seconds": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "0.5"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "2140", "trend": "growing since 14:10"},
                ],
                "bytes_behind": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "1MB"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "245MB"},
                ],
                "slot_status": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "active"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "inactive"},
                ],
            },
            "postgres-primary": {
                "connections_active": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "150"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "156"},
                ],
                "queries_per_sec": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "850"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "920"},
                ],
                "wal_size_mb": [
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "245", "note": "accumulated for inactive replica slot"},
                ],
            },
            "elasticsearch": {
                "query_latency_p99": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "200ms"},
                    {"timestamp": "2026-04-01T14:18:00Z", "value": "3200ms", "note": "EXPECTED during scheduled daily index rebuild (14:00-14:45 UTC)"},
                ],
                "index_rebuild_status": [
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "in_progress", "note": "products_v3 – daily cron at 14:00"},
                ],
            },
            "order-service": {
                "connection_pool_usage": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "40%"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "80%", "note": "pool resized from 20→10 (OPS-2341)"},
                ],
                "latency_p99": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "180ms"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "210ms", "note": "within acceptable range"},
                ],
                "error_rate": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "0.2%"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "0.3%"},
                ],
            },
            "rabbitmq": {
                "queue_depth_notifications": [
                    {"timestamp": "2026-04-01T14:00:00Z", "value": "200"},
                    {"timestamp": "2026-04-01T14:38:00Z", "value": "4500", "note": "elevated from order retry storm, consumers keeping up"},
                ],
            },
        },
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
        root_cause={
            "summary": "postgres-replica has a stale/inactive replication slot causing 30+ minute replication lag...",
        },
        grading_rubric=[
            RubricItem(
                metric="evidence_found",
                keywords=["replication lag", "replica_slot_1", "inactive", "1892", "2140", "stale data"],
                weight=0.35,
            ),
            RubricItem(
                metric="evidence_found",
                keywords=["cache invalidation storm", "2400 keys"],
                weight=0.15,
            ),
            RubricItem(
                metric="services_investigated",
                keywords=["postgres-replica"],
                weight=0.20,
            ),
            RubricItem(
                metric="services_investigated",
                keywords=["redis-cluster"],
                weight=0.15,
            ),
            RubricItem(
                metric="services_investigated",
                keywords=["auth-service"],
                weight=0.15,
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
            "1892",
            "2140",
            "cache invalidation storm",
            "2400 keys",
            "stale data",
        ],
    )
