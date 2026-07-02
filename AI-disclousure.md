# AI Usage Disclosure

**Tool used:** Claude (Anthropic), via claude.ai chat interface, including its code-execution environment for building the spreadsheet and Python script artifacts.

**What it helped with:**
- Structuring the overall submission (repo layout, mapping the brief's requirements to files)
- Drafting the written answer, architecture diagram, and artifact code from my architecture decisions
- Building the Excel cost model (formulas, formatting) and the Python dedup/identity-stitching script
- First-pass generation of the migration test plan and risk list

**What I personally decided (not AI-generated judgment):**
- The core technology choices and their justification against team skill constraints (Kinesis over MSK, Lambda over Flink) — these are grounded in my own read of the team profile in the brief (12 engineers, no listed Kafka/Flink experience, 2 seniors dedicated) and my own engineering experience with managed-service trade-offs on constrained teams
- The dual-write migration strategy and its rollback design
- Which numbers were safe to treat as [Estimated]/[Assumed] vs. which needed a [Benchmarked] tag
- The prioritized "what we'd cut" list if the cost model came in over budget

**What I checked myself:**
- Ran `dedup_pipeline.py` and manually verified the output against the sample data by hand (counted expected clean/quarantine/duplicate numbers before running, confirmed match)
- Ran the spreadsheet formula recalculation and confirmed zero formula errors across all 38 formulas
- Manually reviewed the final cost total ($23.5K) against the traffic math to sanity-check it wasn't an order-of-magnitude error
- Cross-checked that every number in `ANSWER.md` has a source tag and that the tags are consistent with what's actually in the spreadsheet/script (not just asserted in prose)

**Known weak spots in the AI-assisted output:**
- The AWS unit pricing in the cost model is from general knowledge, not a live pricing-page lookup for this specific submission — flagged explicitly in the Evidence Log and Assumptions Register rather than presented as verified
- Latency budget figures are estimates with no real load test behind them — this is a design proposal, not a measured result, and I've labeled it as such rather than letting the AI-generated confidence of the prose imply otherwise
- I did not independently re-derive every Excel formula by hand; I spot-checked the traffic math and total, not every intermediate cell