# Cutover Test Plan

Validation plan for migrating from the old pipeline to the new one without breaking existing customer integrations. Each check has an explicit pass/fail bar — no check is "looks fine."

## Phase 0 — Pre-cutover (new system running, zero customer traffic routed to it)

| Check | Method | Pass bar | Source |
|---|---|---|---|
| Load test at 1x steady traffic | Replay 24h of anonymized production traffic (or synthetic generator at 580 events/sec [Estimated, from Sheet 1]) into new pipeline | p95 SDK-to-dashboard latency < 5s, zero 5xx from API Gateway | [Estimated] target |
| Load test at 10x spike | Ramp synthetic generator to 5,787 events/sec [Estimated, from Sheet 1] for 15 min | No consumer Lambda throttling errors beyond auto-retry; Kinesis stream absorbs backlog without data loss (verified via record count reconciliation) | [Estimated] target |
| Dedup correctness | Feed `sample_events.json` (or a larger synthetic set) with known duplicate/malformed rate through `dedup_pipeline.py` logic deployed in Lambda | Output event count == expected clean count; quarantine count matches known bad-record count exactly | [Observed] — script output is deterministic, see `artifact/dedup_pipeline.py` |
| Identity stitching accuracy | Seed known anonymous_id -> email pairs, verify identity graph resolves correctly downstream | 100% of seeded pairs resolve correctly | [Observed] via script |

## Phase 1 — Parallel run (dual-write, old system stays source of truth for dashboards)

| Check | Method | Pass bar |
|---|---|---|
| Data accuracy reconciliation | Daily job comparing event counts per tenant between old system and new system for the same time window | Delta < 0.5% per tenant per day (tighter than the current 3% loss, [Assumed] target) |
| Segment/personalization parity | Compare "viewed pricing 3x" trigger firings between old and new system on the same traffic | 100% match on trigger identities, or documented + explained deltas |
| GDPR/CCPA deletion propagation | Submit a test deletion request for a synthetic visitor_id, verify removal from DynamoDB (hot path) and S3/warehouse (cold path) within SLA | Confirmed deletion in both stores within 72h [Assumed target, confirm against legal/compliance SLA] |
| Export correctness | Compare a sample Snowflake/BigQuery export row-for-row against old export for one tenant | Zero unexplained row-count or field-value mismatches |

## Phase 2 — Gradual cutover (feature-flagged, per-tenant)

- Start with 1-2 internal/friendly tenants reading dashboards from the new system while old system keeps running in the background
- Expand by tenant tier (smallest/lowest-risk customers first) over ~2-3 weeks
- Each tenant only cuts over after their Phase 1 reconciliation delta has been green for 3 consecutive days

## Rollback triggers (any one of these reverts the feature flag immediately)

- Reconciliation delta exceeds 1% for any cut-over tenant on any day
- p95 dashboard latency exceeds 5s for more than 5 consecutive minutes
- Any GDPR deletion request fails to propagate within SLA
- Customer-reported data discrepancy confirmed by on-call engineer

Rollback = flip the per-tenant feature flag back to the old system's dashboard read path. Old system keeps running and receiving dual-written traffic throughout Phase 1-2, so rollback has zero data loss by construction — this is the reason for the dual-write approach instead of a hard cutover.

## Decommission

Old system is only decommissioned after all tenants have been green on the new system for 30 consecutive days, with sign-off from the on-call lead (see `RISKS.md` for why this stays a human decision).