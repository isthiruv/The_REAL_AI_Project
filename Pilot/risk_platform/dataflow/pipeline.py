"""
dataflow/pipeline.py
─────────────────────────────────────────────────────────────────────────
Main Apache Beam pipeline — Goal Drift Risk Platform.

Pipeline topology:
  Pub/Sub (agentic-ats)
    → NormalizeATSEvent     (validate, dedup, enrich)
    → Key by tx_id
    → GoalDriftFSMDetector  (stateful FSM per tx_id)
      (Union with)
    → Window + CountDrift   (sliding window count aggregator)
    → LLMSeverityScorer     (slow path, HIGH/AMBIGUOUS only)
    → ContainmentEngine     (decide level, Pub/Sub callback, Spanner write)
    → Write final incidents to Spanner + Cloud Storage WORM

Run locally (DirectRunner) for testing:
  python pipeline.py --runner=DirectRunner --project=cc-txn-monitor-prod

Deploy to Dataflow:
  python pipeline.py \
    --runner=DataflowRunner \
    --project=cc-txn-monitor-prod \
    --region=us-central1 \
    --temp_location=gs://cc-monitor-dataflow/temp \
    --staging_location=gs://cc-monitor-dataflow/staging \
    --job_name=goal-drift-detector \
    --streaming
"""
from __future__ import annotations

import argparse
import json
import logging
import os

import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions, StandardOptions
from apache_beam.transforms.window import SlidingWindows

from transforms.normalizer import NormalizeATSEvent
from transforms.drift_detector import GoalDriftFSMDetector, CountDriftPerWindow, WINDOW_SIZE_SECS, WINDOW_SLIDE_SECS
from transforms.llm_scorer import LLMSeverityScorer
from transforms.containment import ContainmentEngine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_PROJECT = os.environ.get("GCP_PROJECT", "cc-txn-monitor-prod")
_ATS_SUB  = os.environ.get("ATS_SUBSCRIPTION",  "agentic-ats-sub")
_WORM_BUCKET = os.environ.get("WORM_BUCKET", "cc-monitor-audit-worm")


# ── Utility DoFns ──────────────────────────────────────────────────────────────

class ExtractTxId(beam.DoFn):
    """Parse message, extract ordering key → (tx_id, raw_bytes)."""
    def process(self, element, *args, **kwargs):
        try:
            data = element.data if hasattr(element, "data") else element
            parsed = json.loads(data.decode("utf-8") if isinstance(data, bytes) else data)
            tx_id = parsed.get("tx_id", "unknown")
            yield (tx_id, data)
        except Exception as exc:
            logger.warning("[ExtractTxId] parse error: %s", exc)


class WriteToWORM(beam.DoFn):
    """Write final incident JSON to Cloud Storage WORM bucket as line-separated JSON."""
    def process(self, incident: dict, *args, **kwargs):
        try:
            from google.cloud import storage
            client = storage.Client(project=_PROJECT)
            bucket = client.bucket(_WORM_BUCKET)

            tx_id = incident.get("tx_id", "unknown")
            incident_id = incident.get("incident_id", "unknown")
            path = f"incidents/{tx_id[:2]}/{tx_id}/{incident_id}.json"

            blob = bucket.blob(path)
            blob.upload_from_string(
                json.dumps(incident, default=str),
                content_type="application/json",
            )
            logger.debug("[WORM] Written %s", path)
        except Exception as exc:
            logger.warning("[WORM] write failed: %s", exc)
        yield incident   # pass through


class LogIncident(beam.DoFn):
    """Log final incident for monitoring / debugging."""
    def process(self, incident: dict, *args, **kwargs):
        logger.info(
            "[INCIDENT] tx=%s level=%d fast_sev=%s llm_sev=%s pattern=%s",
            incident.get("tx_id"),
            incident.get("containment_level", 0),
            incident.get("fast_path_severity"),
            incident.get("llm_severity"),
            incident.get("oscillation_pattern"),
        )
        yield incident


# ── Pipeline definition ────────────────────────────────────────────────────────

def build_pipeline(options: PipelineOptions):
    pipeline = beam.Pipeline(options=options)

    sub_path = f"projects/{_PROJECT}/subscriptions/{_ATS_SUB}"

    # ── Read from Pub/Sub ──────────────────────────────────────────────────────
    raw_messages = (
        pipeline
        | "ReadATS" >> beam.io.ReadFromPubSub(
            subscription=sub_path,
            with_attributes=True,
        )
        | "ExtractTxId" >> beam.ParDo(ExtractTxId())
    )

    # ── Normalize & validate ────────────────────────────────────────────────────
    normalized_result = (
        raw_messages
        | "NormalizeATS" >> beam.ParDo(NormalizeATSEvent()).with_outputs(
            NormalizeATSEvent.INVALID_TAG,
            main="valid",
        )
    )
    valid_events = normalized_result["valid"]

    # Key by tx_id for stateful processing
    keyed = valid_events | "KeyByTxId" >> beam.Map(lambda e: (e["tx_id"], e))

    # ── Path A: Stateful FSM detector ─────────────────────────────────────────
    fsm_incidents = (
        keyed
        | "FSMDetect" >> beam.ParDo(GoalDriftFSMDetector())
    )

    # ── Path B: Sliding window count detector ─────────────────────────────────
    window_incidents = (
        valid_events
        | "Timestamps" >> beam.Map(
            lambda e: beam.transforms.window.TimestampedValue(
                e, e.get("timestamp", 0)
            )
        )
        | "SlidingWindow" >> beam.WindowInto(
            SlidingWindows(WINDOW_SIZE_SECS, WINDOW_SLIDE_SECS)
        )
        | "KeyForWindow" >> beam.Map(lambda e: (e["tx_id"], e))
        | "GroupByTx" >> beam.GroupByKey()
        | "CountDrift" >> beam.ParDo(CountDriftPerWindow())
    )

    # ── Merge both paths ───────────────────────────────────────────────────────
    all_incidents = (
        (fsm_incidents, window_incidents)
        | "FlattenIncidents" >> beam.Flatten()
    )

    # ── Slow path: LLM severity scorer ────────────────────────────────────────
    scored = (
        all_incidents
        | "LLMScore" >> beam.ParDo(LLMSeverityScorer())
    )

    # ── Containment engine + Spanner write ────────────────────────────────────
    final = (
        scored
        | "Containment" >> beam.ParDo(ContainmentEngine())
        | "WriteWORM"   >> beam.ParDo(WriteToWORM())
        | "LogFinal"    >> beam.ParDo(LogIncident())
    )

    return pipeline


def main():
    parser = argparse.ArgumentParser(description="Goal Drift Risk Platform — Dataflow pipeline")
    parser.add_argument("--project",  default=_PROJECT)
    parser.add_argument("--region",   default="us-central1")
    parser.add_argument("--job_name", default="goal-drift-detector")
    parser.add_argument("--runner",   default="DataflowRunner")
    parser.add_argument("--temp_location",    default=f"gs://cc-monitor-dataflow/temp")
    parser.add_argument("--staging_location", default=f"gs://cc-monitor-dataflow/staging")
    parser.add_argument("--streaming", action="store_true", default=True)
    known, pipeline_args = parser.parse_known_args()

    options = PipelineOptions(
        pipeline_args,
        project=known.project,
        region=known.region,
        job_name=known.job_name,
        runner=known.runner,
        temp_location=known.temp_location,
        staging_location=known.staging_location,
        streaming=True,
        save_main_session=True,
    )
    options.view_as(StandardOptions).streaming = True

    logger.info("Starting Goal Drift pipeline (runner=%s)", known.runner)
    p = build_pipeline(options)
    result = p.run()
    if known.runner == "DirectRunner":
        result.wait_until_finish()
    else:
        logger.info("Dataflow job submitted. Monitor at: "
                    "https://console.cloud.google.com/dataflow/jobs/%s", known.region)


if __name__ == "__main__":
    main()
