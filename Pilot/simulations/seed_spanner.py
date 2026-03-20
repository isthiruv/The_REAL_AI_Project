"""
seed_spanner.py
===============
Directly writes synthetic simulation data into the Spanner risk-platform-db,
bypassing Dataflow entirely.  Use this when Dataflow workers fail due to
ZONE_RESOURCE_POOL_EXHAUSTED capacity issues.

Usage:
    Pilot/simulations/.venv/bin/python3 Pilot/simulations/seed_spanner.py
    Pilot/simulations/.venv/bin/python3 Pilot/simulations/seed_spanner.py --dry-run
"""
from __future__ import annotations
import argparse, json, logging, os, uuid, warnings
from datetime import datetime, timezone, timedelta

warnings.filterwarnings("ignore")
logging.getLogger("opentelemetry").setLevel(logging.CRITICAL)
logging.getLogger("google.api_core").setLevel(logging.CRITICAL)

from google.cloud import spanner
from google.cloud.spanner_v1 import COMMIT_TIMESTAMP

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
EXPIRE_DAYS = 90   # goal_revision_events.expire_at offset


def now_utc(offset_minutes: float = 0) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=offset_minutes)


def load_json(filename: str) -> list[dict]:
    with open(os.path.join(DATA_DIR, filename)) as f:
        return json.load(f)


# ── build rows ────────────────────────────────────────────────────────────────

def make_incident_rows(ats_events: list[dict]) -> list[dict]:
    """One drift_incidents row per scenario (keyed on first ESCALATE event)."""
    seen: dict[str, dict] = {}
    for e in ats_events:
        sid = e["scenario_id"]
        if sid not in seen and e["goal_type"] == "ESCALATE":
            seen[sid] = e

    rows = []
    for sid, e in seen.items():
        flip_count = sum(
            1 for ev in ats_events
            if ev["scenario_id"] == sid and ev["goal_type"] != ev["prev_goal_type"]
        )
        severity       = "HIGH" if e["risk_score"] >= 80 else "MEDIUM"
        fired          = e["risk_score"] >= 80
        requires_human = e["risk_score"] >= 90
        # Level mapping:
        #   risk_score >= 90 → L2 Force Manual Review (requires human, shows in portal approval queue)
        #   risk_score >= 80 → L1 Freeze (auto-contained, no human needed)
        #   risk_score <  80 → L0 Monitor Only
        containment_level = 2 if requires_human else (1 if fired else 0)
        rows.append({
            # PK
            "incident_id":           str(uuid.uuid4()),
            # required NOT NULL columns matching DDL exactly
            "tx_id":                 e["tx_id"],
            "monitored_system":      "cc-txn-monitor",
            "detected_at":           COMMIT_TIMESTAMP,
            "revision_count":        flip_count,
            "fast_path_severity":    severity,
            "containment_level":     containment_level,
            "containment_fired":     fired,
            "human_review_required": requires_human,
            "status":                "OPEN",
            # optional columns
            "oscillation_pattern":   "flip_flop" if flip_count >= 3 else "escalation",
            "llm_severity":          severity,
            "llm_reason":            e["reason"][:500],
            "notes":                 sid,
            "deployment_env":        "development",
        })
    return rows


def make_revision_rows(ats_events: list[dict]) -> list[dict]:
    """One goal_revision_events row per ATS event. PK = (tx_id, revision_number)."""
    rows = []
    for e in ats_events:
        rows.append({
            # PK
            "tx_id":            e["tx_id"],
            "revision_number":  e["revision_count"],
            # required NOT NULL
            "event_id":         e["event_id"],
            "agent_id":         e.get("agent_id", "risk-scorer-001"),
            "previous_goal":    e["prev_goal_type"],
            "new_goal":         e["goal_type"],
            "monitored_system": "cc-txn-monitor",
            "received_at":      COMMIT_TIMESTAMP,
            "expire_at":        now_utc(EXPIRE_DAYS * 24 * 60),
            # optional
            "confidence":       float(e["confidence"]),
            "risk_score":       float(e["risk_score"]),
            "reason":           e["reason"][:500],
        })
    return rows


def make_containment_rows(incident_rows: list[dict]) -> list[dict]:
    """One containment_log row for each fired incident."""
    rows = []
    for inc in incident_rows:
        if inc["containment_fired"]:
            rows.append({
                # PK
                "log_id":            str(uuid.uuid4()),
                # required NOT NULL
                "incident_id":       inc["incident_id"],
                "tx_id":             inc["tx_id"],
                "containment_level": inc["containment_level"],
                "action_taken":      "FREEZE_CARD",
                "llm_used":          False,
                "requires_human":    inc["human_review_required"],
                "created_at":        COMMIT_TIMESTAMP,
            })
    return rows


# ── write helpers ─────────────────────────────────────────────────────────────

def _cols_vals(rows: list[dict]) -> tuple[list[str], list[list]]:
    cols = list(rows[0].keys())
    vals = [[r[c] for c in cols] for r in rows]
    return cols, vals


def write_table(db, table: str, rows: list[dict], dry_run: bool) -> None:
    if not rows:
        print(f"  (no rows for {table})")
        return
    if dry_run:
        print(f"  [DRY-RUN] Would write {len(rows)} rows → {table}")
        return
    cols, vals = _cols_vals(rows)
    with db.batch() as batch:
        batch.insert_or_update(table=table, columns=cols, values=vals)
    print(f"  ✓ {len(rows)} rows → {table}")


def verify(db) -> None:
    print("\n=== Row counts after seeding ===")
    with db.snapshot() as s:
        for table in ["drift_incidents", "goal_revision_events", "containment_log"]:
            count = list(s.execute_sql(f"SELECT COUNT(*) FROM {table}"))[0][0]
            status = "✓" if count > 0 else "✗"
            print(f"  {status} {table:<35} {count} rows")


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project",  default="realai-goaldrift-pilot")
    parser.add_argument("--instance", default="pilot-instance")
    parser.add_argument("--database", default="risk-platform-db")
    parser.add_argument("--dry-run",  action="store_true")
    args = parser.parse_args()

    print(f"Loading simulation data from {DATA_DIR} …")
    ats_events = load_json("goal_drift_ats_events.json")
    print(f"  {len(ats_events)} ATS events")

    incident_rows    = make_incident_rows(ats_events)
    revision_rows    = make_revision_rows(ats_events)
    containment_rows = make_containment_rows(incident_rows)

    print(f"\nRows to write:")
    print(f"  drift_incidents      : {len(incident_rows)}")
    print(f"  goal_revision_events : {len(revision_rows)}")
    print(f"  containment_log      : {len(containment_rows)}")

    if args.dry_run:
        print("\n[DRY-RUN] — no data written")
        for t, r in [("drift_incidents", incident_rows),
                     ("goal_revision_events", revision_rows),
                     ("containment_log", containment_rows)]:
            write_table(None, t, r, dry_run=True)
        return

    print(f"\nConnecting → {args.project}/{args.instance}/{args.database}")
    db = spanner.Client(project=args.project) \
                .instance(args.instance) \
                .database(args.database)

    write_table(db, "drift_incidents",      incident_rows,    dry_run=False)
    write_table(db, "goal_revision_events", revision_rows,    dry_run=False)
    write_table(db, "containment_log",      containment_rows, dry_run=False)

    verify(db)
    print("\n✓ Done — run the API checks and reload the portal now.")


if __name__ == "__main__":
    main()
