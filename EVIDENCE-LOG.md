# Evidence Log

Major claims from `ANSWER.md`, tagged with the highest proof tier honestly supportable (tier scale from SCORING.md: 0=claims only, 1=screenshot, 2=demo artifact, 3=logs/source records, 4=before/after data, 5=independent verification).

| # | Claim | Tier | Evidence |
|---|---|---|---|
| 1 | Peak throughput is ~5,787 events/sec at 10x spike | 2 | Live formula in `artifact/capacity-cost-model.xlsx`, Sheet 1 — recalculates if events/day or spike multiplier changes. Recalculated with LibreOffice, zero formula errors (38 formulas, verified). |
| 2 | Proposed shard count / component sizing | 2 | Formulas in Sheet 2 of the cost model, derived from AWS-published per-shard limits (1,000 records/sec, 1MB/sec) |
| 3 | Monthly cost lands at ~$23.5K, under the $50K ceiling | 2 | Sheet 3 of the cost model, live SUM formula against per-component pricing; recalculated and error-checked |
| 4 | Dedup logic correctly drops exact-duplicate deliveries and quarantines malformed records instead of dropping/crashing | 2 | `artifact/dedup_pipeline.py` — runnable, deterministic. Verified output on 12 sample events: 8 clean, 2 quarantined, 2 duplicate-dropped, exact counts match input composition. |
| 5 | Identity stitching correctly resolves anonymous_id to known identity via form_submit | 2 | Same script — verified `a1 -> krutika@example.com` resolves correctly and downstream pricing-view count merges pre/post-identification events (4 views counted under the resolved identity) |
| 6 | Segment rule ("viewed pricing 3x") fires correctly | 2 | Same script — verified trigger fires for the identity with 4 qualifying views, does not fire for the identity with 1 view |
| 7 | Latency budget totals ~1-2.5s, under the 5s requirement | 0 | No running system to measure — hop-by-hop estimates in `diagrams/architecture.md`, individually sourced to AWS-published typical latencies where available, otherwise labeled [Estimated]. Would need real load testing (see `artifact/test_plan.md` Phase 0) to move this to Tier 2+. |
| 8 | Kinesis stream retention prevents data loss during consumer slowdown | 1 | Based on AWS's documented behavior of Kinesis Data Streams (durable retention independent of consumer read rate) — a published product behavior, not something I tested myself in this submission. |
| 9 | AWS unit pricing used in the cost model (Kinesis, Lambda, DynamoDB, etc.) | 1 | [Benchmarked] against general public AWS pricing knowledge at time of writing — **not verified against the live AWS pricing page for this submission**; flagged explicitly in Sheet 4 (Assumptions Register) as the weakest link in the cost model and the first thing to re-check before committing budget. |
| 10 | Migration/rollback plan (dual-write, feature-flag cutover, reconciliation thresholds) | 0 | Design proposal, not tested against a real system — this is the honest limit of what's provable without an actual company/pipeline to migrate. |

**Overall honest assessment:** the artifact (spreadsheet + script) earns real Tier 2 evidence for the parts of the design that could be reduced to formulas or runnable logic. The architecture and migration strategy remain Tier 0-1 design judgment, which is the ceiling for a system-design brief with no real production system to instrument — I've tried not to overstate this past what the format allows.