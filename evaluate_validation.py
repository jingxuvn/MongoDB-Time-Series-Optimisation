import csv
import json
from pathlib import Path
from statistics import mean

RESULTS_DIR = Path(__file__).resolve().parent / "results"

def read_csv(filename):
    with open(RESULTS_DIR / filename, newline="") as file:
        return list(csv.DictReader(file))

queries = read_csv("validation_query_summary.csv")
storage = read_csv("validation_storage.csv")
insertion = read_csv("validation_insertion.csv")

with open(RESULTS_DIR / "optimizer_recommendations.json") as file:
    recommendations = json.load(file)

QUERY_ORDER = [
    "Q1_Sensor_Range",
    "Q2_All_Sensors",
    "Q3_Aggregation",
    "Q4_Temperature_Filter"
]

DEFAULT = "opt_60m_base_1000000"

candidates = sorted({
    row["configuration"] for row in storage
})

storage_map = {
    row["configuration"]: float(row["total_storage_mib"])
    for row in storage
}

throughput_map = {
    candidate: mean(
        float(row["throughput_records_per_second"])
        for row in insertion
        if row["candidate"] == candidate
    )
    for candidate in candidates
}

query_map = {
    (row["configuration"], row["query"]):
        float(row["mean_latency_ms"])
    for row in queries
}

results = []

for profile, settings in recommendations.items():

    metric_weights = settings["metric_weights"]
    query_weights = settings["query_weights"]

    selected = (
        settings["selected_candidate"].rsplit("_", 1)[0]
        + "_1000000"
    )

    latency = {
        candidate: sum(
            weight * query_map[(candidate, query)]
            for query, weight in zip(
                QUERY_ORDER, query_weights
            )
        )
        for candidate in candidates
    }

    profile_results = []

    for candidate in candidates:

        latency_cost = latency[candidate] / latency[DEFAULT]
        storage_cost = storage_map[candidate] / storage_map[DEFAULT]
        insertion_cost = throughput_map[DEFAULT] / throughput_map[candidate]

        score = sum(
            weight * cost
            for weight, cost in zip(
                metric_weights,
                [latency_cost, storage_cost, insertion_cost]
            )
        )

        profile_results.append({
            "profile": profile,
            "candidate": candidate,
            "weighted_latency_ms": latency[candidate],
            "storage_mib": storage_map[candidate],
            "throughput": throughput_map[candidate],
            "score": score,
            "improvement_pct": (1 - score) * 100,
            "calibration_selected": candidate == selected
        })

    profile_results.sort(key=lambda row: row["score"])

    print(f"\nWorkload: {profile}")

    for rank, row in enumerate(profile_results, start=1):
        row["rank"] = rank
        results.append(row)

        print(
            f"Rank {rank}: {row['candidate']} | "
            f"Score: {row['score']:.4f} | "
            f"Improvement: {row['improvement_pct']:.2f}%"
        )

output = RESULTS_DIR / "validation_scores.csv"

with open(output, "w", newline="") as file:
    writer = csv.DictWriter(
        file, fieldnames=list(results[0].keys())
    )
    writer.writeheader()
    writer.writerows(results)

print("\nFinal validation completed successfully!")
print(f"Results saved to: {output}")