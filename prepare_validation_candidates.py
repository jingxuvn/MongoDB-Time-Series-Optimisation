import csv
import random
import time
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

DATABASE_NAME = "seg2102_validation"
SIZE = 1000000
BUCKET_MINUTES = [60, 120, 240]

SIZE = 1000000
BATCH_SIZE = 5000
REPETITIONS = 3
BUCKET_MINUTES = [60, 120, 240]

BASE_DIR = Path(__file__).parent
DATA_FILE = BASE_DIR / "data" / f"iot_data_{SIZE}.csv"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_DIR.mkdir(exist_ok=True)

client = MongoClient(
    "mongodb://127.0.0.1:27017/",
    serverSelectionTimeoutMS=5000,
    w=1
)

db = client[DATABASE_NAME]

rng = random.Random(55)
run_id = uuid.uuid4().hex[:8]

candidates = []

for minutes in BUCKET_MINUTES:
    for index_mode in ["base"]:

        candidates.append({
            "name": f"opt_{minutes}m_{index_mode}_{SIZE}",
            "bucket_minutes": minutes,
            "index_mode": index_mode
        })

results = []


def read_batches():

    batch = []

    with DATA_FILE.open(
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


try:

    client.admin.command("ping")

    existing = set(db.list_collection_names())

    if any(c["name"] in existing for c in candidates):
        raise RuntimeError(
            "Candidate collections already exist. "
            "Existing collections were not modified."
        )

    for trial in range(1, REPETITIONS + 1):

        order = candidates.copy()
        rng.shuffle(order)

        for candidate in order:

            name = candidate["name"]
            minutes = candidate["bucket_minutes"]
            index_mode = candidate["index_mode"]

            # Retain only the final repetition
            keep_collection = trial == REPETITIONS

            collection_name = (
                name if keep_collection
                else f"tmp_{run_id}_{trial}_{name}"
            )

            options = {
                "timeField": "timestamp",
                "metaField": "sensor_id"
            }

            if minutes == 60:

                options["granularity"] = "seconds"

            else:

                options["bucketMaxSpanSeconds"] = minutes * 60
                options["bucketRoundingSeconds"] = minutes * 60

            collection = db.create_collection(
                collection_name,
                timeseries=options
            )

            completed = False

            try:

                index_keys = [
                    ("sensor_id", 1),
                    ("timestamp", 1)
                ]

                if not any(
                    index["key"] == index_keys
                    for index in collection.index_information().values()
                ):
                    collection.create_index(index_keys)

                if index_mode == "timeidx":
                    collection.create_index([
                        ("timestamp", 1)
                    ])

                # Measure acknowledged insertion calls
                elapsed = 0

                for batch in read_batches():

                    start = time.perf_counter()

                    result = collection.insert_many(
                        batch,
                        ordered=True
                    )

                    elapsed += time.perf_counter() - start

                    if not result.acknowledged:
                        raise RuntimeError("Unacknowledged write")

                count = collection.count_documents({})

                if count != SIZE:
                    raise RuntimeError(
                        f"Incorrect count: {count}"
                    )

                throughput = count / elapsed

                results.append({
                    "candidate": name,
                    "bucket_minutes": minutes,
                    "index_mode": index_mode,
                    "dataset_size": SIZE,
                    "trial": trial,
                    "records_inserted": count,
                    "insertion_time_seconds": elapsed,
                    "throughput_records_per_second": throughput
                })

                pd.DataFrame(results).to_csv(
                    RESULTS_DIR /
                    "validation_insertion.csv",
                    index=False
                )

                completed = True

                print(
                    f"{name} | Trial {trial} | "
                    f"{throughput:,.2f} records/s | PASSED"
                )

            finally:

                if not keep_collection or not completed:
                    collection.drop()

    print("\nCandidate preparation completed!")
    print(f"Candidates: {len(candidates)}")
    print(f"Insertion experiments: {len(results)}")

finally:
    client.close()