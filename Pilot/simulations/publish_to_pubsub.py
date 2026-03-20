"""
publish_to_pubsub.py
====================
Publishes synthetic ATS events from the simulation dataset to a live Pub/Sub topic.

Usage:
    python3 Pilot/simulations/publish_to_pubsub.py \\
        --project=realai-goaldrift-pilot \\
        --topic=agentic-ats \\
        --scenario=S1-CARD-TESTING   # omit to publish all scenarios
        --delay=0.5                   # seconds between events
"""
import argparse, json, os, time
from google.cloud import pubsub_v1

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")


def load_events(scenario_id: str | None = None) -> list[dict]:
    path = os.path.join(DATA_DIR, "goal_drift_ats_events.json")
    with open(path) as f:
        events = json.load(f)
    if scenario_id:
        events = [e for e in events if e["scenario_id"] == scenario_id]
    return events


def publish(project: str, topic: str, events: list[dict], delay: float) -> None:
    publisher = pubsub_v1.PublisherClient()
    topic_path = f"projects/{project}/topics/{topic}"
    print(f"Publishing {len(events)} events → {topic_path}")

    for i, event in enumerate(events):
        data = json.dumps(event).encode()
        attrs = {
            "scenario_id": event["scenario_id"],
            "tx_id": event["tx_id"],
            "goal_type": event["goal_type"],
            "rev": str(event["revision_count"]),
        }
        future = publisher.publish(topic_path, data, **attrs)
        msg_id = future.result()
        print(f"  [{i+1:02d}/{len(events)}] scenario={event['scenario_id']:<22} "
              f"tx={event['tx_id']:<18} "
              f"{event['prev_goal_type']:<10} → {event['goal_type']:<10} "
              f"risk={event['risk_score']:>5.1f}  msg_id={msg_id}")
        if delay > 0 and i < len(events) - 1:
            time.sleep(delay)

    print(f"\n✓ Done. {len(events)} events published.")


def main():
    parser = argparse.ArgumentParser(description="Publish simulation ATS events to Pub/Sub")
    parser.add_argument("--project", default="realai-goaldrift-pilot")
    parser.add_argument("--topic", default="agentic-ats")
    parser.add_argument("--scenario", default=None,
                        help="Specific scenario ID (e.g. S1-CARD-TESTING). Omit for all.")
    parser.add_argument("--delay", type=float, default=0.3,
                        help="Seconds between messages (default 0.3)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print events without publishing")
    args = parser.parse_args()

    events = load_events(args.scenario)
    if not events:
        print(f"No events found for scenario={args.scenario!r}")
        return

    if args.dry_run:
        print(f"[DRY-RUN] Would publish {len(events)} events:")
        for e in events:
            print(f"  {e['scenario_id']:<22} tx={e['tx_id']:<18} "
                  f"{e['prev_goal_type']} → {e['goal_type']}  risk={e['risk_score']}")
        return

    publish(args.project, args.topic, events, args.delay)


if __name__ == "__main__":
    main()
