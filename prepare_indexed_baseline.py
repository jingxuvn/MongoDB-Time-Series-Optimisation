from pymongo import MongoClient

client = MongoClient("mongodb://127.0.0.1:27017/")
db = client["seg2102_timeseries"]

try:
    for size in [10000, 100000, 1000000]:

        source = f"regular_{size}"
        target = f"regular_timeidx_{size}"

        if db[source].count_documents({}) != size:
            raise RuntimeError(f"Invalid source: {source}")

        if target not in db.list_collection_names():
            list(db[source].aggregate([
                {"$out": target}
            ]))

        collection = db[target]

        if collection.count_documents({}) != size:
            raise RuntimeError(f"Invalid target: {target}")

        collection.create_index([
            ("sensor_id", 1),
            ("timestamp", 1)
        ])

        collection.create_index([
            ("timestamp", 1)
        ])

        print(f"{target}: PASSED")

    print("Indexed baseline ready.")

finally:
    client.close()