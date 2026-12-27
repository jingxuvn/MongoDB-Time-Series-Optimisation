import json
from pathlib import Path

import pandas as pd

RESULTS_DIR = Path(__file__).parent / "results"

BASELINE = "opt_60m_base_100000"

QUERY_NAMES = [
    "Q1_Sensor_Range",
    "Q2_All_Sensors",
    "Q3_Aggregation",
    "Q4_Temperature_Filter"
]

PROFILES = {
    "read_priority": {
        "metric_weights": [0.75, 0.15, 0.10],
        "query_weights": [0.40, 0.35, 0.15, 0.10]
    },

    "balanced": {
        "metric_weights": [0.45, 0.30, 0.25],
        "query_weights": [0.25, 0.25, 0.25, 0.25]
    },

    "ingestion_priority": {
        "metric_weights": [0.20, 0.25, 0.55],
        "query_weights": [0.25, 0.25, 0.25, 0.25]
    }
}

# Load calibration results
query = pd.read_csv(
    RESULTS_DIR / "optimizer_calibration_query_summary.csv"
)

storage = pd.read_csv(
    RESULTS_DIR / "optimizer_calibration_storage.csv"
)

insertion = pd.read_csv(
    RESULTS_DIR / "optimizer_calibration_insertion.csv"
)

# Combine the performance metrics
query_metrics = query.pivot(
    index="configuration",
    columns="query",
    values="mean_latency_ms"
)

storage_metrics = storage.set_index(
    "configuration"
)["total_storage_mib"]

insertion_metrics = insertion.groupby(
    "candidate"
)["throughput_records_per_second"].mean()

metrics = query_metrics.join(
    storage_metrics
).join(
    insertion_metrics.rename("throughput")
)

if len(metrics) != 8:
    raise RuntimeError("Expected eight candidate configurations")

if metrics.isna().any().any():
    raise RuntimeError("Missing calibration measurements")

if (metrics <= 0).any().any():
    raise RuntimeError("Invalid performance measurements")

rankings = []
recommendations = {}

# Evaluate each workload profile
for profile_name, profile in PROFILES.items():

    query_weight = profile["query_weights"]

    wq, ws, wi = profile["metric_weights"]

    weighted_latency = metrics[QUERY_NAMES].mul(
        query_weight,
        axis=1
    ).sum(axis=1)

    # Normalise against the default configuration
    latency_cost = (
        weighted_latency / weighted_latency.loc[BASELINE]
    )

    storage_cost = (
        metrics["total_storage_mib"]
        / metrics.loc[BASELINE, "total_storage_mib"]
    )

    insertion_cost = (
        metrics.loc[BASELINE, "throughput"]
        / metrics["throughput"]
    )

    # Compute the multi-objective cost
    score = (
        wq * latency_cost
        + ws * storage_cost
        + wi * insertion_cost
    )

    ranking = pd.DataFrame({
        "candidate": metrics.index,
        "weighted_latency_ms": weighted_latency.values,
        "storage_mib": metrics["total_storage_mib"].values,
        "throughput": metrics["throughput"].values,
        "latency_cost": latency_cost.values,
        "storage_cost": storage_cost.values,
        "insertion_cost": insertion_cost.values,
        "score": score.values
    })

    ranking = ranking.sort_values(
        ["score", "candidate"]
    ).reset_index(drop=True)

    ranking.insert(0, "profile", profile_name)
    ranking.insert(1, "rank", range(1, len(ranking) + 1))

    rankings.append(ranking)

    selected = ranking.iloc[0]

    recommendations[profile_name] = {
        "selected_candidate": str(selected["candidate"]),
        "score": float(selected["score"]),
        "metric_weights": profile["metric_weights"],
        "query_weights": profile["query_weights"]
    }

    print(f"\nWorkload: {profile_name}")
    print(f"Selected: {selected['candidate']}")
    print(f"Optimisation score: {selected['score']:.4f}")

# Export full rankings
pd.concat(rankings, ignore_index=True).to_csv(
    RESULTS_DIR / "optimizer_rankings.csv",
    index=False
)

# Export recommendations
with open(
    RESULTS_DIR / "optimizer_recommendations.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(recommendations, file, indent=4)

print("\nWorkload-aware optimisation completed!")