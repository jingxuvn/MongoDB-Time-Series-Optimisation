"""Analyse the SEG2102 benchmark results and draw the report figures.

Reads the CSV files in results/ (it never writes there) and creates
  figures/   Fig. 1 to Fig. 9 as 400 dpi PNG and vector PDF
  analysis/  the derived tables used in the report

Usage:  python analyse_results.py [--results results] [--out .]
Needs:  numpy, pandas, matplotlib.  MongoDB is not required.
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyBboxPatch

parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
parser.add_argument("--results", type=Path, default=Path(__file__).parent / "results")
parser.add_argument("--out", type=Path, default=Path(__file__).parent)
args = parser.parse_args()
RES, FIG, TAB = args.results, args.out / "figures", args.out / "analysis"
FIG.mkdir(parents=True, exist_ok=True)
TAB.mkdir(parents=True, exist_ok=True)

SEED, RESAMPLES = 2102, 10_000
SIZES = [10_000, 100_000, 1_000_000]
SIZE_LABELS = ["10K", "100K", "1M"]
CONFIGS = {"A_Regular": "A", "A2_Regular_Timestamp": "A2",
           "B_Default_TS": "B", "C_Custom_4H": "C"}
LONG = {"A": "A: regular", "A2": "A2: regular + time index",
        "B": "B: time series, 60 min", "C": "C: time series, 240 min"}
QUERIES = {"Q1_Sensor_Range": "Q1", "Q2_All_Sensors": "Q2",
           "Q3_Aggregation": "Q3", "Q4_Temperature_Filter": "Q4"}
QUERY_TITLES = {"Q1": "Q1: one sensor, 30 min", "Q2": "Q2: all sensors, 15 min",
                "Q3": "Q3: aggregation, 60 min", "Q4": "Q4: filter > 28 °C, 30 min"}
# metric weights (latency, storage, ingestion) and Q1-Q4 weights, as in optimizer.py
PROFILES = {"read_priority": ([.75, .15, .10], [.40, .35, .15, .10]),
            "balanced": ([.45, .30, .25], [.25] * 4),
            "ingestion_priority": ([.20, .25, .55], [.25] * 4)}
PROFILE_LABELS = {"read_priority": "Read priority", "balanced": "Balanced",
                  "ingestion_priority": "Ingestion priority"}
# One colour per design. 60 min = B and 240 min = C, so they share a colour.
COLOUR = {"A": "#257de0", "A2": "#f47230", "B": "#00b894", "C": "#f2a600",
          60: "#00b894", 120: "#6a4ce2", 240: "#f2a600"}
MARKER = {"A": "o", "A2": "s", "B": "^", "C": "D", 60: "^", 120: "o", 240: "D"}
INK, MUTED, GRID = "#191919", "#555555", "#dddddd"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
    "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8,
    "xtick.labelsize": 7.5, "ytick.labelsize": 7.5, "legend.fontsize": 7.5,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": MUTED, "axes.linewidth": .6, "axes.labelcolor": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "xtick.labelcolor": INK,
    "ytick.labelcolor": INK, "axes.axisbelow": True, "grid.color": GRID,
    "grid.linewidth": .5, "legend.frameon": False, "pdf.fonttype": 42})
ONE_COL, TWO_COL = 3.45, 7.1          # IEEE column widths in inches


def save(fig, name):
    fig.savefig(FIG / f"{name}.png", dpi=400, bbox_inches="tight", pad_inches=.03)
    fig.savefig(FIG / f"{name}.pdf", bbox_inches="tight", pad_inches=.03)
    plt.close(fig)


def load(name):
    return pd.read_csv(RES / name)


# ---------------------------------------------------------------- load data
raw = load("extended_query_raw.csv")
raw["config"], raw["q"] = raw.configuration.map(CONFIGS), raw["query"].map(QUERIES)
storage = load("extended_storage.csv")
storage["config"] = storage.configuration.map(CONFIGS)
ins = load("insertion_raw.csv")
ins["config"] = ins.configuration.map(CONFIGS)
cal_q, cal_s, cal_i = (load(f"optimizer_calibration_{x}.csv")
                       for x in ("query_raw", "storage", "insertion"))
val_q, val_s, val_i = (load(f"validation_{x}.csv")
                       for x in ("query_raw", "storage", "insertion"))
for frame in (cal_q, val_q):
    frame["q"] = frame["query"].map(QUERIES)
Q, C = list(QUERY_TITLES), list(LONG)
assert (len(raw), len(ins), len(cal_q), len(val_q)) == (960, 36, 640, 240)

rng = np.random.default_rng(SEED)

# ---------------------------------------------------------------- latency
latency = raw.groupby(["dataset_size", "q", "config"]).latency_ms.agg(
    mean="mean", median="median", sd="std", p95=lambda x: x.quantile(.95)).reset_index()
latency.to_csv(TAB / "latency_summary.csv", index=False)


def paired(frame, label, x, y, query):
    """Mean of x - y over trials that used the same query window, with a 95%
    percentile-bootstrap interval. Trials are resampled as pairs."""
    p = frame[frame.q == query].pivot(index="trial", columns=label, values="latency_ms")
    d = (p[x] - p[y]).to_numpy()
    lo, hi = np.percentile(rng.choice(d, (RESAMPLES, len(d))).mean(1), [2.5, 97.5])
    return {"query": query, "comparison": f"{x} - {y}", "difference_ms": d.mean(),
            "ci_low": lo, "ci_high": hi, "first_faster_of_20": int((d < 0).sum())}


rows = []
for size in SIZES:
    part = raw[raw.dataset_size == size]
    for x, y in [("A2", "A"), ("B", "A2"), ("C", "B")]:
        rows += [{"dataset_size": size, "stage": "extended",
                  **paired(part, "config", x, y, q)} for q in Q]
for m in (120, 240):
    rows += [{"dataset_size": 1_000_000, "stage": "validation",
              **paired(val_q, "configuration", f"opt_{m}m_base_1000000",
                       "opt_60m_base_1000000", q)} for q in Q]
pairs = pd.DataFrame(rows)
pairs.to_csv(TAB / "paired_differences.csv", index=False)

# ---------------------------------------------------------------- scoring


def score_table(q_raw, stor, insertion, reference):
    """Recompute the optimiser cost from raw trials (same formula as optimizer.py)."""
    lat = q_raw.pivot_table(index="configuration", columns="q", values="latency_ms")
    size = stor.set_index("configuration").total_storage_mib
    thr = insertion.groupby("candidate").throughput_records_per_second.mean()
    out = []
    for name, (w, qw) in PROFILES.items():
        weighted = lat[Q] @ np.array(qw)
        for c in lat.index:
            costs = (weighted[c] / weighted[reference], size[c] / size[reference],
                     thr[reference] / thr[c])
            out.append({"profile": name, "candidate": c, "weighted_latency_ms": weighted[c],
                        "storage_mib": size[c], "throughput": thr[c], "latency_cost": costs[0],
                        "storage_cost": costs[1], "ingestion_cost": costs[2],
                        "score": float(np.dot(w, costs))})
    t = pd.DataFrame(out)
    t["rank"] = t.groupby("profile").score.rank().astype(int)
    return t


def rank_stability(q_raw, stor, insertion, reference, n=RESAMPLES):
    """Share of bootstrap resamples (query trials and insertion runs) in which
    each candidate has the lowest cost, plus a 95% interval for its score."""
    names = sorted(stor.configuration)
    ref = names.index(reference)
    lat = np.stack([q_raw[q_raw.q == q].pivot(index="trial", columns="configuration",
                    values="latency_ms")[names].to_numpy() for q in Q])
    thr = np.stack([insertion[insertion.candidate == c].throughput_records_per_second
                    for c in names])
    size = stor.set_index("configuration").total_storage_mib[names].to_numpy()
    means = np.stack([lat[k][rng.integers(0, 20, (n, 20))].mean(1) for k in range(4)], 1)
    t = np.stack([row[rng.integers(0, 3, (n, 3))].mean(1) for row in thr], 1)
    out = []
    for name, (w, qw) in PROFILES.items():
        weighted = np.einsum("q,nqc->nc", qw, means)
        s = (w[0] * weighted / weighted[:, [ref]] + w[1] * size / size[ref]
             + w[2] * t[:, [ref]] / t)
        for i, c in enumerate(names):
            lo, hi = np.percentile(s[:, i], [2.5, 97.5])
            out.append({"profile": name, "candidate": c, "score_low": lo, "score_high": hi,
                        "share_ranked_first": (s.argmin(1) == i).mean()})
    return pd.DataFrame(out)


REF_CAL, REF_VAL = "opt_60m_base_100000", "opt_60m_base_1000000"
cal = score_table(cal_q, cal_s, cal_i, REF_CAL).merge(
    rank_stability(cal_q, cal_s, cal_i, REF_CAL))
val = score_table(val_q, val_s, val_i, REF_VAL).merge(
    rank_stability(val_q, val_s, val_i, REF_VAL))
cal.to_csv(TAB / "calibration_scores.csv", index=False)
val.to_csv(TAB / "validation_scores.csv", index=False)
# The recomputed scores must match the optimiser's own exports.
for mine, theirs in ((cal, "optimizer_rankings.csv"), (val, "validation_scores.csv")):
    m = mine.merge(load(theirs), on=["profile", "candidate"], suffixes=("", "_x"))
    assert len(m) == len(mine) and np.allclose(m.score, m.score_x)

# ---------------------------------------------------------------- derived figures
thr = ins.groupby(["dataset_size", "config"]).throughput_records_per_second.agg(["mean", "std"])
tot = storage.set_index(["dataset_size", "config"]).total_storage_mib
lat = latency.set_index(["dataset_size", "q", "config"])["mean"]
M = 1_000_000
extra_us = (1 / thr.loc[(M, "A2"), "mean"] - 1 / thr.loc[(M, "A"), "mean"]) * 1e6
saved_ms = lat[M, "Q2", "A"] - lat[M, "Q2", "A2"]
vt = val_i.pivot(index="trial", columns="bucket_minutes", values="throughput_records_per_second")
vb = val[val.profile == "balanced"].set_index("candidate")
c120 = vb.loc["opt_120m_base_1000000"]
facts = {
    "A Q2 latency growth, 10K to 1M (times)": lat[M, "Q2", "A"] / lat[10_000, "Q2", "A"],
    "A2 extra insert time per record at 1M (microseconds)": extra_us,
    "Q2 time saved by A2 at 1M (ms)": saved_ms,
    "Inserted records whose extra cost equals one Q2 saving": saved_ms * 1000 / extra_us,
    "B vs A2 storage reduction at 1M (%)": 100 * (1 - tot[M, "B"] / tot[M, "A2"]),
    "B vs A2 throughput ratio at 1M": thr.loc[(M, "B"), "mean"] / thr.loc[(M, "A2"), "mean"],
    "Validation: 120 vs 60 min throughput gain, all runs (%)":
        100 * (vt[120].mean() / vt[60].mean() - 1),
    "Validation: same gain without run 1 (%)":
        100 * (vt[120].loc[2:].mean() / vt[60].loc[2:].mean() - 1),
    "Same 60 min design, extended / validation throughput":
        thr.loc[(M, "B"), "mean"] / vt[60].mean(),
    "Same 240 min design, extended / validation storage":
        tot[M, "C"] / val_s.set_index("configuration").total_storage_mib["opt_240m_base_1000000"],
}
# Scores if the reference had reached the 60 min throughput of the extended run
for name, (w, _) in PROFILES.items():
    r = val[(val.profile == name) & val.candidate.str.contains("120m")].iloc[0]
    facts[f"120 min score with extended-run reference throughput, {name}"] = (
        w[0] * r.latency_cost + w[1] * r.storage_cost
        + w[2] * thr.loc[(M, "B"), "mean"] / r.throughput)
# Latency weight at which 120 min stops beating 60 min (storage:ingestion = 30:25)
wl = np.linspace(0, 1, 1001)
curves = {}
for m in (120, 240):
    r = vb.loc[f"opt_{m}m_base_1000000"]
    curves[m] = wl * r.latency_cost + (1 - wl) * (30 * r.storage_cost + 25 * r.ingestion_cost) / 55
    facts[f"Latency weight where {m} min reaches cost 1.0"] = wl[np.argmin(abs(curves[m] - 1))]
q4 = raw[(raw.q == "Q4") & (raw.dataset_size == M) & (raw.config == "B")]
facts["B, Q4 at 1M: correlation of latency and records returned"] = (
    q4.latency_ms.corr(q4.records_returned))
facts["Q4 at 1M: windows of 20 returning fewer than 10 records"] = (q4.records_returned < 10).sum()
pd.Series(facts, name="value").rename_axis("quantity").to_csv(TAB / "derived_facts.csv")

# ================================================================ figures


def box(ax, x, y, w, h, title, body="", fill="#eef4fc", edge="#257de0", size=7.5):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, linewidth=.8, facecolor=fill,
                 edgecolor=edge, boxstyle="round,pad=0,rounding_size=.06"))
    if body:
        ax.text(x, y + h * .2, title, ha="center", va="center", weight="bold", fontsize=size)
        ax.text(x, y - h * .2, body, ha="center", va="center", fontsize=size - .5)
    else:
        ax.text(x, y, title, ha="center", va="center", fontsize=size)


def arrow(ax, a, b, text="", dx=.06, ha="left"):
    ax.annotate("", b, a, arrowprops={"arrowstyle": "-|>", "lw": .8, "color": MUTED,
                                      "shrinkA": 0, "shrinkB": 0, "mutation_scale": 8})
    if text:
        ax.text((a[0] + b[0]) / 2 + dx, (a[1] + b[1]) / 2, text, fontsize=7, ha=ha, va="center",
                style="italic")


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set(xlim=(0, w), ylim=(0, h))
    ax.axis("off")
    fig.subplots_adjust(0, 0, 1, 1)
    return fig, ax


# Fig. 1: experimental pipeline (wording from the methodology section)
steps = [("1. Synthetic data generation", "100 sensors; 10K, 100K and 1M records; deterministic seed"),
         ("2. Collection preparation", "A, A2, B and C; matching data and relevant indexes"),
         ("3. Baseline and extended benchmarks", "Four query workloads, insertion throughput, storage"),
         ("4. Candidate calibration (100K records)", "Four bucket spans × two index configurations"),
         ("5. Workload-aware ranking", "Normalise costs, apply profile weights, select lowest score"),
         ("6. Scale validation (1M records)", "60-minute default and selected 120/240-minute spans"),
         ("7. Export reproducible results", "Raw trials, summaries, rankings and validation scores")]
fig, ax = canvas(ONE_COL, 4.0)
ys = np.linspace(3.77, .23, len(steps))
for i, (y, (t, b)) in enumerate(zip(ys, steps)):
    tuned = i in (3, 4, 5)
    box(ax, ONE_COL / 2, y, 3.3, .40, t, b, *(("#f1eefc", "#6a4ce2") if tuned else ()))
    if i:
        arrow(ax, (ONE_COL / 2, ys[i - 1] - .2), (ONE_COL / 2, y + .2))
save(fig, "fig1_pipeline")

# Fig. 2: latency against dataset size
fig, axes = plt.subplots(1, 4, figsize=(TWO_COL, 2.1), sharey=True)
for ax, q in zip(axes, Q):
    for c in C:
        ax.plot(SIZES, [lat[s, q, c] for s in SIZES], color=COLOUR[c], marker=MARKER[c],
                lw=1.6, ms=4.5, mec="white", mew=.6, label=LONG[c])
    ax.set(xscale="log", yscale="log", title=QUERY_TITLES[q], xlabel="Records stored")
    ax.set_xticks(SIZES, SIZE_LABELS)
    ax.minorticks_off()
    ax.set_yticks([1, 10, 100, 1000], ["1", "10", "100", "1,000"])
    ax.grid(axis="y")
axes[0].set_ylabel("Mean latency (ms, log scale)")
fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncol=4,
           bbox_to_anchor=(.5, -.1))
fig.tight_layout(w_pad=.8)
save(fig, "fig2_latency_scaling")

# Fig. 3: latency at 1M without A, 95% bootstrap interval of the mean
fig, ax = plt.subplots(figsize=(ONE_COL, 2.35))
for k, c in enumerate(["A2", "B", "C"]):
    for i, q in enumerate(Q):
        v = raw[(raw.dataset_size == M) & (raw.q == q) & (raw.config == c)].latency_ms.to_numpy()
        lo, hi = np.percentile(rng.choice(v, (RESAMPLES, len(v))).mean(1), [2.5, 97.5])
        x = i + (k - 1) * .27
        ax.bar(x, v.mean(), .24, color=COLOUR[c], label=LONG[c] if i == 0 else None)
        ax.errorbar(x, v.mean(), [[v.mean() - lo], [hi - v.mean()]], color=INK, lw=.7, capsize=1.8)
        ax.text(x, hi + .25, f"{v.mean():.1f}", ha="center", fontsize=6.8)
ax.set_xticks(range(4), ["Q1\none sensor", "Q2\nall sensors", "Q3\naggregation", "Q4\nfilter"])
ax.set(ylabel="Mean latency (ms)", ylim=(0, 18))
ax.tick_params(axis="x", length=0)
ax.grid(axis="y")
ax.legend(loc="upper left", handlelength=1, borderpad=0, labelspacing=.25)
save(fig, "fig3_latency_1m")

# Fig. 4: storage at 1M, data and index
fig, ax = plt.subplots(figsize=(ONE_COL, 1.75))
s1 = storage[storage.dataset_size == M].set_index("config")
for i, c in enumerate(C):
    d, x = s1.loc[c, "data_storage_mib"], s1.loc[c, "index_storage_mib"]
    ax.barh(i, d, .6, color="#44546a", ec="white", lw=.8, label="Data" if i == 0 else None)
    ax.barh(i, x, .6, left=d, color="#aeb9c5", ec="white", lw=.8, label="Indexes" if i == 0 else None)
    ax.text(d + x + .8, i, f"{d + x:.2f}", va="center", fontsize=7.5)
ax.set_yticks(range(4), ["A", "A2", "B", "C"])
ax.invert_yaxis()
ax.set(xlabel="Allocated storage at 1M records (MiB)", xlim=(0, 66))
ax.tick_params(axis="y", length=0)
ax.grid(axis="x")
ax.legend(loc="lower right", handlelength=1)
save(fig, "fig4_storage")

# Fig. 5: insertion throughput, individual runs shown
fig, ax = plt.subplots(figsize=(ONE_COL, 2.3))
for k, c in enumerate(C):
    for i, s in enumerate(SIZES):
        v = ins[(ins.config == c) & (ins.dataset_size == s)].throughput_records_per_second / 1000
        x = i + (k - 1.5) * .21
        ax.bar(x, v.mean(), .185, color=COLOUR[c], label=c if i == 0 else None)
        ax.scatter([x] * 3, v, s=7, color="white", ec=INK, lw=.6, zorder=3)
ax.set_xticks(range(3), SIZE_LABELS)
ax.set(xlabel="Records inserted", ylabel="Thousand records per second", ylim=(0, 250))
ax.tick_params(axis="x", length=0)
ax.grid(axis="y")
ax.legend(ncol=4, loc="upper center", handlelength=1, columnspacing=1.4)
save(fig, "fig5_throughput")

# Fig. 6: calibration scores
fig, ax = plt.subplots(figsize=(ONE_COL, 2.5))
order = [f"opt_{m}m_{k}_100000" for m in (15, 60, 120, 240) for k in ("base", "timeidx")]
grid = cal.pivot(index="candidate", columns="profile", values="score").loc[order, list(PROFILES)]
ax.imshow(grid, aspect="auto", vmin=.95, vmax=1.6, cmap=LinearSegmentedColormap.from_list(
    "blue", ["#eef4fc", "#257de0"]))
for (i, j), s in np.ndenumerate(grid.to_numpy()):
    best = s == grid.iloc[:, j].min()
    ax.text(j, i, f"{s:.3f}", ha="center", va="center", fontsize=7.5,
            weight="bold" if best else "normal", color="white" if s > 1.4 else INK)
    if best:
        ax.add_patch(plt.Rectangle((j - .47, i - .45), .94, .9, fill=False, ec=INK, lw=1.3))
ax.set_xticks(range(3), PROFILE_LABELS.values())
ax.set_yticks(range(8), [f"{m} min{e}" for m in (15, 60, 120, 240) for e in ("", " + time index")])
ax.tick_params(length=0)
ax.xaxis.tick_top()
ax.spines[:].set_visible(False)
save(fig, "fig6_calibration")

# Fig. 7: scores at 100K and 1M with bootstrap intervals
fig, axes = plt.subplots(1, 3, figsize=(TWO_COL, 2.05), sharey=True)
for ax, p in zip(axes, PROFILES):
    for m, dx in ((60, 0), (120, -.08), (240, .08)):
        r = [t[(t.profile == p) & (t.candidate == f"opt_{m}m_base_{n}")].iloc[0]
             for t, n in ((cal, 100_000), (val, M))]
        y = np.array([a.score for a in r])
        err = [[a.score - a.score_low for a in r], [a.score_high - a.score for a in r]]
        x = np.array([0, 1]) + dx
        if m == 60:
            ax.plot([-.3, 1.3], [1, 1], color=COLOUR[60], lw=1.4, ls="--", label="60 min (reference = 1)")
            continue
        ax.errorbar(x, y, err, color=COLOUR[m], marker=MARKER[m], ms=5, mec="white", mew=.6,
                    lw=1.6, elinewidth=.8, capsize=2, label=f"{m} min")
        for a, row in zip(x, r):          # 240 min labels above, 120 min labels below
            top = m == 240
            ax.text(a, row.score_high + .012 if top else row.score_low - .012,
                    f"{row.score:.3f}", fontsize=7, ha="center", va="bottom" if top else "top",
                    bbox={"fc": "white", "ec": "none", "pad": .6})
    ax.set_xticks([0, 1], ["100K\n(calibration)", "1M\n(validation)"])
    ax.set(title=PROFILE_LABELS[p], xlim=(-.4, 1.4), ylim=(.74, 1.28))
    ax.grid(axis="y")
axes[0].set_ylabel("Combined cost (lower is better)")
fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncol=3,
           bbox_to_anchor=(.5, -.09))
fig.tight_layout(w_pad=.8)
save(fig, "fig7_scale_validation")

# Fig. 8: sensitivity of the 1M ranking to the latency weight
fig, ax = plt.subplots(figsize=(ONE_COL, 2.1))
ax.axhline(1, color=COLOUR[60], lw=1.4, ls="--")
ax.text(.01, 1.008, "60 min (reference)", fontsize=7.5, va="bottom")
for m in (120, 240):
    ax.plot(wl, curves[m], color=COLOUR[m], lw=1.8)
    at = facts[f"Latency weight where {m} min reaches cost 1.0"]
    ax.plot(at, 1, MARKER[m], color=COLOUR[m], ms=6, mec="white", mew=.7, zorder=4)
    ax.annotate(f"{at:.2f}", (at, 1), (0, 7), textcoords="offset points", ha="center", fontsize=7.5)
ax.text(.72, 1.17, "240 min", fontsize=7.5, ha="right")
ax.text(.60, .925, "120 min", fontsize=7.5, ha="left")
ax.set(xlabel="Weight given to latency", ylabel="Combined cost", xlim=(0, 1), ylim=(.75, 1.28))
ax.grid(axis="y")
save(fig, "fig8_weight_sensitivity")

# Fig. 9: decision guide
fig, ax = canvas(ONE_COL, 3.35)
q_fill, a_fill = ("#ffffff", MUTED), ("#e6f7f3", "#00b894")
box(ax, 1.72, 3.10, 3.3, .40, "Unique keys, schema validation or\ntransactional writes required?", "", *q_fill)
box(ax, .88, 2.22, 1.60, .44, "Latency the\ndominant priority?", "", *q_fill)
box(ax, 2.62, 2.22, 1.50, .44, "Fleet-wide time\nqueries needed?", "", *q_fill)
box(ax, 1.46, 1.30, 1.26, .66, "Raw fleet retrieval first,\nwith extra storage and\nslower inserts accepted?", "", *q_fill, size=7)
for x, t in ((.43, "D: 120 min\nspan, no\nextra index"), (1.29, "B: 60 min\ndefault\ntime series"),
             (2.15, "A2: regular\nplus timestamp\nindex"), (3.01, "A: regular,\ncompound\nindex only")):
    box(ax, x, .34, .80, .58, t, "", *a_fill, size=7)
arrow(ax, (.88, 2.90), (.88, 2.44), "No")
arrow(ax, (2.62, 2.90), (2.62, 2.44), "Yes")
arrow(ax, (.43, 2.00), (.43, .63), "No")
arrow(ax, (1.29, 2.00), (1.29, 1.63), "Yes")
arrow(ax, (1.29, .97), (1.29, .63), "No")
arrow(ax, (1.94, .97), (1.94, .63), "Yes", dx=-.05, ha="right")
arrow(ax, (2.35, 2.00), (2.35, .63), "Yes")
arrow(ax, (3.01, 2.00), (3.01, .63), "No")
save(fig, "fig9_decision_guide")

print(pd.Series(facts).to_string(float_format=lambda v: f"{v:,.4f}"))
print(f"\nSaved 9 figures to {FIG} and 5 tables to {TAB}")
