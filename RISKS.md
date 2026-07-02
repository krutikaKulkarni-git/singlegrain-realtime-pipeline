# What Breaks It / What Stays Human

## What breaks this design

**Bad or missing data:**
- Events without `event_id` (idempotency key) can't be deduplicated — if the current SDK doesn't already generate one, this is a gap. Demonstrated in `artifact/dedup_pipeline.py`, where such records are quarantined rather than silently corrupting counts.
- Events missing `anonymous_id` can't be stitched to an identity or counted toward segment rules — same script quarantines these rather than crashing or double-counting under a null key.
- Clock skew or malformed timestamps from client devices (shown as the `e9` case in `sample_events.json`) would break any time-windowed segment logic if not explicitly validated first, which is why timestamp validation happens before any counting.

**Traffic patterns:**
- The cost and shard-sizing model assumes even tenant distribution ([Assumed], flagged in Sheet 4). If one customer runs a viral campaign and spikes to 50x their normal volume, the *tenant-level* partition could still hot-spot even though the *overall* stream absorbs it fine — this needs real traffic distribution data to properly stress-test, which I don't have.
- A spike sustained for hours (not the 10x-for-minutes case implied by "Black Friday, product launches") would test the cost model differently than the 15-minute load test in `test_plan.md` Phase 0 — worth a longer-duration test before go-live.

**Migration-specific failure modes:**
- A bug in the dual-write fan-out (API Gateway → both systems) is the single highest-blast-radius failure point during migration, since it's shared by both old and new paths. If it breaks, *both* systems are affected simultaneously, which is worse than either system failing alone.
- If the reconciliation job itself has a bug, it could report false-green accuracy and let a broken tenant get cut over. The reconciliation logic needs its own testing before being trusted as the migration gate.

**Compliance:**
- GDPR/CCPA deletion across a durable Kinesis stream (24-48h retention) means a deletion request submitted right after an event lands could have a brief window where the record is still in-stream, not yet in DynamoDB/S3. Needs an explicit "deletion queue + retry until confirmed removed from all stores" mechanism, not just a one-shot delete call — this is sketched at a high level in the architecture diagram but not fully specified here.

## What stays human — and why

- **The rollback decision during active migration.** The test plan defines rollback *triggers* (reconciliation delta, latency SLA breach, failed deletion), but the actual decision to pull a tenant back to the old system should be made by an on-call engineer reviewing the specific situation, not an automated threshold alone — a single noisy data point shouldn't auto-flip a customer-facing system without a human confirming it's real.
- **The old-system decommission decision.** This is a one-way door (once decommissioned, rollback is no longer free). Requires explicit sign-off from the on-call lead after the 30-day green window in `test_plan.md`, not an automatic trigger on day 30.
- **GDPR/CCPA deletion request approval.** While the technical propagation can be automated, verifying that a deletion request is legitimate (not a spoofed or malicious request) and confirming completion to the requester is a compliance function that should have a human check in the loop, not a fully automated pipeline — the legal and reputational cost of getting this wrong is asymmetric.
- **Which tenants go first in the phased cutover.** The plan suggests "lowest-risk tenants first," but which specific customers that means is a judgment call involving account context (contract terms, how vocal a customer is about issues, upcoming product launches on their end) that isn't visible to the pipeline itself.
- **Interpreting a cost-model overrun.** If real traffic pushes the model over the $50K ceiling, the prioritized cut list in the spreadsheet is a starting menu, not an auto-executed decision — trading latency budget or export freshness against cost is a product/business call, not something the system should decide for itself.