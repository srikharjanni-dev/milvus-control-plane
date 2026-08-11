#!/usr/bin/env python3
"""
milvus_ops.py — Milvus Operations Demo Script

Demonstrates the full vector-DB lifecycle:
  1. Create a collection with a float-vector field
  2. Insert sample embeddings (random or lightweight sentence-transformer)
  3. Build an IVF_FLAT index
  4. Run a similarity search
  5. Print results and collection stats

Usage:
    pip install pymilvus numpy
    python milvus_ops.py                        # defaults: localhost:19530
    python milvus_ops.py --host milvus --port 19530
"""

import argparse
import sys
import time

import numpy as np
from pymilvus import MilvusClient, DataType

COLLECTION_NAME = "demo_vectors"
DIMENSION = 128
NUM_VECTORS = 2000
TOP_K = 5
BATCH_SIZE = 500


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Milvus Operations Demo")
    p.add_argument("--host", default="localhost", help="Milvus host (default: localhost)")
    p.add_argument("--port", default=19530, type=int, help="Milvus port (default: 19530)")
    return p.parse_args()


def wait_for_milvus(uri: str, retries: int = 10) -> MilvusClient:
    print(f"Connecting to Milvus at {uri}...")
    for attempt in range(1, retries + 1):
        try:
            client = MilvusClient(uri=uri, timeout=5)
            # Quick connectivity test
            client.list_collections()
            print(f"  Connected on attempt {attempt}.")
            return client
        except Exception as exc:
            if attempt == retries:
                print(f"  Could not connect after {retries} attempts: {exc}")
                sys.exit(1)
            print(f"  Attempt {attempt}/{retries} failed, retrying in 5s...")
            time.sleep(5)


def step_create(client: MilvusClient) -> None:
    print(f"\n[1/4] Creating collection '{COLLECTION_NAME}' (dim={DIMENSION})...")
    if client.has_collection(COLLECTION_NAME):
        client.drop_collection(COLLECTION_NAME)
        print("  Dropped previous collection.")

    schema = MilvusClient.create_schema(auto_id=True, enable_dynamic_field=True)
    schema.add_field("id",        DataType.INT64,        is_primary=True)
    schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=DIMENSION)
    schema.add_field("category",  DataType.VARCHAR,      max_length=64)
    schema.add_field("score",     DataType.FLOAT)

    client.create_collection(collection_name=COLLECTION_NAME, schema=schema)
    print(f"  Collection created.")


def step_insert(client: MilvusClient) -> None:
    print(f"\n[2/4] Inserting {NUM_VECTORS} vectors in batches of {BATCH_SIZE}...")
    categories = ["animals", "vehicles", "food", "nature", "technology"]
    np.random.seed(42)
    vectors = np.random.random((NUM_VECTORS, DIMENSION)).astype(np.float32)
    total_inserted = 0

    for start in range(0, NUM_VECTORS, BATCH_SIZE):
        end = min(start + BATCH_SIZE, NUM_VECTORS)
        batch = [
            {
                "embedding": vectors[i].tolist(),
                "category": categories[i % len(categories)],
                "score": float(np.random.uniform(0, 10)),
            }
            for i in range(start, end)
        ]
        result = client.insert(collection_name=COLLECTION_NAME, data=batch)
        total_inserted += result["insert_count"]
        print(f"  Inserted rows {start}–{end-1}  (cumulative: {total_inserted})")

    client.flush(collection_name=COLLECTION_NAME)
    print(f"  Flush complete — {total_inserted} rows committed.")


def step_index(client: MilvusClient) -> None:
    print("\n[3/4] Building IVF_FLAT index on 'embedding' field...")
    index_params = MilvusClient.prepare_index_params()
    index_params.add_index(
        field_name="embedding",
        index_name="ivf_flat_idx",
        # IVF_FLAT chosen for demo clarity: splits vectors into nlist clusters then searches nearest cluster
        index_type="IVF_FLAT",
        metric_type="L2",  # L2 = Euclidean distance
        params={"nlist": 128},
    )
    client.create_index(collection_name=COLLECTION_NAME, index_params=index_params)
    client.load_collection(collection_name=COLLECTION_NAME)
    print("  Index built. Collection loaded into memory.")


def step_search(client: MilvusClient) -> None:
    print(f"\n[4/4] Running similarity search (top-{TOP_K})...")
    np.random.seed(99)
    query_vec = np.random.random((1, DIMENSION)).astype(np.float32).tolist()

    results = client.search(
        collection_name=COLLECTION_NAME,
        data=query_vec,
        anns_field="embedding",
        limit=TOP_K,
        search_params={"metric_type": "L2", "params": {"nprobe": 16}},
        output_fields=["category", "score"],
    )

    hits = results[0]
    print(f"\n  {'Rank':<6} {'ID':<14} {'Distance':<14} {'Category':<14} {'Score'}")
    print(f"  {'-'*58}")
    for rank, hit in enumerate(hits, 1):
        print(
            f"  {rank:<6} {hit['id']:<14} {hit['distance']:<14.6f} "
            f"{hit['entity']['category']:<14} {hit['entity']['score']:.2f}"
        )


def main() -> None:
    args = parse_args()
    uri = f"http://{args.host}:{args.port}"

    client = wait_for_milvus(uri)

    step_create(client)
    step_insert(client)
    step_index(client)
    step_search(client)

    stats = client.get_collection_stats(COLLECTION_NAME)
    print(f"\nCollection stats: row_count = {stats.get('row_count', 'N/A')}")

    client.close()
    print("\n✓ All Milvus operations completed successfully.")


if __name__ == "__main__":
    main()
