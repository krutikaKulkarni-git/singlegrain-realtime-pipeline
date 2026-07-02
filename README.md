Real-Time Analytics Pipeline — Submission (Krutika Kulkarni)

Redesign of a 50M-events/day website analytics pipeline: 15-30min latency → <5s, 3% event loss → near-zero, crash-prone → spike-tolerant, on a $50K/month ceiling.

Start here, in order:


ANSWER.md — the written response to the brief (architecture, scale/migration, trade-offs)
diagrams/architecture.md — Mermaid system diagram + data flow
artifact/capacity-cost-model.xlsx — live-formula traffic/cost model, checked against the $50K/mo ceiling
artifact/dedup_pipeline.py — runnable dedup + identity-stitching logic (python dedup_pipeline.py), proves the event-loss fix on sample data
artifact/test_plan.md — cutover validation plan with pass/fail criteria
EVIDENCE-LOG.md — every major claim tagged with a proof tier
AI-DISCLOSURE.md — tools used, what I changed, what I checked
RISKS.md — what breaks this design, and what should never be automated


All dollar/traffic figures are labeled [Observed] / [Estimated] / [Benchmarked] / [Assumed] at point of use.