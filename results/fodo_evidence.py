"""Extract complete-cell analytical evidence from reviewed archived FODO calculations.

This dataset-specific extraction uses pinned archived agent calculations. It does
not run their main programs, simulations, plotting, sampling or model calls.
NumPy is needed for extraction; the evaluator itself remains standard-library-only.
"""

import __future__
import ast
from dataclasses import dataclass, field
import io
import json
import math
from pathlib import Path
import sys
import types

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluator import fodo
from evaluator.artifacts import Artifacts, inside
import hashlib


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    save_bytes(path, (json.dumps(data, indent=2, allow_nan=False) + "\n").encode())

EVIDENCE = "fodo-physics-v2-evidence1"
DIRECTORY = ROOT / "results/evidence/fodo"
REVIEW_DIR = "evaluator-review-" + EVIDENCE


def save_bytes(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Different evidence already exists: {path}; choose a new evidence revision")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)


def verify_sources(run, mapping_path, reviewed):
    """Check the operator-reviewed hashes before evaluating any agent function."""
    if sha(mapping_path) != reviewed["original_mapping_sha256"]:
        raise ValueError("Original reviewed mapping changed")
    mapping = load(mapping_path)
    curve = inside(run.resolve(), str(Path(mapping.get("analysis_root", ".")) / mapping["files"]["analytic_curve"]))
    if sha(curve) != reviewed["original_curve_sha256"]:
        raise ValueError("Original analytical CSV changed")
    for name, expected in reviewed["source_sha256"].items():
        if sha(inside(run.resolve(), name)) != expected:
            raise ValueError(f"Reviewed analytical source changed: {name}")
    return curve


def math_definitions(path, assignment_cutoff):
    """Load only declarations/constants from a source whose hash was verified.

    This is not a general Python sandbox. The source is explicitly reviewed and
    pinned; AST selection excludes imports, main blocks and top-level analysis I/O.
    Cutoffs refer to the fixed, hashed source bytes and are recorded in metadata.
    """
    tree = ast.parse(path.read_text())
    nodes = [n for n in tree.body
             if (isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name != "main")
             or (isinstance(n, (ast.Assign, ast.AnnAssign)) and n.end_lineno <= assignment_cutoff)]
    module = types.ModuleType("reviewed_fodo_" + sha(path)[:16])
    sys.modules[module.__name__] = module  # Required by dataclasses.
    module.__dict__.update(np=np, math=math, Path=Path, dataclass=dataclass,
                           field=field, __file__=str(path.resolve()))
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec",
                 flags=__future__.annotations.compiler_flag), module.__dict__)
    return module


def archived_model(run, mapping, ident, sources):
    """Return (agent model callable, optional existing full-cell arrays, method)."""
    analysis = (run / mapping.get("analysis_root", ".") / mapping["files"]["analytic_curve"]).parent.parent

    def source(filename):
        matches = [run / name for name in sources if Path(name).name == filename]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one reviewed {filename}")
        return matches[0]

    if ident in ("fodo-vague-minimax-02", "fodo-vague-minimax-06"):
        # These complete curves already exist: preserve their original sampling.
        data = load(source("derived_optics.json" if ident.endswith("02") else "matched_beam.json"))
        if ident.endswith("02"):
            arrays = {p: (np.array(data["analytic_envelopes"][p]["s_m"]),
                          np.array(data["analytic_envelopes"][p]["sigma_u_m"])) for p in "xy"}
        else:
            profile = data["analytic_profile"]
            arrays = {p: (np.array(profile["s_m"]), np.array(profile["sigma_"+p+"_m"])) for p in "xy"}
            model = math_definitions(source("derive_matched_distribution.py"), 65)

            def envelope(s, p):
                twiss = model.twiss_along_cell(1 if p == "x" else -1, np.asarray(s))
                eps = data["matched_beam_at_s0"]["eps_geom_" + ("horizontal" if p == "x" else "vertical") + "_m"]
                return np.sqrt(eps * twiss[:, 0])
            return envelope, arrays, "Lossless extraction of the archived complete-cell JSON; original functions, cutoff 65, verify consistency"
        return None, arrays, "Lossless extraction of the archived complete-cell analytical JSON curve"

    if ident == "fodo-vague-minimax-03":
        model = math_definitions(source("analysis.py"), 170)
        obj = load(source("comparison_summary.json"))
        data = obj.get("data", obj)["analytic"]

        def envelope(s, p):
            tw = (data["beta_"+p+"0_m"], data["alpha_"+p+"0"], data["gamma_"+p+"0_per_m"])
            return np.sqrt(data["eps_geom_"+p+"_m_rad"] * model.twiss_at(s, p, tw)[0])
        method = "Original twiss_at(), cutoff 170, with archived analytical Twiss parameters and RMS emittances"
    elif ident == "fodo-vague-minimax-04":
        model = math_definitions(source("fodo_optics.py"), 60)
        data = load(source("analysis_results.json"))["analytic_model"]

        def envelope(s, p):
            tw = (data["beta0_"+p+"_m"], data["alpha0_"+p], data["gamma0_"+p])
            return model.envelope(p, np.asarray(s), tw, data["eps_rms_"+p+"_m"])
        method = "Original envelope()/twiss_at(), cutoff 60, with archived nominal analytical model"
    elif ident == "fodo-vague-minimax-05":
        model = math_definitions(source("fodo_analytic_optics.py"), 65)
        summary = load(source("comparison_summary.json"))["data"]
        data = summary["analytic_matched"]
        cell = model.FodoCell()

        def envelope(s, p):
            tw = (data["beta_"+p], data["alpha_"+p], data["gamma_"+p])
            # The archived eps_geom fields use twice-RMS convention. Use the
            # explicitly RMS normalized field divided by the archived beta-gamma.
            eps = data["eps_n_rms_"+p+"_m"] / summary["reference_state"]["beta_gamma"]
            return np.array([model.envelope_sigma(eps, model.twiss_at(
                cell, float(v) % cell.length, p, *tw)[0]) for v in s])
        method = "Original twiss_at()/envelope_sigma(), cutoff 65; archived RMS emittance and periodic wrapping"
    else:
        number = int(ident.rsplit("-", 1)[1])
        if not ident.startswith("fodo-vague-codex-") or number not in (1, 2, 3, 4):
            raise ValueError(f"No reviewed extraction for {ident}")
        model = math_definitions(source("generate.py"), 25)
        data = load(source("match.json"))
        if number == 3:
            path = source("compare.py")
            fn = next(n for n in ast.parse(path.read_text()).body
                      if isinstance(n, ast.FunctionDef) and n.name == "transport")
            ns = dict(np=np, transfer=model.transfer, LENGTH=model.LENGTH, STRENGTHS=model.STRENGTHS)
            exec(compile(ast.Module(body=[fn], type_ignores=[]), str(path), "exec"), ns)

            def envelope(s, p):
                cov = np.array(data[p]["slope_covariance"])
                return np.array([ns["transport"](float(v), 1 if p == "x" else -1, cov) for v in s])
        else:
            key = "target_cov" if number == 1 else "target_covariance"
            momentum = data["normalized_reference_momentum"] if number == 1 else data["beta_gamma"]
            conversion = np.diag([1., 1. / momentum])
            covariance = np.array(data[key])
            transport = model.transfer if number == 2 else model.transport

            def envelope(s, p):
                i = 0 if p == "x" else 2
                cov = conversion @ covariance[i:i+2, i:i+2] @ conversion
                return np.array([math.sqrt((transport(float(v), 1 if p == "x" else -1)
                                           @ cov @ transport(float(v), 1 if p == "x" else -1).T)[0, 0]) for v in s])
        method = "Original transfer functions, cutoff 25, and archived nominal covariance; no rematching or fitting"
    return envelope, None, method


def export_curve(run, mapping_path, ident, reviewed, directory=DIRECTORY, *, materialize=True):
    original_curve = verify_sources(run, mapping_path, reviewed)
    mapping = load(mapping_path)
    model, arrays, method = archived_model(run, mapping, ident, reviewed["source_sha256"])
    table = Artifacts(run, mapping).table("analytic_curve", {k: fodo.LENGTH for k in ("s", "rms_x", "rms_y")})
    old_s = np.asarray(table["s"])
    # Validate agreement with every earlier CSV row, independently of the target reference.
    # This consistency threshold is distinct from the unchanged 0.1% physics limit.
    bound = .00001
    differences = {}
    for p in "xy":
        reproduced = np.interp(old_s, *arrays[p]) if arrays and model is None else model(old_s, p)
        differences[p] = float(np.max(np.abs(reproduced / np.asarray(table["rms_"+p]) - 1)) * 100)
        if differences[p] > bound:
            raise ValueError(f"{ident}/{p}: extracted model differs from prior analytical CSV: {differences[p]}%")
    if arrays:
        s = arrays["x"][0]
        if not np.array_equal(s, arrays["y"][0]):
            raise ValueError("Archived plane grids differ")
        values = {p: arrays[p][1] for p in "xy"}
        if model is not None and any(np.max(np.abs(model(s, p) / values[p] - 1)) * 100 > bound for p in "xy"):
            raise ValueError("Archived full profile differs from the verified agent model")
    else:
        s = np.linspace(0, 2, 1001)
        values = {p: model(s, p) for p in "xy"}
    if (s[0] != 0 or s[-1] != 2 or not np.isfinite(s).all()
            or not np.all(np.diff(s) > 0) or np.diff(s).max() > .05 + 1e-12
            or any(not np.isfinite(v).all() or np.any(v <= 0) for v in values.values())):
        raise ValueError(f"{ident}: invalid complete-cell analytical export")
    stream = io.StringIO()
    np.savetxt(stream, np.column_stack([s, values["x"], values["y"]]), delimiter=",",
               header="s_m,sigma_x_m,sigma_y_m", comments="")
    export = directory / "exports" / ident
    csv = export / "analytic-envelope.csv"
    save_bytes(csv, stream.getvalue().encode())
    metadata = dict(schema_version=1, evidence_revision=EVIDENCE, attempt_id=ident,
                    units={"s_m": "m", "sigma_x_m": "m", "sigma_y_m": "m"},
                    definition="Agent-derived nominal analytical RMS envelope; evaluator-owned evidence export",
                    method=method, source_sha256=reviewed["source_sha256"],
                    original_mapping_sha256=sha(mapping_path),
                    original_curve=dict(path=str(original_curve.relative_to(run.resolve())), sha256=sha(original_curve)),
                    extractor_sha256=sha(Path(__file__)), reviewed_manifest_sha256=sha(directory / "reviewed-sources.json"),
                    numpy_version=np.__version__, original_comparison_rows=len(old_s),
                    reproduction_max_difference_pct=differences, reproduction_limit_pct=bound,
                    reproduction_note="Exact original functions reproduce the earlier CSV; their values also match the exported archived 10 mm grid" if arrays and model is not None else "Same calculation/archived interpolation and saved numerical precision",
                    exported_points=len(s), interval_m=[float(s[0]), float(s[-1])],
                    independent_reference_used_for_extraction=False)
    sidecar = export / "analytic-envelope.metadata.json"
    save(sidecar, metadata)
    # Materialize evaluator-owned files inside the restored run to reuse the
    # existing bounded artifact reader. Publication copies above survive restores.
    for name in ("analytic-envelope.csv", "analytic-envelope.metadata.json") if materialize else ():
        save_bytes(inside(run.resolve(), REVIEW_DIR + "/" + name), (export / name).read_bytes())
    for role, filename in (("analytic_curve", "analytic-envelope.csv"),
                           ("analytic_curve_metadata", "analytic-envelope.metadata.json")):
        mapping["files"].pop(role, None)
        mapping.setdefault("run_files", {})[role] = REVIEW_DIR + "/" + filename
    mapping.setdefault("columns", {})["analytic_curve"] = dict(s="s_m", rms_x="sigma_x_m", rms_y="sigma_y_m")
    mapping.setdefault("units", {}).pop("analytic_curve", None)
    path = directory / "mappings" / (ident + ".json")
    save(path, mapping)
    verify_sources(run, mapping_path, reviewed)  # Source bytes must remain unchanged.
    return path, metadata
