# Real-Time Analytics Pipeline — Written Answer

Krutika Kulkarni — Single Grain "Beat Claude" Challenge

Full submission repo (artifacts, evidence log, AI disclosure): https://github.com/krutikaKulkarni-git/singlegrain-realtime-pipeline

*Supporting files: [diagrams/architecture.md](./diagrams/architecture.md) · [artifact/capacity-cost-model.xlsx](./artifact/capacity-cost-model.xlsx) · [artifact/dedup_pipeline.py](./artifact/dedup_pipeline.py) · [artifact/test_plan.md](./artifact/test_plan.md)*

---

## 1. Architecture & Technology Choices

**Data flow:** SDK (unchanged) → CloudFront → API Gateway (HTTP API) → Kinesis Data Streams → two fan-out consumers: (a) Lambda real-time path → DynamoDB + Redis + AppSync push to dashboard, (b) Kinesis Firehose → S3 raw lake → Glue/dbt → Snowflake/BigQuery export. Full diagram with failure paths in `diagrams/architecture.md`.

**Ingestion — Kinesis Data Streams over MSK/Kafka.** Both handle the throughput (6,787 events/sec peak, [Estimated], see Sheet 1 of the cost model). I chose Kinesis because it's fully managed — no cluster ops, no Zookeeper/KRaft, no broker patching — which matters directly against the constraint that only 2 senior engineers are dedicated full-time and the team's listed stack (Python, Node, Postgres, Redis) shows no existing Kafka operational experience. MSK would give more consumer-group flexibility and lower per-GB cost at very high sustained volume, but the ops burden isn't affordable on this team/timeline. Trade-off I'm accepting: Kinesis's 24-48h max retention window is shorter than Kafka's configurable long-term retention, so it's a buffer for outages, not a long-term store — S3 is the long-term store instead.

**Stream processing — Lambda over Kinesis Data Analytics (Flink).** Flink gives better native support for complex windowed pattern matching ("viewed pricing 3x in a session"). I rejected it for the same team-skill reason as MSK — Flink/Java-family stream processing isn't in this team's existing toolkit, and getting it production-ready in a 3-month MVP window is a real risk. Instead, behavior-pattern matching is done with simple atomic counters in DynamoDB (increment-and-check per event, TTL'd), which is Python-friendly and matches what `artifact/dedup_pipeline.py` demonstrates. This is a real trade-off: DynamoDB counters handle simple threshold rules well but won't scale to complex multi-event-type temporal patterns without added complexity later.

**Durability & spike handling — Kinesis stream retention as buffer.** The core fix for "crashes during traffic spikes" and "3% event loss" is architectural, not just more compute: Kinesis Data Streams durably holds events for 24-48h regardless of whether downstream consumers (Lambda) can keep up. A consumer-side slowdown during a 10x spike becomes a processing lag, not a data loss event — this is the single biggest reliability change versus the current system, which (based on the symptoms described — crashes + 3% loss under peak) appears to have no durable buffer between ingestion and processing.

**Identity & user stitching.** Every event carries an SDK-generated `anonymous_id` (cookie-based). On an identifying event (form submit with email), the real-time Lambda writes an edge `anonymous_id → known_identity` into a DynamoDB identity graph table. All downstream counters and segment rules resolve through this graph, so pre- and post-identification behavior merges into one profile. This logic is implemented and runnable in `artifact/dedup_pipeline.py` — it also handles the common failure case of a malformed event missing `anonymous_id` by quarantining it instead of silently dropping or crashing.

**Multi-tenancy (500+ customers).** `tenant_id` is embedded in every event by the existing SDK (assumed already present as a site/customer key, since the brief doesn't say this needs to change). Kinesis partition key is `tenant_id + anonymous_id` hashed, to avoid any single large tenant creating a hot shard. S3 export path is partitioned `tenant/date/hour`, which also scopes GDPR/CCPA deletion and per-tenant warehouse export cleanly.

**Event structure:** flat JSON, `{event_id, tenant_id, anonymous_id, event_type, url, ts, ...event-specific fields}`. `event_id` is the idempotency key used for dedup (see below) — [Assumed] the current SDK doesn't generate one; if true, this is the one SDK-side change needed, and since the brief says the SDK itself can't change, the fallback is generating a synthetic idempotency key server-side from `(tenant_id, anonymous_id, event_type, ts, url)` — noted as a risk in `RISKS.md`.

---

## 2. Scale, Reliability & Migration

**Handling 50M+ events/day and 10x spikes with zero data loss.** Two mechanisms carry this: (1) Kinesis on-demand mode auto-scales shard count with load rather than requiring manual provisioning ahead of a spike, and (2) the 24-48h stream retention means a downstream slowdown delays processing rather than dropping events. Capacity math — average 579 events/sec, peak 5,787 events/sec, ~6-8 shards needed with 30% headroom — is a live formula in `artifact/capacity-cost-model.xlsx` (Sheet 2), not a hardcoded guess; change the events/day assumption and the shard count recalculates.

**"Zero data loss" claim, stated honestly:** this design removes the two loss mechanisms visible from the brief's symptoms (crash-under-load and no durable buffer). It does not eliminate loss from a client-side network failure before the SDK's own beacon send succeeds — that's outside this pipeline's control and unchanged from today.

**Migration — dual-write strangler pattern, not a hard cutover.** The API Gateway collector fans out to both the old system and the new Kinesis stream during migration, so the old system keeps running as the source of truth for dashboards while the new system proves itself in parallel. Per-tenant feature flags gate which system serves the live dashboard, starting with 1-2 low-risk tenants and expanding over 2-3 weeks. Full phased plan with explicit rollback triggers (reconciliation delta, latency SLA breach, failed GDPR deletion) is in `artifact/test_plan.md`. Rollback is a flag flip, not a data restore, because the old system never stops receiving traffic until decommission — this is the main reason the migration is designed this way instead of a big-bang cutover, which the brief explicitly warns against ("cannot break existing integrations").

**Validating data accuracy:** a daily reconciliation job compares per-tenant event counts between old and new systems during the parallel-run phase. Target: delta under 0.5% (tighter than the current 3% loss — [Assumed] target, would tune based on Phase 1 real results). Segment/personalization trigger parity and export row-for-row comparison are additional checks — full criteria in `artifact/test_plan.md`.

---

## 3. Trade-offs & Risks

**What I'm optimizing for:** team executability within the stated constraints (2 senior engineers, 3-month MVP, no SDK changes, $50K/month) over theoretical best-in-class throughput or the most sophisticated stream-processing capability. Every "boring" choice above (Kinesis over Kafka, Lambda over Flink) is a deliberate trade of peak technical elegance for something this specific team can actually ship and operate.

**What I'm sacrificing:** complex temporal/multi-event segment rules (Flink would handle "viewed pricing 3x AND abandoned cart within 10 min" more naturally than DynamoDB counters), and some cost efficiency at very high sustained throughput (MSK is cheaper than Kinesis on-demand at scale, but the ops cost isn't worth it for this team). The cost model (Sheet 3) shows ~$23.5K/month [Estimated] against the $50K ceiling — real headroom exists, so if the team's skill profile shifts (e.g., a hire with Flink experience), migrating the segment-matching layer to Flink later is a viable Phase 2, not a redesign.

**What could go wrong:**
- Event size assumption (1KB, [Assumed]) is a guess — if real payloads run 3-5x larger, Kinesis/S3/transfer costs scale proportionally and could threaten the budget margin. First thing I'd validate against real SDK payload samples before committing spend.
- Tenant traffic is almost certainly not evenly distributed (assumed for the model) — a few large customers likely dominate volume, risking partition hot-spotting even with a hashed key. Would need real traffic distribution data to confirm shard-key design holds.
- The dual-write approach doubles ingestion-side complexity during migration — a bug in the fan-out logic itself could affect both systems simultaneously. Mitigated by keeping the fan-out point (API Gateway) as thin and well-tested as possible.

**What I'd do differently with more time/budget:** run a real load test against actual (anonymized) production traffic before finalizing shard/Lambda concurrency numbers instead of relying on the [Estimated]/[Assumed] traffic model; negotiate AWS committed-use pricing instead of on-demand list pricing once volume is confirmed; evaluate Flink for the segmentation layer once team capacity allows.

**What stays human — see `RISKS.md` for the full list; briefly: the decommission-old-system decision, any rollback trigger during active migration, and GDPR/CCPA deletion request approval all require a human sign-off, not just an automated check.**
