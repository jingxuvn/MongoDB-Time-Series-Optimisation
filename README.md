# MongoDB Time-Series Optimisation: Evaluating Storage and Query Performance

SEG2102 — Final Assignment

## Project overview

The implementation evaluates the storage, query latency and insertion throughput of MongoDB collection configurations using synthetic IoT measurements. A workload-aware optimisation selector ranks eight combinations of time-series bucket span and index configuration at 100,000 records. The default and selected bucket spans are subsequently evaluated at 1,000,000 records. The analysis includes paired query comparisons, bootstrap intervals, ranking stability and weight sensitivity.

### Experimental design

| Configuration | Collection and index design |
|---|---|
| A | Regular collection with a compound sensor/timestamp index |
| A2 | Regular collection with the compound index and an additional timestamp index |
| B | Default time-series collection (60-minute maximum bucket span) |
| C | Custom time-series collection (240-minute maximum bucket span) |

The synthetic datasets contain 100 sensors and 10,000, 100,000 or 1,000,000 observations. The dataset generator uses seed 42. The calibration phase evaluates 15-, 60-, 120- and 240-minute bucket spans under base and additional timestamp-index configurations. Validation evaluates the 60-, 120- and 240-minute base-index configurations.

## Experimental environment

| Component | Recorded specification |
|---|---|
| Processor | Intel Core i5-13420H (13th generation), 8 cores, 12 logical processors |
| RAM | 16 GB LPDDR4, 4267 MT/s |
| Storage | NVMe SSD, 477 GB displayed capacity |
| Operating system | Windows 11 Pro, version 26H2, build 26300.9974 |
| Python | 3.13.18 |
| PyMongo | 4.20.3 |
| MongoDB server | 9.0.9 |

The hardware screenshots document system specifications; the displayed instantaneous resource utilisation is not a measurement of benchmark-time utilisation. The installed versions of NumPy, pandas and Matplotlib are not recorded in the environment evidence.

## Reproducibility

### Software prerequisites

- Python 3.11 or later.
- MongoDB server with custom time-series bucket parameters (6.3 or later), accessible at `mongodb://127.0.0.1:27017/`.
- Dependencies in [requirements.txt](requirements.txt): NumPy, pandas, PyMongo and Matplotlib.
- An isolated MongoDB experimental environment with sufficient disk space.

Reference: [MongoDB custom bucketing](https://www.mongodb.com/docs/manual/core/timeseries/timeseries-granularity/).

All commands are executed from the respository root. Full benchmark execution replaces the corresponding CSV outputs in `results/`; the submitted measurements can be retained by using a separate repository copy. Performance measurements depend on hardware, operating system, software versions, database state and concurrent activity. Existing named test collections cause preparation scripts to reject duplicate setup; the `--reset` option of `setup_database.py` drops and recreates its named test collections for the selected size.

### Environment verification

```shell
python -m pip install -r requirements.txt
python verify_environment.py
python test_connection.py
```

### Phase 1 — Dataset and collection preparation

```shell
python generate_data.py
python setup_database.py --size 10000
python setup_database.py --size 100000
python setup_database.py --size 1000000
```

The generator creates the three CSV datasets in `data/`. The database setup creates and validates nine experimental collections.

### Phase 2 — Baseline, extended and insertion benchmarks

```shell
python benchmark.py
python prepare_indexed_baseline.py
python "benchmark _extended.py"
python benchmark_insertion.py
```

The indexed baseline adds three collections to the original nine. The baseline and extended experiments measure 720 and 960 queries, respectively, with four workloads and 20 trials per configuration and dataset size. The insertion experiment measures 36 runs across four configurations, three dataset sizes and three repetitions.

### Phase 3 — Workload-aware calibration

```shell
python prepare_optimizer_candidates.py
python benchmark_optimizer_calibration.py
python optimizer.py
```

The calibration phase contains eight candidates, 24 insertion experiments and 640 measured queries at 100,000 records. The selector normalises weighted query latency and storage against the default configuration, and normalises insertion cost as default throughput divided by candidate throughput. A weighted sum of the three costs determines the ranking; lower composite scores are preferable.

### Phase 4 — Scale validation

```shell
python prepare_validation_candidates.py
python benchmark_validation.py
python evaluate_validation.py
```

Validation contains three candidates, nine insertion experiments and 240 measured queries at 1,000,000 records.

### Phase 5 — Statistical analysis and figures

```shell
python analyse_results.py
```

This analysis reads the recorded CSV files, verifies the recalculated calibration and validation scores against the optimiser exports, and generates nine figures (PNG and PDF) and five derived tables. Bootstrap resampling uses seed 2102 and 10,000 resamples. The script does not modify `results/` and does not require a running MongoDB server. The selector and validation evaluation can also be reproduced from the recorded measurements using `python optimizer.py` and `python evaluate_validation.py`; these recalculate scores rather than rerunning live database experiments.

An alternative output directory is supported for statistical-analysis verification:

```shell
python analyse_results.py --out verification_output
```

## Repository contents

| Location | Content |
|---|---|
| Root Python scripts | Data generation, environment verification, collection preparation, benchmarks, optimisation, validation and analysis |
| [results/](results/) | 19 original benchmark, calibration and validation result files (CSV/JSON) |
| [analysis/](analysis/) | Five statistical analysis and derived-result CSV files |
| [figures/](figures/) | Nine report figures in PNG format |
| [evidence/](evidence/) | Execution screenshots, database evidence and system specifications |

Generated datasets are reproducible through `generate_data.py` and are not distributed as duplicate CSV input files.

### Recorded results

| Experimental phase | Result files |
|---|---|
| Baseline | `baseline_query_raw.csv`, `baseline_query_summary.csv`, `baseline_storage.csv` |
| Extended | `extended_query_raw.csv`, `extended_query_summary.csv`, `extended_storage.csv` |
| Insertion | `insertion_raw.csv`, `insertion_summary.csv` |
| Calibration | `optimizer_calibration_insertion.csv`, `optimizer_calibration_query_raw.csv`, `optimizer_calibration_query_summary.csv`, `optimizer_calibration_storage.csv` |
| Optimisation | `optimizer_rankings.csv`, `optimizer_recommendations.json` |
| Validation | `validation_insertion.csv`, `validation_query_raw.csv`, `validation_query_summary.csv`, `validation_storage.csv`, `validation_scores.csv` |

The [derived analysis tables](analysis/) contain latency summaries, paired differences, calibration scores, validation scores and derived numerical findings. The nine [report figures](figures/) present the experimental pipeline, latency scaling and latency at 1M records, storage, insertion throughput, candidate calibration, scale validation, weight sensitivity and configuration decision guide.

### Optimisation outcomes

| Workload | Calibration selection (100K) | Best validation candidate (1M) | Best validation score | Composite improvement |
|---|---|---|---:|---:|
| Read priority | 120 min, base index | 120 min, base index | 0.9716 | 2.84% |
| Balanced | 120 min, base index | 120 min, base index | 0.9211 | 7.89% |
| Ingestion priority | 240 min, base index | 120 min, base index | 0.8802 | 11.98% |

The ingestion-priority calibration selection of 240 minutes ranks second at the validation scale (score 0.9156; 8.44% composite improvement). The reported percentages are reductions in the composite normalised score relative to the 60-minute reference, not latency reductions. Validation is limited to the three tested base-index configurations.

## Execution evidence

| Evidence | Screenshot |
|---|---|
| Software versions and MongoDB connection | [Environment](evidence/01_environment.jpeg) |
| Dataset generation | [Dataset generation](evidence/02_dataset_generation.jpeg) |
| Collection setup (10,000 records) | [Database setup](evidence/03_database_setup_10000.jpeg) |
| Baseline: 720 queries | [Baseline benchmark](evidence/04_baseline_benchmark.jpeg) |
| Additional timestamp-index baseline | [Indexed baseline](evidence/05_indexed_baseline.jpeg) |
| Extended: 960 queries | [Extended benchmark](evidence/06_extended_benchmark.jpeg) |
| Insertion: 36 experiments | [Insertion benchmark](evidence/07_insertion_benchmark.jpeg) |
| Calibration: eight candidates, 24 insertion runs | [Candidate preparation](evidence/08_calibration_preparation.jpeg) |
| Calibration: 640 queries | [Calibration benchmark](evidence/09_calibration_benchmark.jpeg) |
| Workload-aware ranking | [Optimiser selection](evidence/10_optimizer_selection.jpeg) |
| Validation: three candidates, nine insertion runs | [Validation preparation](evidence/11_validation_preparation.jpeg) |
| Validation: 240 queries | [Validation benchmark](evidence/12_validation_benchmark.jpeg) |
| Final composite scores and rankings | [Validation scores](evidence/13_validation_scores.jpeg) |
| Collection structure and indexes | [Collections](evidence/14_collection_structure.jpeg), [IoT documents](evidence/15_iot_document.jpeg), [Indexes](evidence/16_index_configuration.jpeg) |
| Hardware and operating system | [CPU](evidence/18a_cpu_specifications.png), [RAM](evidence/18b_memory_specifications.png), [Storage](evidence/18c_storage_specifications.png), [Windows version](evidence/supporting/windows_version.jpeg) |
| Statistical analysis execution | [Nine figures and five tables](evidence/19_analysis_execution.png) |
| Query-plan inspection | [Query plan screenshots](evidence/query_plans/) |

MongoDB query-plan diagnostics illustrate query execution behaviour, while quantitative performance comparisons are based on repeated benchmark measurements recorded in results/.
