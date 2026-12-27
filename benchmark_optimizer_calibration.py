import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

DATABASE_NAME = "seg2102_optimizer"
DATASET_SIZES = [100000]
TRIALS = 20

START_DATE = datetime(2026, 1, 1, tzinfo=timezone.utc)

RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

CONFIGURATIONS = {
    f"opt_{minutes}m_{mode}_100000":
    f"opt_{minutes}m_{mode}"
    for minutes in [15, 60, 120, 240]
    for mode in ["base", "timeidx"]
}

WORKLOADS = {
    "Q1_Sensor_Range": 30,
    "Q2_All_Sensors": 15,
    "Q3_Aggregation": 60,
    "Q4_Temperature_Filter": 30
}

rng = random.Random(56)
order_rng = random.Random(57)

client = MongoClient(
    "mongodb://127.0.0.1:27017/",
    serverSelectionTimeoutMS=5000
)

db = client[DATABASE_NAME]

query_results = []
storage_results = []


def execute_query(collection, query_name, start, end, sensor):

    filters = {
        "timestamp": {"$gte": start, "$lt": end}
    }

    if query_name == "Q1_Sensor_Range":
        filters["sensor_id"] = sensor

    elif query_name == "Q4_Temperature_Filter":
        filters["temperature"] = {"$gt": 28}

    if query_name == "Q3_Aggregation":

        pipeline = [
            {"$match": filters},
            {
                "$group": {
                    "_id": "$sensor_id",
                    "avg_temperature": {
                        "$avg": "$temperature"
                    },
                    "avg_humidity": {
                        "$avg": "$humidity"
                    }
                }
            }
        ]

        return list(collection.aggregate(pipeline))

    return list(collection.find(
        filters,
        {
            "_id": 0,
            "timestamp": 1,
            "sensor_id": 1,
            "temperature": 1,
            "humidity": 1
        }
    ))


def result_signature(query_name, documents):

    if query_name == "Q3_Aggregation":
        return sorted(
            (
                d["_id"],
                round(d["avg_temperature"], 8),
                round(d["avg_humidity"], 8)
            )
            for d in documents
        )

    return sorted(
        (
            d["timestamp"],
            d["sensor_id"],
            d["temperature"],
            d["humidity"]
        )
        for d in documents
    )


try:

    client.admin.command("ping")

    for size in DATASET_SIZES:

        print(f"\nBenchmarking {size:,} records")

        collections = {
            label: db[f"{prefix}_{size}"]
            for label, prefix in CONFIGURATIONS.items()
        }

        duration_minutes = size // 100

        # Validate collections and measure storage
        for label, collection in collections.items():

            count = collection.count_documents({})

            if count != size:
                raise ValueError(
                    f"{collection.name}: incorrect count"
                )

            stats = next(collection.aggregate([
                {"$collStats": {"storageStats": {}}}
            ]))["storageStats"]

            data_bytes = stats["storageSize"]
            index_bytes = stats["totalIndexSize"]

            storage_results.append({
                "configuration": label,
                "dataset_size": size,
                "records": count,
                "data_storage_mib": data_bytes / 1024**2,
                "index_storage_mib": index_bytes / 1024**2,
                "total_storage_mib": (
                    data_bytes + index_bytes
                ) / 1024**2
            })

        # Benchmark query workloads
        for query_name, window in WORKLOADS.items():

            print(f"Testing {query_name}...")

            # Unmeasured warm-up
            for collection in collections.values():

                execute_query(
                    collection,
                    query_name,
                    START_DATE,
                    START_DATE + timedelta(minutes=window),
                    "S001"
                )

            for trial in range(1, TRIALS + 1):

                offset = rng.randint(
                    0, duration_minutes - window
                )

                start = START_DATE + timedelta(
                    minutes=offset
                )

                end = start + timedelta(minutes=window)

                sensor = f"S{rng.randint(1, 100):03d}"

                # Randomise execution order
                labels = list(collections)
                order_rng.shuffle(labels)

                reference_signature = None

                for label in labels:

                    collection = collections[label]

                    start_time = time.perf_counter()

                    documents = execute_query(
                        collection,
                        query_name,
                        start,
                        end,
                        sensor
                    )

                    latency_ms = (
                        time.perf_counter() - start_time
                    ) * 1000

                    # Validate query results outside timing
                    signature = result_signature(
                        query_name, documents
                    )

                    if reference_signature is None:
                        reference_signature = signature

                    elif signature != reference_signature:
                        raise RuntimeError(
                            f"Query result mismatch: "
                            f"{query_name}, {size}, {trial}"
                        )

                    query_results.append({
                        "configuration": label,
                        "dataset_size": size,
                        "query": query_name,
                        "trial": trial,
                        "start_time": start.isoformat(),
                        "end_time": end.isoformat(),
                        "sensor_id": sensor,
                        "latency_ms": latency_ms,
                        "records_returned": len(documents)
                    })

    # Export raw query results
    raw_df = pd.DataFrame(query_results)

    raw_df.to_csv(
        RESULTS_DIR / "optimizer_calibration_query_raw.csv",
        index=False
    )

    # Calculate summary statistics
    summary = raw_df.groupby([
        "configuration",
        "dataset_size",
        "query"
    ]).agg(
        executions=("latency_ms", "count"),
        mean_latency_ms=("latency_ms", "mean"),
        median_latency_ms=("latency_ms", "median"),
        std_latency_ms=("latency_ms", "std"),
        p95_latency_ms=(
            "latency_ms",
            lambda x: x.quantile(0.95)
        )
    ).reset_index()

    summary.to_csv(
        RESULTS_DIR / "optimizer_calibration_query_summary.csv",
        index=False
    )

    # Export storage measurements
    storage_df = pd.DataFrame(storage_results)

    storage_df.to_csv(
        RESULTS_DIR / "optimizer_calibration_storage.csv",
        index=False
    )

    print("\nQuery and storage benchmarks completed.")
    print(f"Total measured queries: {len(raw_df)}")
    print("\nStorage results:")

    print(storage_df.to_string(index=False))

finally:
    client.close()