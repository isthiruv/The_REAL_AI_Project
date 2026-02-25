"""
Phase 7 — Vertex AI Vector Search setup
Creates the matching engine index + endpoint for the CC Monitor RAG knowledge base.
Run once after the GCS bucket gs://cc-txn-monitor-prod-rag is created.

Usage:
    pip install google-cloud-aiplatform
    python3 setup_vector_search.py
"""

from google.cloud import aiplatform

PROJECT = "cc-txn-monitor-prod"
REGION  = "us-central1"
BUCKET  = "gs://cc-txn-monitor-prod-rag"

aiplatform.init(project=PROJECT, location=REGION)

print("Creating Vertex AI Vector Search index (768 dims = text-embedding-004)...")
index = aiplatform.MatchingEngineIndex.create_tree_ah_index(
    display_name="cc-specialist-knowledge",
    dimensions=768,
    approximate_neighbors_count=10,
    distance_measure_type="DOT_PRODUCT_DISTANCE",
    shard_size="SHARD_SIZE_SMALL",
    index_update_method="STREAM_UPDATE",
)
print(f"✓ Index created: {index.resource_name}")

print("Creating private index endpoint...")
endpoint = aiplatform.MatchingEngineIndexEndpoint.create(
    display_name="cc-knowledge-endpoint",
    public_endpoint_enabled=False,
    network=f"projects/{PROJECT}/global/networks/cc-monitor-vpc",
)
print(f"✓ Endpoint created: {endpoint.resource_name}")

print("Deploying index to endpoint (this takes ~30 min)...")
endpoint.deploy_index(
    index=index,
    deployed_index_id="cc_knowledge_deployed",
    machine_type="n1-standard-16",
    min_replica_count=1,
    max_replica_count=2,
)
print("✓ Vector Search ready — endpoint:", endpoint.resource_name)
