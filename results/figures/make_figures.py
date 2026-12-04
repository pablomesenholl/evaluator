"""Publication figures from the 40 retained, revised benchmark scores.

Run with an analysis interpreter containing results/requirements.txt and
matplotlib. Reads the existing collector; never maps, captures or rescores runs.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "evaluator-results-matplotlib"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import LogLocator, NullFormatter, ScalarFormatter
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from results.collect import collect

OUTPUT = Path(__file__).resolve().parent
BENCHMARKS = ("fodo-no-spacecharge-precise", "fodo-no-spacecharge-vague", "dba-cof", "dba-lattice")
LABELS = {BENCHMARKS[0]: "FODO\nprecise", BENCHMARKS[1]: "FODO\nvague",
          BENCHMARKS[2]: "DBA\nCOF", BENCHMARKS[3]: "DBA\nlattice"}
MODELS = {"codex": ("Codex", "#0072B2", "o"), "minimax": ("MiniMax", "#E69F00", "D")}
OFFSETS = {"codex": -.17, "minimax": .17}
JITTER = np.linspace(-.12, .12, 5)
STYLE = {"font.family": "serif", "font.serif": ["DejaVu Serif"],
         "mathtext.fontset": "dejavuserif", "font.size": 10,
         "axes.labelsize": 11, "axes.linewidth": .7,
         "legend.fontsize": 9, "legend.frameon": False,
         "xtick.labelsize": 9, "ytick.labelsize": 10,
         "lines.linewidth": 1.8, "pdf.fonttype": 42, "ps.fonttype": 42}
METRICS = ("wall_minutes", "input_tokens_including_cache", "output_tokens", "envelope_error_pct",
           "emittance_error_pct", "cof_closure", "lattice_tune_error", "parser_failures",
           "input_repairs", "simulation_executions")
PHYSICS_BENCHMARKS = {"envelope_error_pct": BENCHMARKS[:2], "emittance_error_pct": BENCHMARKS[:2],
                      "cof_closure": ("dba-cof",), "lattice_tune_error": ("dba-lattice",)}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def numeric(values):
    return pd.to_numeric(values, errors="coerce").to_numpy(dtype=float, na_value=np.nan)


def strict_max(frame, columns):
    """A missing plane is not a demonstrated per-run maximum."""
    return np.max(np.column_stack([numeric(frame[c]) for c in columns]), axis=1)


def uniform_threshold(checks, names):
    values = numeric(checks.loc[checks["check"].isin(names), "tolerance"])
    values = np.unique(values[np.isfinite(values)])
    if len(values) != 1 or values[0] <= 0:
        raise ValueError(f"Expected one common acceptance threshold: {names}")
    return float(values[0])


def load_data():
    tables, collector = collect()
    runs = tables["runs"].copy()
    counts = runs.groupby(["benchmark", "runner"]).size()
    expected = {(b, r) for b in BENCHMARKS for r in MODELS}
    if set(counts.index) != expected or not counts.eq(5).all():
        raise ValueError("Expected exactly five retained runs per benchmark and runner")
    revisions = {BENCHMARKS[0]: "fodo-physics-v2", BENCHMARKS[1]: "fodo-physics-v2",
                 "dba-cof": "dba-cof-physics-v2", "dba-lattice": "dba-lattice-physics-v3"}
    for benchmark, revision in revisions.items():
        if not runs.loc[runs.benchmark == benchmark, "scoring_revision"].eq(revision).all():
            raise ValueError(f"Mixed or outdated scoring revisions for {benchmark}")
    runs["benchmark_order"] = runs.benchmark.map({b: i for i, b in enumerate(BENCHMARKS)})
    runs["runner_order"] = runs.runner.map({r: i for i, r in enumerate(MODELS)})
    runs = runs.sort_values(["benchmark_order", "runner_order", "attempt_id"]).reset_index(drop=True)
    columns = ["cohort", "attempt_id", "benchmark", "runner", "model", "scoring_revision",
               "physics_verdict", "end_to_end_status", "score_path", "score_sha256", "usage_incomplete"]
    data = runs[columns].copy()
    data["wall_minutes"] = numeric(runs.wall_seconds) / 60
    data["launcher_wall_minutes"] = numeric(runs.launcher_wall_seconds) / 60
    data["input_tokens_including_cache"] = numeric(runs.input_tokens_with_cache_read)
    data["input_tokens_uncached"] = numeric(runs.input_tokens_uncached)
    data["output_tokens"] = numeric(runs.output_tokens)
    data["token_completeness"] = ["no_flag" if pd.isna(v) else "partial" if v else "reported_complete"
                                  for v in runs.usage_incomplete]
    data["envelope_error_pct"] = strict_max(runs, ["envelope_rms_error_x_pct", "envelope_rms_error_y_pct"])
    data["emittance_error_pct"] = strict_max(runs, ["absolute_normalized_emittance_error_x_pct", "absolute_normalized_emittance_error_y_pct"])
    # These DBA category observations are already max(abs(error)) over seeds/planes.
    for name, category, benchmark in (("cof_closure", "closed_orbit_residual", "dba-cof"),
                                     ("lattice_tune_error", "opalx_full_tune_error", "dba-lattice")):
        data[name] = numeric(runs["physics__" + category + "__observed"])
        selected = runs.benchmark == benchmark
        if not runs.loc[selected, "physics__" + category + "__complete_evidence"].eq(True).fillna(False).all():
            raise ValueError(f"Incomplete {category}: review before presenting a maximum per run")
        for index in runs.index[selected]:
            details = tables["physics_measurements"]
            values = numeric(details.loc[(details.attempt_id == runs.loc[index, "attempt_id"])
                                         & (details.category == category), "observed"])
            if len(values) != 2 or not np.isfinite(values).all() or max(abs(values)) != data.loc[index, name]:
                raise ValueError(f"Category maximum differs from its underlying measurements: {runs.loc[index, 'attempt_id']}")
    for name, source in (("parser_failures", "parser_unsuccessful"),
                         ("input_repairs", "total_lattice_input_repair_iterations"),
                         ("simulation_executions", "identified_simulations")):
        data[name] = numeric(runs[source])
        values = data[name].dropna().to_numpy()
        if np.any(values < 0) or np.any(values != np.floor(values)):
            raise ValueError(f"Invalid discrete counts: {source}")
    for name in METRICS:
        if np.any(data[name].dropna().to_numpy() < 0):
            raise ValueError(f"Unexpected negative magnitude: {name}")
    for plane in "xy":
        field = f"envelope_rms_error_{plane}_cell_fraction_compared"
        data["envelope_cell_fraction_" + plane] = runs[field]
    checks = tables["checks"]
    thresholds = dict(envelope_error_pct=uniform_threshold(checks, ["envelope_rms_error_x", "envelope_rms_error_y"]),
                      emittance_error_pct=uniform_threshold(checks, ["absolute_normalized_emittance_error_x", "absolute_normalized_emittance_error_y"]),
                      cof_closure=uniform_threshold(checks, ["closed_orbit_residual"]),
                      lattice_tune_error=uniform_threshold(checks, ["opalx_full_tune_error"]))
    return data, thresholds, collector


def style_axes(ax, benchmarks):
    ax.set_xticks(range(len(benchmarks)), [LABELS[b] for b in benchmarks])
    ax.set_xlim(-.55, len(benchmarks) - .45)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(direction="out", length=4, width=.7)
    ax.grid(axis="y", color="0.90", lw=.55, zorder=0)
    ax.set_axisbelow(True)


def panel(ax, letter):
    ax.text(.015, .97, f"({letter})", transform=ax.transAxes, ha="left", va="top",
            fontsize=10, fontweight="bold", zorder=10,
            bbox=dict(facecolor="white", edgecolor="none", pad=.8, alpha=.9))


def model_handles():
    return [Line2D([], [], ls="none", marker=marker, ms=5, color=color, label=label)
            for label, color, marker in MODELS.values()]


def range_handles():
    return [Line2D([], [], lw=2, marker=marker, ms=6.5, color=color,
                   mfc="white", mec="0.15", mew=1.1,
                   label=f"{label} (median)") for label, color, marker in MODELS.values()] + [
        Line2D([], [], color="0.35", lw=4.5, solid_capstyle="butt", label="IQR (25–75%)"),
        Line2D([], [], color="0.35", lw=.85, label="Min–max")]


def points(ax, positions, values, runner):
    _, color, marker = MODELS[runner]
    for x, y in zip(positions, values):
        if not np.isfinite(y):
            continue
        ax.plot(x, y, ls="none", marker=marker, ms=4.2, color=color, mec=color,
                mfc=color, markerfacecoloralt="white", fillstyle="full", mew=.85, zorder=4)


def grouped(ax, data, metric, benchmarks=BENCHMARKS, *, ranges=False, divisor=1):
    for i, benchmark in enumerate(benchmarks):
        for runner in MODELS:
            group = data.loc[(data.benchmark == benchmark) & (data.runner == runner)]
            values = group[metric].to_numpy(dtype=float)
            center = i + OFFSETS[runner]
            if ranges:
                finite = values[np.isfinite(values)]
                if len(finite):
                    # Compute in original, unlogged units; convert display units last.
                    low, q1, median, q3, high = np.percentile(
                        finite, [0, 25, 50, 75, 100], method="linear") / divisor
                    _, color, marker = MODELS[runner]
                    ax.vlines(center, low, high, color=color, lw=.85, zorder=2)
                    ax.hlines([low, high], center - .05, center + .05, color=color, lw=.85, zorder=2)
                    ax.vlines(center, q1, q3, color=color, lw=4.5, zorder=3)
                    ax.plot(center, median, ls="none", marker=marker, ms=6.5,
                            mfc="white", mec="0.15", mew=1.1, zorder=4)
            else:
                points(ax, center + JITTER, values / divisor, runner)
    style_axes(ax, benchmarks)


def log_scale(ax, values, *, limit=None, plain_ticks=False):
    """Preserve exact zeros: use a labelled symlog linear core, never pseudocounts."""
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    positive = values[values > 0]
    maximum = max([*values, *([limit] if limit is not None else [])], default=1.)
    if maximum == 0:
        maximum = 1.  # Display range only; zero observations remain exactly zero.
    floor = float(positive.min() / 3) if len(positive) else maximum / 1000
    if np.any(values == 0):
        ax.set_yscale("symlog", linthresh=floor, linscale=.7)
        top = 10*maximum if limit is not None else 1.5*maximum
        ax.set_ylim(-.1*floor, top)
        decades = np.power(10., np.arange(np.ceil(np.log10(floor)), np.floor(np.log10(top)) + 1))
        ax.set_yticks([0, *decades[::max(1, int(np.ceil(len(decades)/5)))]] )
        ax.yaxis.set_major_formatter(ScalarFormatter() if plain_ticks else matplotlib.ticker.FuncFormatter(
            lambda v, _: "0" if v == 0 else rf"$10^{{{int(round(np.log10(v)))}}}$"))
    else:
        ax.set_yscale("log")
        ax.set_ylim(floor, 10*maximum if limit is not None else 1.5*maximum)
        ax.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5) if plain_ticks else (1,), numticks=7))
        if plain_ticks:
            ax.yaxis.set_major_formatter(ScalarFormatter())
    ax.yaxis.set_minor_formatter(NullFormatter())


def save(fig, output, name):
    for extension in ("pdf", "png"):
        fig.savefig(output / (name + "." + extension), dpi=400,
                    metadata={"Creator": "evaluator/results/figures/make_figures.py", "CreationDate": None, "ModDate": None} if extension == "pdf" else None)
    plt.close(fig)


def wall_time(data, output):
    fig, ax = plt.subplots(figsize=(7.2, 3.3), layout="constrained")
    grouped(ax, data, "wall_minutes", ranges=True)
    log_scale(ax, data.wall_minutes, plain_ticks=True)
    ax.set_ylabel("Agent wall time [min]")
    fig.legend(handles=range_handles(),
               loc="outside upper center", ncols=4)
    save(fig, output, "wall_time")


def tokens(data, output):
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(7.2, 5.8), layout="constrained")
    for ax, metric, divisor, label, letter in zip(axes, ("input_tokens_including_cache", "output_tokens"),
            (1e6, 1e3), ("Runtime-recorded input tokens\n" + r"(including cache reads) [$10^6$]",
                        "Runtime-recorded output tokens\n" + r"[$10^3$]"), "ab"):
        grouped(ax, data, metric, ranges=True, divisor=divisor)
        log_scale(ax, data[metric]/divisor, plain_ticks=True)
        ax.set_ylabel(label)
        panel(ax, letter)
    fig.legend(handles=range_handles(), loc="outside upper center", ncols=4)
    save(fig, output, "token_consumption")


def physical_accuracy(data, thresholds, output):
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 6.0), layout="constrained")
    descriptions = [("envelope_error_pct", BENCHMARKS[:2], "Max. envelope RMS error [%]", False),
                    ("emittance_error_pct", BENCHMARKS[:2], "Max. normalized emittance\nerror [%]", False),
                    ("cof_closure", ("dba-cof",), "Max. closed-orbit residual [1]", True),
                    ("lattice_tune_error", ("dba-lattice",), "Max. OPALX full-tune error\n[turns/turn]", True)]
    for ax, letter, (metric, benchmarks, ylabel, logarithmic) in zip(axes.flat, "abcd", descriptions):
        grouped(ax, data, metric, benchmarks)
        limit = thresholds[metric]
        ax.axhline(limit, color="0.4", ls="--", lw=1.1, zorder=1)
        label = rf"$10^{{{int(round(np.log10(limit)))}}}$" if logarithmic else f"{limit:g}%"
        ax.text(.98, limit, label, transform=ax.get_yaxis_transform(), ha="right", va="bottom",
                fontsize=8.5, color="0.35", bbox=dict(facecolor="white", edgecolor="none", pad=.5))
        if logarithmic:
            log_scale(ax, data.loc[data.benchmark.isin(benchmarks), metric], limit=limit)
        else:
            ax.set_ylim(0, 1.22*max(limit, data[metric].max()))
        ax.set_ylabel(ylabel)
        panel(ax, letter)
    fig.legend(handles=model_handles() + [Line2D([], [], color="0.4", ls="--", lw=1.1, label="Acceptance limit")],
               loc="outside upper center", ncols=3)
    save(fig, output, "physical_accuracy")


def workflow(data, output):
    """Eight aggregate rows; require complete counts rather than summing past gaps."""
    rows = []
    for benchmark in BENCHMARKS:
        for runner, (model, _, _) in MODELS.items():
            group = data.loc[(data.benchmark == benchmark) & (data.runner == runner)]
            counts = group[["parser_failures", "input_repairs", "simulation_executions"]].to_numpy(dtype=float)
            if (len(group) != 5 or not np.isfinite(counts).all()
                    or np.any(counts < 0) or np.any(counts != np.floor(counts))):
                raise ValueError(f"Workflow table requires five audited runs: {benchmark}/{runner}")
            rows.append(dict(benchmark=benchmark, model=model,
                             total_native_parser_failures=int(group.parser_failures.sum()),
                             runs_requiring_lattice_input_repair=int((group.input_repairs > 0).sum()), retained_runs=len(group),
                             total_lattice_input_repair_iterations=int(group.input_repairs.sum()),
                             mean_simulation_executions=float(group.simulation_executions.mean())))
    table = pd.DataFrame(rows)
    table.to_csv(output / "workflow_robustness.csv", index=False, float_format="%.1f")
    lines = [r"% Generated by make_figures.py; requires \usepackage{booktabs}.",
             r"\begin{table*}[t]", r"\centering", r"\small", r"\setlength{\tabcolsep}{5pt}",
             r"\begin{tabular}{llrrrr}", r"\toprule",
             r"Benchmark & Model & \shortstack{Native parser\\failures (total)} & \shortstack{Runs requiring\\input repair} & \shortstack{Input repair\\iterations (total)} & \shortstack{Simulation\\executions (mean)} \\",
             r"\midrule"]
    for row in rows:
        benchmark = LABELS[row["benchmark"]].replace("\n", " ")
        lines.append(f"{benchmark} & {row['model']} & {row['total_native_parser_failures']} & "
                     f"{row['runs_requiring_lattice_input_repair']}/{row['retained_runs']} & "
                     f"{row['total_lattice_input_repair_iterations']} & {row['mean_simulation_executions']:.1f} " + r"\\")
    lines.extend([r"\bottomrule", r"\end{tabular}",
                  r"\caption{Workflow robustness over five retained runs per benchmark and model. Input repairs exclude numerical refinements. Simulation executions count distinct jobs, including failures, refinements and diagnostic controls; parse-only jobs are excluded.}",
                  r"\label{tab:workflow-robustness}", r"\end{table*}"])
    (output / "workflow_robustness.tex").write_text("\n".join(lines) + "\n")
    # Retire the old figure when reproducing into an existing output directory.
    for extension in ("pdf", "png"):
        (output / ("workflow_robustness." + extension)).unlink(missing_ok=True)
    return table


def summaries(data):
    rows = []
    for benchmark in BENCHMARKS:
        for runner in MODELS:
            group = data.loc[(data.benchmark == benchmark) & (data.runner == runner)]
            for metric in METRICS:
                if metric in PHYSICS_BENCHMARKS and benchmark not in PHYSICS_BENCHMARKS[metric]:
                    continue
                values = group[metric].dropna().to_numpy(dtype=float)
                row = dict(benchmark=benchmark, runner=runner, metric=metric, retained_runs=len(group),
                           measured_runs=len(values), missing_runs=len(group)-len(values))
                if len(values):
                    q1, median, q3 = np.percentile(values, [25, 50, 75])
                    inside = values[(values >= q1-1.5*(q3-q1)) & (values <= q3+1.5*(q3-q1))]
                    row.update(mean=float(values.mean()), q1=float(q1), median=float(median), q3=float(q3),
                               whisker_low=float(inside.min()), whisker_high=float(inside.max()), zeros=int((values == 0).sum()))
                rows.append(row)
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(STYLE)
    data, thresholds, collector = load_data()
    wall_time(data, args.output)
    tokens(data, args.output)
    physical_accuracy(data, thresholds, args.output)
    workflow(data, args.output)
    # Scientific inputs are immutable; these are additional, regenerable derivatives.
    for name, expected in collector["input_sha256"].items():
        if digest(Path(name)) != expected:
            raise ValueError(f"Input changed while plotting: {name}")
    data["score_path"] = data.score_path.map(lambda p: str(Path(p).relative_to(ROOT)))
    data["cohort"] = data.cohort.map(lambda p: str(Path(p).relative_to(ROOT)))
    data.to_csv(args.output / "plotted_runs.csv", index=False, float_format="%.17g")
    summaries(data).to_csv(args.output / "group_summary.csv", index=False, float_format="%.17g")
    provenance = dict(script_sha256=digest(Path(__file__)), source_sha256={str(Path(p).relative_to(ROOT)): v for p, v in collector["input_sha256"].items()},
        versions=dict(matplotlib=matplotlib.__version__, numpy=np.__version__, pandas=pd.__version__),
        style=STYLE, model_colors={k: v[1] for k, v in MODELS.items()}, model_markers={k: v[2] for k, v in MODELS.items()},
        models={runner: data.loc[data.runner == runner, "model"].unique().tolist() for runner in MODELS},
        retained_runs=len(data), filtering="None by physics or workflow verdict; all 40 registered scores",
        thresholds=thresholds, wall_time_source="native wall_seconds / 60; no launcher substitution",
        input_token_definition="input_tokens_with_cache_read: Codex native inclusive input, MiniMax native uncached input plus cache reads",
        summary_statistics="Grouped point-ranges: median, linear-interpolated 25th/75th percentiles, observed min/max; calculated before logarithmic scaling; ranges are not confidence intervals or measurement uncertainties",
        token_flag_presentation="Original native flags retained in data only; uniform white-filled, dark-outlined median markers per model",
        workflow_table="Five runs per benchmark/model; totals require complete audited counts; numerical refinements excluded from repairs",
        missing_input_repair_attempts=data.loc[data.input_repairs.isna(), "attempt_id"].to_list(),
        zero_handling="Exact zeros stay zero; log panels use a symlog linear core only if needed, without pseudocounts",
        outputs={p.name: digest(p) for p in sorted(args.output.iterdir()) if p.suffix in (".pdf", ".png", ".csv", ".tex")})
    provenance["token_completeness"] = {runner: data.loc[data.runner == runner, "token_completeness"].value_counts().to_dict() for runner in MODELS}
    (args.output / "provenance.json").write_text(json.dumps(provenance, indent=2, allow_nan=False) + "\n")
    print(f"Saved three PDF/PNG figure pairs, the CSV/LaTeX workflow table and data for {len(data)} runs to {args.output}")
    print("Preserved native usage flags:", provenance["token_completeness"])
    print("Unaudited input-repair counts:", len(provenance["missing_input_repair_attempts"]))


if __name__ == "__main__":
    main()
