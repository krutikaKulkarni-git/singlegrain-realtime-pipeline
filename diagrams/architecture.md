# Architecture Diagram

## End-to-end data flow

```mermaid
flowchart LR
    SDK["Existing JS SDK\n(unchanged)"] -->|HTTPS beacon| CF[CloudFront]
    CF --> APIGW["API Gateway\n(HTTP API)"]
    APIGW -->|PutRecord| KDS["Kinesis Data Streams\n(on-demand mode)\npartition key: tenant_id+visitor_id"]

    KDS -->|fan-out consumer 1| RT["Lambda: real-time processor"]
    KDS -->|fan-out consumer 2| FH["Kinesis Firehose"]

    RT --> DDB["DynamoDB\n(hot counters, identity graph,\nsegment state) TTL'd"]
    RT --> REDIS["Redis\n(existing — personalization\ntrigger cache)"]
    RT --> WS["AppSync / WebSocket\n(dashboard push, <5s)"]

    FH --> S3["S3 raw event lake\npartitioned: tenant/date/hour"]
    S3 --> GLUE["Glue ETL / dbt"]
    GLUE --> SNOW["Snowflake / BigQuery\n(customer export)"]

    DDB -.->|deletion queue| DEL["GDPR/CCPA\ndeletion Lambda"]
    S3 -.->|deletion queue| DEL

    subgraph "Old system (parallel during migration)"
      OLDQ["Existing Postgres/Redis\npipeline"]
    end
    APIGW -.->|dual-write, cutover phase only| OLDQ
```

## Latency budget (target: <5s p95)

| Hop | Budget | Notes |
|---|---|---|
| SDK → CloudFront → API Gateway | ~150ms | [Estimated] network + TLS |
| API Gateway → Kinesis PutRecord | ~50ms | [Benchmarked] typical Kinesis PutRecord latency |
| Kinesis → Lambda consumer trigger | ~200ms–1s | [Benchmarked] Kinesis Lambda polling/batch interval, tunable |
| Lambda processing (dedup, stitch, counter update) | ~100–300ms | [Estimated] |
| DynamoDB write | ~10-20ms | [Benchmarked] single-digit-ms typical, buffer for retries |
| Push to dashboard (AppSync/WebSocket) | ~200-500ms | [Estimated] |
| **Total p95** | **~1-2.5s** | leaves ~2.5s headroom under the 5s ceiling for retries/backpressure |

## Failure/retry paths (not shown above for clarity)
- API Gateway → Kinesis PutRecord failure → client-side SDK retry (existing SDK behavior, unchanged) + API Gateway returns 5xx → CloudWatch alarm
- Kinesis consumer Lambda failure → automatic retry with exponential backoff; after max retries → records land in a Kinesis-triggered DLQ (SQS) for manual replay
- Kinesis stream retention set to 48h — acts as a durable buffer so a consumer outage (e.g., Lambda throttling during a traffic spike) does not lose data, just delays it