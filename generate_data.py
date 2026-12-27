from pathlib import Path

import numpy as np
import pandas as pd

# Experimental parameters
SEED = 42
NUM_SENSORS = 100
DATASET_SIZES = [10_000, 100_000, 1_000_000]
START_DATE = "2026-01-01 00:00:00"

OUTPUT_DIR = Path(__file__).parent / "data"
OUTPUT_DIR.mkdir(exist_ok=True)

rng = np.random.default_rng(SEED)

# Generate timestamps and sensor identifiers
max_records = max(DATASET_SIZES)
num_minutes = max_records // NUM_SENSORS

timestamps = pd.date_range(
    start=START_DATE,
    periods=num_minutes,
    freq="min",
    tz="UTC"
)

sensor_ids = np.array([
    f"S{i:03d}" for i in range(1, NUM_SENSORS + 1)
])

time_values = np.repeat(timestamps, NUM_SENSORS)
sensor_values = np.tile(sensor_ids, num_minutes)

# Simulate environmental patterns
minutes = np.repeat(np.arange(num_minutes), NUM_SENSORS)
daily_cycle = np.sin(2 * np.pi * minutes / 1440)

sensor_offsets = rng.normal(0, 0.8, NUM_SENSORS)
offsets = np.tile(sensor_offsets, num_minutes)

temperature = (
    27
    + 3 * daily_cycle
    + offsets
    + rng.normal(0, 0.5, max_records)
)

humidity = (
    70
    - 5 * daily_cycle
    + rng.normal(0, 2, max_records)
)

# Construct the dataset
df = pd.DataFrame({
    "timestamp": time_values,
    "sensor_id": sensor_values,
    "temperature": np.round(temperature, 2),
    "humidity": np.round(np.clip(humidity, 35, 95), 2)
})

# Export and validate each dataset
for size in DATASET_SIZES:
    subset = df.iloc[:size].copy()

    assert len(subset) == size
    assert subset.isna().sum().sum() == 0
    assert not subset.duplicated(
        subset=["timestamp", "sensor_id"]
    ).any()

    output_file = OUTPUT_DIR / f"iot_data_{size}.csv"

    subset.to_csv(
        output_file,
        index=False,
        date_format="%Y-%m-%dT%H:%M:%SZ"
    )

    print(f"\nDataset: {output_file.name}")
    print(f"Records: {len(subset):,}")
    print(f"Sensors: {subset['sensor_id'].nunique()}")
    print(f"Missing values: {subset.isna().sum().sum()}")
    print(f"File size: {output_file.stat().st_size / 1024**2:.2f} MB")

print("\nDataset generation completed successfully!")