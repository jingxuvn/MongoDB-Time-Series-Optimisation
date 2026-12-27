import csv
import random
import time
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

DATABASE_NAME = "seg2102_ingestion_benchmark"

DATASET_SIZES = [10000, 100000, 1000000]
REPETITIONS = 3
BATCH_SIZE = 5000

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_DIR.mkdir(exist_ok=True)

CONFIGURATIONS = {
    "A_Regular": None,

    "A2_Regular_Timestamp": None,

    "B_Default_TS": {
        "timeField": "timestamp",
        "metaField": "sensor_id",
        "granularity": "seconds"
    },

    "C_Custom_4H": {
        "timeField": "timestamp",
        "metaField": "sensor_id",
        "bucketMaxSpanSeconds": 14400,
        "bucketRoundingSeconds": 14400
    }
}

rng = random.Random(45)
run_id = uuid.uuid4().hex[:8]

client = MongoClient(
    "mongodb://127.0.0.1:27017/",
    serverSelectionTimeoutMS=5000,
    w=1
)

db = client[DATABASE_NAME]

results = []


def generate_batches(data_file):

    batch = []

    with data_file.open(
        "r", encoding="utf-8", newline=""
    ) as file:

        for row in csv.DictReader(file):

            batch.append({
                "timestamp": datetime.fromisoformat(
                    row["timestamp"]
                ),
                "sensor_id": row["sensor_id"],
                "temperature": float(row["temperature"]),
                "humidity": float(row["humidity"])
            })

            if len(batch) >= BATCH_SIZE:
                yield batch
                batch = []

        if batch:
            yield batch


def benchmark_insertion(label, options, size, trial):

    collection_name = (
        f"ingest_{run_id}_{size}_{trial}_{label}"
    )

    data_file = DATA_DIR / f"iot_data_{size}.csv"

    if options is None:

        collection = db.create_collection(
            collection_name
        )

    else:

        collection = db.create_collection(
            collection_name,
            timeseries=options
        )

    try:

        # Create indexes before insertion
        index_keys = [
            ("sensor_id", 1),
            ("timestamp", 1)
        ]

        indexes = collection.index_information()

        if not any(
            index["key"] == index_keys
            for index in indexes.values()
        ):
            collection.create_index(index_keys)

        if label == "A2_Regular_Timestamp":
            collection.create_index([
                ("timestamp", 1)
            ])

        # Measure insertion operations
        total_seconds = 0
        batch_count = 0

        for batch in generate_batches(data_file):

            start_time = time.perf_counter()

            result = collection.insert_many(
                batch,
                ordered=True
            )

            total_seconds += (
                time.perf_counter() - start_time
            )

            if not result.acknowledged:
                raise RuntimeError(
                    "Insertion was not acknowledged"
                )

            batch_count += 1

        # Verify inserted records
        record_count = collection.count_documents({})

        if record_count != size:
            raise RuntimeError(
                f"Expected {size}, received {record_count}"
            )

        throughput = record_count / total_seconds

        print(
            f"{label} | "
            f"{size:,} records | "
            f"Trial {trial} | "
            f"{total_seconds:.3f} s | "
            f"{throughput:,.2f} records/s | PASSED"
        )

        return {
            "configuration": label,
            "dataset_size": size,
            "trial": trial,
            "records_inserted": record_count,
            "batch_size": BATCH_SIZE,
            "batch_count": batch_count,
            "insertion_time_seconds": total_seconds,
            "throughput_records_per_second": throughput
        }

    finally:

        # Remove only this temporary benchmark collection
        collection.drop()


try:

    client.admin.command("ping")

    for size in DATASET_SIZES:

        print(f"\nTesting dataset size: {size:,}")

        for trial in range(1, REPETITIONS + 1):

            # Randomise configuration order
            labels = list(CONFIGURATIONS)
            rng.shuffle(labels)

            for label in labels:

                result = benchmark_insertion(
                    label,
                    CONFIGURATIONS[label],
                    size,
                    trial
                )

                results.append(result)

                # Save progress after every trial
                pd.DataFrame(results).to_csv(
                    RESULTS_DIR / "insertion_raw.csv",
                    index=False
                )

    raw_df = pd.DataFrame(results)

    # Calculate summary statistics
    summary = raw_df.groupby([
        "configuration",
        "dataset_size"
    ]).agg(
        trials=("trial", "count"),
        mean_insertion_time_seconds=(
            "insertion_time_seconds", "mean"
        ),
        mean_throughput_records_per_second=(
            "throughput_records_per_second", "mean"
        ),
        median_throughput=(
            "throughput_records_per_second", "median"
        ),
        std_throughput=(
            "throughput_records_per_second", "std"
        )
    ).reset_index()

    summary.to_csv(
        RESULTS_DIR / "insertion_summary.csv",
        index=False
    )

    print("\nInsertion benchmarking completed!")
    print(f"Total experiments: {len(raw_df)}")
    print(
        f"Total inserted records: "
        f"{raw_df['records_inserted'].sum():,}"
    )

    print("\nSummary:")
    print(summary.to_string(index=False))

finally:
    client.close()