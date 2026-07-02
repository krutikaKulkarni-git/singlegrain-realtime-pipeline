#!/usr/bin/env python3
"""
dedup_pipeline.py

Runnable proof-of-concept for two things claimed in ANSWER.md:
  1. Event de-duplication / idempotency (addresses the brief's "~3% event loss
     during peak" — loss is often actually double-counting + dropped retries,
     not just drops; this shows the dedup half of that fix).
  2. Identity stitching (anonymous_id -> known identity on a form_submit) and
     a simple behavior-segment rule ("viewed pricing 3x").

This mirrors the logic that would run inside the real-time Lambda consumer
in the proposed architecture (see diagrams/architecture.md), simplified to
run on a static sample file instead of a live Kinesis shard.

Run:
    python3 dedup_pipeline.py
"""

import json
import sys
from collections import defaultdict
from datetime import datetime, timezone

INPUT_FILE = "sample_events.json"
SEGMENT_THRESHOLD = 3  # "viewed pricing 3x" rule from the brief
SEGMENT_URL = "/pricing"


def is_valid_timestamp(ts: str) -> bool:
    try:
        datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return True
    except (ValueError, AttributeError):
        return False


def load_events(path: str):
    with open(path) as f:
        return json.load(f)


def dedup_and_validate(raw_events):
    """Idempotency on event_id (simulates the DynamoDB conditional-write
    dedup check a Lambda consumer would do against the identity/counter
    table). Quarantines malformed records instead of dropping or crashing
    on them, so operators can see what's failing and why."""
    seen_ids = set()
    clean = []
    quarantined = []

    for evt in raw_events:
        event_id = evt.get("event_id")
        tenant_id = evt.get("tenant_id")
        ts = evt.get("ts")

        if not event_id or not tenant_id:
            quarantined.append({**evt, "_reason": "missing event_id or tenant_id"})
            continue
        if not is_valid_timestamp(ts):
            quarantined.append({**evt, "_reason": "invalid/unparseable timestamp"})
            continue
        if not evt.get("anonymous_id"):
            quarantined.append({**evt, "_reason": "missing anonymous_id — cannot stitch identity"})
            continue
        if event_id in seen_ids:
            continue  # exact duplicate delivery — Kinesis/SDK retry re-send. Drop silently, this is expected.
        seen_ids.add(event_id)
        clean.append(evt)

    return clean, quarantined


def stitch_identities(clean_events):
    """On a form_submit with an email, write an edge anonymous_id -> known
    identity. All downstream counting keys off the resolved identity, not
    the raw anonymous_id, so pre- and post-signup behavior gets merged."""
    identity_graph = {}  # anonymous_id -> resolved_identity
    for evt in clean_events:
        if evt["event_type"] == "form_submit" and evt.get("email"):
            identity_graph[evt["anonymous_id"]] = evt["email"]

    def resolve(anon_id):
        return identity_graph.get(anon_id, anon_id)

    return identity_graph, resolve


def compute_segments(clean_events, resolve):
    """Count page_views to SEGMENT_URL per resolved identity, per tenant.
    Flags identities that cross SEGMENT_THRESHOLD -- this is the rule that
    would fire a personalization trigger into Redis in the real pipeline."""
    counts = defaultdict(int)
    for evt in clean_events:
        if evt["event_type"] == "page_view" and evt.get("url") == SEGMENT_URL:
            key = (evt["tenant_id"], resolve(evt["anonymous_id"]))
            counts[key] += 1

    triggered = {k: v for k, v in counts.items() if v >= SEGMENT_THRESHOLD}
    return counts, triggered


def main():
    raw = load_events(INPUT_FILE)
    clean, quarantined = dedup_and_validate(raw)
    identity_graph, resolve = stitch_identities(clean)
    counts, triggered = compute_segments(clean, resolve)

    print(f"Raw events in:            {len(raw)}")
    print(f"Clean events out:         {len(clean)}")
    print(f"Quarantined (bad/malformed): {len(quarantined)}")
    print(f"Exact-duplicate drops:    {len(raw) - len(clean) - len(quarantined)}")
    print()

    print("Quarantined records (would route to DLQ, not silently dropped):")
    for q in quarantined:
        print(f"  - event_id={q.get('event_id')} reason='{q['_reason']}'")
    print()

    print("Identity graph (anonymous_id -> resolved identity):")
    for anon, ident in identity_graph.items():
        print(f"  - {anon} -> {ident}")
    print()

    print(f"Pricing-page view counts by (tenant, identity):")
    for (tenant, identity), c in counts.items():
        print(f"  - tenant={tenant} identity={identity} views={c}")
    print()

    print(f"Segment trigger fired (>= {SEGMENT_THRESHOLD} pricing views):")
    if not triggered:
        print("  (none)")
    for (tenant, identity), c in triggered.items():
        print(f"  - FIRE: tenant={tenant} identity={identity} views={c} "
              f"-> would push personalization trigger to Redis")

    if len(raw) == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()