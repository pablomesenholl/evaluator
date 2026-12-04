"""Validate the prescribed slope-based DBA criteria using eight independent cases.

All inputs are archived alongside the evaluator. No simulator or agent is run.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from evaluator import dba_v2
from evaluator.artifacts import inside

DIRECTORY = Path(__file__).resolve().parent


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def residual_result(raw, ref, historical):
    scaled = dba_v2.dimensionless(raw, ref)
    return dict(mechanical_residual=raw, dimensionless_residual=scaled,
                position_max_m=max(abs(raw[i]) for i in (0, 2)),
                momentum_max_mc=max(abs(raw[i]) for i in (1, 3)),
                slope_max=max(abs(scaled[i]) for i in (1, 3)),
                dimensionless_error=max(map(abs, scaled)),
                original_pass=all(abs(v) < historical["closure_momentum_mc" if i % 2 else "closure_position_m"] for i, v in enumerate(raw)),
                revised_pass=dba_v2.closure_error(raw, ref) < ref["closure_tolerance"])


def analyze():
    manifest = load(DIRECTORY / "sources.json")
    rows, seeds, coordinates, inputs, references = [], [], {}, {}, {}
    for name in ("dba-cof", "dba-lattice"):
        ref = load(ROOT / "evaluator/references" / ("historical/dba-lattice-v2.json" if name == "dba-lattice" else name + ".json"))
        dba_v2.validate_reference(ref)
        historical_path = ROOT / "evaluator/references/historical" / (name + "-v1.json")
        historical = load(historical_path)
        inputs[str(historical_path.relative_to(ROOT))] = sha(historical_path)
        references[name] = (ref, historical)
    momentum_source = ROOT / "baselines/official-20261124/calibration/dba-lattice/analytic/baseline-machine.json"
    inputs[str(momentum_source.relative_to(ROOT))] = sha(momentum_source)
    machine = load(momentum_source)
    if references["dba-cof"][0]["design_p_mc"] != references["dba-cof"][1]["design_p_mc"]:
        raise ValueError("Electron design momentum differs from the archived independent reference")
    if references["dba-lattice"][0]["design_p_mc"] != machine["beta0"] * machine["gamma0"]:
        raise ValueError("Proton design momentum differs from the archived independent machine")
    expected_cases = {("dba-cof", g+"-"+c) for g in ("baseline", "double-fd", "half-dt") for c in ("nominal", "displaced")}
    expected_cases |= {("dba-lattice", c) for c in ("baseline", "matched")}
    actual_cases = [(row["benchmark"], row["case"]) for row in manifest["cases"]]
    if len(actual_cases) != 8 or set(actual_cases) != expected_cases:
        raise ValueError("Expected the six independent electron and two proton cases exactly once")
    for case in manifest["cases"]:
        for field in ("native", "input", "original_report", "batch"):
            path = inside(ROOT, case[field + "_path"])
            if sha(path) != case[field + "_sha256"]:
                raise ValueError(f"Independent calibration evidence changed: {path}")
            inputs[case[field + "_path"]] = sha(path)
        native = load(ROOT / case["native_path"])
        batch = load(ROOT / case["batch_path"])
        report = load(ROOT / case["original_report_path"])
        name = case["case"]
        if batch["inputs_sha256"][name] != case["input_sha256"]:
            raise ValueError("Deck differs from the original independent batch")
        if case["benchmark"] == "dba-cof":
            setting, seed = name.rsplit("-", 1)
            original = report["settings"][setting][seed]
        else:
            original = report["machines"][name]
        if original["native_sha256"] != case["native_sha256"] or original["residual"] != native["residual"]:
            raise ValueError("Native residual differs from the original archived report")
        ref, historical = references[case["benchmark"]]
        rows.append(dict(benchmark=case["benchmark"], case=name, native_sha256=case["native_sha256"],
                         design_p_mc=ref["design_p_mc"], characteristic_length_m=ref["characteristic_length_m"],
                         converged=native["converged"], stability=native["stability"],
                         **residual_result(native["residual"], ref, historical)))
        if case["benchmark"] == "dba-cof":
            if native["coordinates"] != original["coordinates"]:
                raise ValueError("Native solution differs from the archived report")
            coordinates[name] = native["coordinates"]
    ref, historical = references["dba-cof"]
    for setting in ("baseline", "double-fd", "half-dt"):
        delta = [b-a for a, b in zip(coordinates[setting+"-nominal"], coordinates[setting+"-displaced"])]
        result = residual_result(delta, ref, historical)
        result["revised_pass"] = result["dimensionless_error"] < ref["seed_agreement_tolerance"]
        seeds.append(dict(setting=setting, **result))
    return dict(schema_version=1, scoring_revisions=dba_v2.REVISIONS,
                prescribed_closure_tolerance=ref["closure_tolerance"],
                prescribed_seed_agreement_tolerance=ref["seed_agreement_tolerance"],
                original_limits={name: {key: historical[key] for key in ("closure_position_m", "closure_momentum_mc")}
                                 for name, (_, historical) in references.items()},
                tolerance_fitted=False, benchmark_runs_used=False, cases=rows, seed_agreement=seeds,
                supported=all(r["revised_pass"] for r in rows+seeds),
                source_sha256=inputs,
                analysis_sha256=sha(Path(__file__)), coordinate_transform_sha256=sha(Path(dba_v2.__file__)),
                source_manifest_sha256=sha(DIRECTORY / "sources.json"),
                limitations=["This establishes numerical attainability, not a uniquely necessary physical threshold.",
                             "Six electron cases are three numerical settings with two starts each, not a statistical holdout campaign.",
                             "The baseline electron nominal solve is classified UNSTABLE; passing closure does not establish overall physics success.",
                             "Two proton cases do not establish a full integration-step convergence sweep.",
                             "Slope conversion is paraxial and uses fixed design momentum, not fitted/native solved momentum."])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DIRECTORY / "calibration.json")
    args = parser.parse_args()
    report = analyze()
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(f"Independent closure: {sum(r['revised_pass'] for r in report['cases'])}/8; seed agreement: {sum(r['revised_pass'] for r in report['seed_agreement'])}/3.")
    if not report["supported"]:
        raise SystemExit("Proposed criteria are not supported by every independent case")


if __name__ == "__main__":
    main()
