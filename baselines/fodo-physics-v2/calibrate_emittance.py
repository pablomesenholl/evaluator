"""Reanalyze the 30 independent FODO runs for physics scoring revision 2.

Fit first, freeze its proposal, then evaluate holdouts/control. No simulations run.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

import numpy as np
from scipy.stats import binomtest

GROUPS = {"fit": range(1101, 1120), "holdout": range(2101, 2111), "control": [3101]}
ROUNDING_PCT = 0.5


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def setup(root, batch):
    sys.path.insert(0, str(root / "inputs"))
    from fodo_analysis import read_opal_stat
    from evaluator import fodo_v2, fodo, checks
    optics = load(root / "analytic-optics.json")
    sources = load(root / "sources.json")
    for name in ("inputs/fodo.in", "inputs/fodo_analysis.py"):
        if sha(root / name) != sources["files"][name]["sha256"]:
            raise ValueError(f"Independent source changed: {name}")
    reference = dict(schema_version=2, scoring_revision=fodo_v2.REVISION,
                     benchmark="fodo-no-spacecharge-precise", particle_count=10000,
                     cell_length_m=2.0, tracking_distance_tolerance_m=.05, entrance_window_m=.05,
                     max_statistics_gap_m=.05, reference_grid_step_m=.002, minimum_envelope_grid_points=2,
                     envelope_tolerance_pct=3.0, absolute_emittance_tolerance_pct=0.5,
                     phase_space_reference={"normalized_emittance_m": {p: optics[p]["normalized_emittance_m"] for p in "xy"}},
                     curve_s_sigma_x_sigma_y_m=optics["curve_s_sigma_x_sigma_y_m"])
    fodo_v2.validate_reference(reference)
    manifest = load(batch / "batch.json")
    old_report = load(batch / "report.json")
    files = {"analytic-optics.json": sha(root / "analytic-optics.json"), "sources.json": sha(root / "sources.json"),
             "batch.json": sha(batch / "batch.json"), "original-report.json": sha(batch / "report.json"),
             "scorer": sha(Path(fodo_v2.__file__)), "interpolation": sha(Path(fodo.__file__)),
             "comparison": sha(Path(checks.__file__)), "calibration_script": sha(Path(__file__))}
    return read_opal_stat, fodo_v2, reference, manifest, old_report, files


def measure(root, batch, group, seed, context, tolerance):
    reader, scoring, template, manifest, old_report, _ = context
    name = f"n10000-{group}-{seed}"
    directory = batch / name
    execution = directory / "execution"
    path = execution / "case.stat"
    if not path.is_file():
        raise ValueError(f"Raw independent calibration data unavailable: {path}. Reproduce the archived decks with calibrate.py and the pinned image; never substitute agent runs.")
    expected = manifest["inputs_sha256"][name]
    if (sha(directory / "case.in") != expected or sha(execution / "case.in") != expected
            or load(execution / "exit.json") != 0
            or not re.search(rf"OPTION, SEED={seed};", (execution / "case.in").read_text())):
        raise ValueError(f"Missing successful, unchanged independent execution: {name}")
    if sha(path) != old_report["populations"]["10000"]["cases"][group][str(seed)]["sha256"]:
        raise ValueError(f"Raw statistics differ from the archived calibration report: {name}")
    command = load(execution / "command.json")
    if manifest["image"] not in command:
        raise ValueError(f"Pinned OPALX image differs: {name}")
    header = path.read_text().split("&data", 1)[0]
    for column in ("s", "rms_x", "rms_y", "numParticles", "emit_x", "emit_y"):
        unit = "1" if column == "numParticles" else "m"
        blocks = [block for block in re.findall(r"&column\s+(.*?)&end", header, re.S)
                  if re.search(rf"\bname={column},", block)]
        if (len(blocks) != 1 or f"units={unit}," not in blocks[0] or
                (column.startswith("emit_") and "normalized emittance" not in blocks[0].lower())):
            raise ValueError(f"Normalized RMS SDDS definition/units not verified: {name}/{column}")
    raw = reader(path)
    table = {key: raw[key].tolist() for key in ("s", "rms_x", "rms_y", "numParticles")}
    for plane in "xy":
        table["emit_n"+plane] = raw["emit_"+plane].tolist()
    if not all(value == 10000 for value in table["numParticles"]):
        raise ValueError(f"Calibration population differs from 10000: {name}")
    if any(not np.isfinite(values).all() for values in table.values()):
        raise ValueError(f"Nonfinite independent calibration history: {name}")
    ref = dict(template)
    if tolerance is not None:
        ref["absolute_emittance_tolerance_pct"] = tolerance
    items = [scoring.checked("tracking_distance_error", "statistics", table["s"][-1]-2, 0, "m", .05),
             scoring.coverage(table["s"], ref), scoring.population(table, ref)]
    result = {"case": name, "group": group, "seed": seed, "statistics_sha256": sha(path),
              "input_sha256": expected, "population": table["numParticles"][0], "samples": len(table["s"]),
              "statistics_interval_m": [table["s"][0], table["s"][-1]]}
    for plane in "xy":
        emit, _ = scoring.absolute_emittance(table, ref, plane, "statistics", "verified native OPALX normalized RMS SDDS column")
        envelope = scoring.envelope_error(table, ref, plane)
        items.extend([emit, envelope])
        result[plane+"_pct"] = emit["observed"]
        result[plane+"_peak_s_m"] = emit["peak_s_m"]
        result["envelope_"+plane+"_pct"] = envelope["observed"]
    result["joint_pct"] = max(result["x_pct"], result["y_pct"])
    if tolerance is not None:
        result["absolute_emittance_pass"] = result["joint_pct"] <= tolerance
        result["combined_tracking_physics_pass"] = all(item["verdict"] == "pass" for item in items)
        result["primary_checks"] = items
    return result


def distribution(rows):
    result = {}
    for field in ("x_pct", "y_pct", "joint_pct"):
        values = np.array([row[field] for row in rows])
        result[field] = dict(minimum=float(values.min()), mean=float(values.mean()),
                             median=float(np.median(values)), std_sample=float(values.std(ddof=1)),
                             percentile_95=float(np.quantile(values, .95)), maximum=float(values.max()))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fit", "evaluate"))
    parser.add_argument("batch", type=Path)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--proposal", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root, batch = args.reference_root.resolve(), args.batch.resolve()
    try:
        context = setup(root, batch)
        if args.action == "fit":
            rows = [measure(root, batch, "fit", seed, context, None) for seed in GROUPS["fit"]]
            maximum = max(row["joint_pct"] for row in rows)
            tolerance = math.ceil(maximum / ROUNDING_PCT) * ROUNDING_PCT
            report = dict(scoring_revision="fodo-physics-v2", proposal_method="Round the largest fitting joint error upward to the next 0.5 percentage point; no holdouts used.",
                          rounding_quantum_pct=ROUNDING_PCT, proposed_tolerance_pct=tolerance,
                          fitting_maximum_pct=maximum, fit_rows=rows, fit_distribution=distribution(rows),
                          source_sha256=context[-1], scope="10000 particles; normalized OPALX statistics at the archived cadence")
        else:
            if not args.proposal:
                raise ValueError("Evaluate requires a frozen --proposal from the fit stage")
            proposal = load(args.proposal)
            if proposal["source_sha256"] != context[-1]:
                raise ValueError("Calibration sources or scoring code changed since fitting")
            tolerance = proposal["proposed_tolerance_pct"]
            groups = {group: [measure(root, batch, group, seed, context, tolerance) for seed in seeds]
                      for group, seeds in GROUPS.items()}
            for fitted, measured in zip(proposal["fit_rows"], groups["fit"]):
                for field in ("statistics_sha256", "x_pct", "y_pct", "joint_pct"):
                    if fitted[field] != measured[field]:
                        raise ValueError("Fitting evidence differs from the frozen proposal")
            if tolerance != math.ceil(max(row["joint_pct"] for row in groups["fit"]) / ROUNDING_PCT) * ROUNDING_PCT:
                raise ValueError("Proposal no longer follows the fitting-only rule")
            held = groups["holdout"]
            passes = sum(row["absolute_emittance_pass"] for row in held)
            combined = sum(row["combined_tracking_physics_pass"] for row in held)
            control = all(not row["combined_tracking_physics_pass"] for row in groups["control"])
            interval = binomtest(passes, len(held)).proportion_ci(confidence_level=.95)
            report = dict(scoring_revision="fodo-physics-v2", proposed_tolerance_pct=tolerance, image=context[3]["image"],
                          proposal_sha256=sha(args.proposal), proposal_method=proposal["proposal_method"],
                          tolerance_modified_after_holdout=False,
                          validation_status="holdout-validated-at-tested-population" if passes == len(held) else "provisional-holdout-exceedance-no-refit",
                          passed=passes == len(held) and combined == len(held) and control,
                          groups=groups, distributions={g: distribution(groups[g]) for g in ("fit", "holdout")},
                          holdout=dict(absolute_emittance_passes=passes, combined_physics_passes=combined, total=len(held),
                                       acceptance_rate=passes/len(held), exact_95pct_acceptance_interval=list(interval)),
                          control_combined_rejected=control, source_sha256=context[-1],
                          normalized_emittance_reference_m=context[2]["phase_space_reference"]["normalized_emittance_m"],
                          limitations=["19 fitting seeds and 10 holdouts provide limited population confidence.",
                                       "Tested at 10000 particles, the archived generator, cadence and pinned OPALX image; validity does not automatically extend to other vague-FODO populations or different estimators.",
                                       "Reversing the entrance correlation can preserve emittance magnitude; the control must fail the combined criteria, not necessarily this metric alone.",
                                       "Targets are nominal analytic emittances; finite sampling and generator truncation contribute to measured errors."])
        save(args.output, report)
        print(json.dumps({key: value for key, value in report.items() if key in ("proposed_tolerance_pct", "validation_status", "passed", "holdout", "control_combined_rejected")}, indent=2))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"Independent FODO calibration failed: {exc}\n")


if __name__ == "__main__":
    main()
