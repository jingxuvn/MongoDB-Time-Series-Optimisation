import argparse
import csv
from datetime import datetime
from pathlib import Path

from pymongo import MongoClient

# Configuration
DATABASE_NAME = "seg2102_timeseries"
BATCH_SIZE = 5000
DATA_DIR = Path(__file__).parent / "data"

parser = argparse.ArgumentParser()
parser.add_argument(
    "--size",
    type=int,
    choices=[10000, 100000, 1000000],
    default=10000
)
parser.add_argument("--reset", action="store_true")
args = parser.parse_args()

size = args.size
data_file = DATA_DIR / f"iot_data_{size}.csv"

if not data_file.exists():
    raise FileNotFoundError(data_file)

configurations = {
    f"regular_{size}": None,

    f"ts_default_{size}": {
        "timeField": "timestamp",
        "metaField": "sensor_id",
        "granularity": "seconds"
    },

    f"ts_4h_{size}": {
        "timeField": "timestamp",
        "metaField": "sensor_id",
        "bucketMaxSpanSeconds": 14400,
        "bucketRoundingSeconds": 14400
    }
}

client = MongoClient(
    "mongodb://127.0.0.1:27017/",
    serverSelectionTimeoutMS=5000
)

db = client[DATABASE_NAME]

try:
    client.admin.command("ping")

    existing = set(db.list_collection_names())

    for name in configurations:
        if name in existing and not args.reset:
            raise RuntimeError(
                f"{name} already exists. "
                "Use --reset to recreate the test collections."
            )

    for name, options in configurations.items():

        print(f"\nCreating collection: {name}")

        if name in existing:
            db.drop_collection(name)

        # Create collection
        if options is None:
            collection = db.create_collection(name)
        else:
            collection = db.create_collection(
                name, timeseries=options
            )

        # Ensure equivalent query-supporting indexes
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

        # Insert dataset in batches
        batch = []

        with data_file.open(
            "r", encoding="utf-8", newline=""
        ) as file:

            for row in csv.DictReader(file):

                document = {
                    "timestamp": datetime.fromisoformat(
                        row["timestamp"]
                    ),
                    "sensor_id": row["sensor_id"],
                    "temperature": float(row["temperature"]),
                    "humidity": float(row["humidity"])
                }

                batch.append(document)

                if len(batch) >= BATCH_SIZE:
                    collection.insert_many(batch)
                    batch = []

            if batch:
                collection.insert_many(batch)

        # Verify the imported data
        count = collection.count_documents({})

        if count != size:
            raise RuntimeError(
                f"Incorrect record count: {count}"
            )

        print(f"Records inserted: {count:,}")
        print("Indexes:", list(
            collection.index_information().keys()
        ))
        print("Validation: PASSED")

    print("\nDatabase setup completed successfully!")

finally:
    client.close()