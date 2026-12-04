"""FODO physics revision 2: independent criteria and continuous relative errors."""

import csv
import math
import re

from . import fodo
from .artifacts import json_object
from .checks import compare, unavailable

REVISION = "fodo-physics-v2"
BAD = (ValueError, OSError, KeyError, TypeError, OverflowError, csv.Error)


def validate_reference(ref):
    if ref.get("schema_version") != 2 or ref.get("scoring_revision") != REVISION:
        raise ValueError("expected a fodo-physics-v2 reference")
    for key in ("cell_length_m", "tracking_distance_tolerance_m", "entrance_window_m",
                "max_statistics_gap_m", "reference_grid_step_m", "envelope_tolerance_pct",
                "absolute_emittance_tolerance_pct"):
        if not fodo.finite_number(ref.get(key)) or ref[key] <= 0:
            raise ValueError(f"reference needs a positive finite {key}")
    if ref.get("minimum_envelope_grid_points") != 2:
        raise ValueError("expected at least two reference stations for envelope acceptance")
    count = ref.get("particle_count")
    if count is not None and (type(count) is not int or count < 1):
        raise ValueError("invalid prescribed particle population")
    if ref["benchmark"].endswith("precise") and count != 10000:
        raise ValueError("precise FODO requires 10000 macroparticles")
    if ref["benchmark"].endswith("vague"):
        for key in ("analytic_curve_tolerance_pct", "max_analytic_gap_m"):
            if not fodo.finite_number(ref.get(key)) or ref[key] <= 0:
                raise ValueError(f"invalid {key}")
    targets = ref.get("phase_space_reference", {}).get("normalized_emittance_m", {})
    if not all(fodo.finite_number(targets.get(p)) and targets[p] > 0 for p in "xy"):
        raise ValueError("missing independent normalized RMS emittances")
    curve = ref.get("curve_s_sigma_x_sigma_y_m")
    if (not isinstance(curve, list) or len(curve) < 3 or any(
            len(row) != 3 or not all(map(fodo.finite_number, row)) or min(row[1:]) <= 0 for row in curve)):
        raise ValueError("invalid independent envelope grid")
    if curve[0][0] != 0 or curve[-1][0] != ref["cell_length_m"] or any(
            not math.isclose(b[0]-a[0], ref["reference_grid_step_m"], rel_tol=0, abs_tol=1e-12)
            for a, b in zip(curve, curve[1:])):
        raise ValueError("independent envelope must use an equidistant complete-cell grid")


def checked(name, role, value, target, unit, tolerance, **details):
    result = compare(name, role, value, target, unit, tolerance, **details)
    # Inclusive boundaries must not reject values solely through floating roundoff.
    if math.isclose(result["absolute_error"], tolerance, rel_tol=1e-12, abs_tol=1e-12):
        result["verdict"] = "pass"
    return result


def finite_or_none(value):
    return value if fodo.finite_number(value) else None


def coordinates(s):
    return len(s) >= 2 and all(map(fodo.finite_number, s)) and all(b > a for a, b in zip(s, s[1:]))


def comparison_grid(s, ref):
    return [row for row in ref["curve_s_sigma_x_sigma_y_m"] if s[0] <= row[0] <= s[-1]]


def coverage(s, ref):
    valid = coordinates(s)
    points = comparison_grid(s, ref) if valid else []
    requirements = {
        "two_distinct_samples": len(s) >= 2 and len(set(s)) >= 2,
        "finite_coordinates": bool(s) and all(map(fodo.finite_number, s)),
        "strictly_increasing": valid,
        "entrance_within_window": bool(s) and fodo.finite_number(s[0]) and abs(s[0]) <= ref["entrance_window_m"] + 1e-12,
        "maximum_gap_within_limit": valid and max(b-a for a, b in zip(s, s[1:])) <= ref["max_statistics_gap_m"] + 1e-12,
        "sufficient_envelope_stations": len(points) >= ref["minimum_envelope_grid_points"],
    }
    return checked("tracking_coverage", "statistics", all(requirements.values()), True, "1", 0,
                   requirements=requirements, statistics_samples=len(s),
                   first_statistics_s_m=finite_or_none(s[0]) if s else None,
                   last_statistics_s_m=finite_or_none(s[-1]) if s else None,
                   maximum_gap_m=max(b-a for a, b in zip(s, s[1:])) if valid else None,
                   diagnostic="; ".join(key for key, value in requirements.items() if not value))


def population(table, ref):
    counts = table["numParticles"]
    integers = bool(counts) and all(fodo.finite_number(n) and n >= 1 and int(n) == n for n in counts)
    constant = integers and all(n == counts[0] for n in counts)
    prescribed = ref["particle_count"] is None or (bool(counts) and counts[0] == ref["particle_count"])
    return checked("particle_conservation", "statistics", bool(constant and prescribed), True, "1", 0,
                   initial_population=finite_or_none(counts[0]) if counts else None,
                   positive_integer_counts=integers, constant_population=constant,
                   prescribed_population=ref["particle_count"], prescribed_population_satisfied=prescribed)


def envelope_error(table, ref, plane, role="statistics", complete_cell=False):
    name = ("agent_analytic_envelope_rms_error_" if complete_cell else "envelope_rms_error_") + plane
    s, sizes = table["s"], table["rms_" + plane]
    if not coordinates(s):
        return unavailable(name, role, "need at least two finite, strictly increasing longitudinal samples")
    points = comparison_grid(s, ref)
    column = 1 if plane == "x" else 2
    residuals, stations = [], []
    for row in points:
        value = fodo.interpolate(s, sizes, row[0])
        if fodo.finite_number(value):
            residuals.append(100*(value/row[column] - 1))
            stations.append(row[0])
    if not residuals:
        return unavailable(name, role, "no finite values on the covered independent reference grid; no extrapolation")
    rms = math.dist(residuals, [0]*len(residuals)) / math.sqrt(len(residuals))
    full = s[0] <= 0 and s[-1] >= ref["cell_length_m"]
    evidence = len(stations) == len(points) and len(stations) >= ref["minimum_envelope_grid_points"]
    if complete_cell:
        evidence = evidence and full and max(b-a for a, b in zip(s, s[1:])) <= ref["max_analytic_gap_m"] + 1e-12
    interval = [stations[0], stations[-1]]
    result = checked(name, role, rms, 0, "%",
                     ref["analytic_curve_tolerance_pct"] if complete_cell else ref["envelope_tolerance_pct"],
                     comparison_interval_m=interval, grid_points=len(stations),
                     cell_fraction_compared=(interval[1]-interval[0])/ref["cell_length_m"],
                     statistics_or_curve_interval_m=[s[0], s[-1]], complete_cell_covered=full,
                     comparison_grid_complete=len(stations) == len(points),
                     coverage_accepted=(full and evidence) if complete_cell else coverage(s, ref)["verdict"] == "pass")
    if not evidence:
        result.update(verdict="unscorable", diagnostic="error recorded on available overlap only; insufficient evidence for the required comparison")
    return result


def normalization(artifacts, role, plane):
    """Verify the declared normalized-RMS schema or supported OPALX metadata."""
    key = "emit_n" + plane
    name = artifacts.columns.get(role, {}).get(key, key)
    meta = json_object(artifacts.read(role + "_metadata")) if artifacts.has(role + "_metadata") else {}
    manifest = json_object(artifacts.read("manifest")) if artifacts.has("manifest") else {}
    manifest = manifest.get("data", manifest)
    definition = str(meta.get("definition", manifest.get("definition", ""))) if isinstance(manifest, dict) else ""
    columns = meta.get("columns", {})
    # Some archived agents stored these descriptors in a wrapped units inventory.
    if artifacts.has(role + "_definition"):
        inventory = json_object(artifacts.read(role + "_definition"))
        inventory = inventory.get("data", inventory)
        if not isinstance(inventory, dict):
            raise ValueError(f"{role}/{name}: invalid wrapped column inventory")
        columns = inventory.get(role, {})
    if not isinstance(columns, dict) or not isinstance(columns.get(name, {}), dict):
        raise ValueError(f"{role}/{name}: invalid column definition metadata")
    description = str(columns.get(name, {}).get("description", ""))
    if re.search(r"\b(?:geometric|unnormali[sz]ed)\b", description, re.I) or (
            re.search(r"\bgeometric\b", definition, re.I) and not re.search(r"normali[sz]ed", definition, re.I)):
        raise ValueError(f"{role}/{name}: geometric or unnormalized emittance cannot establish normalized RMS emittance")
    if name == key:
        return "declared canonical normalized-RMS emittance column with verified units"
    if re.fullmatch(r"(?:\d+\s+)?normali[sz]ed (?:rms )?emittance " + plane, description, re.I):
        return "OPALX normalized RMS statistics column description with verified units"
    if (isinstance(manifest, dict) and definition == "OPALX-reported normalized RMS emittance and centered transverse RMS sizes"
            and name == f"emit_{plane}_mm_mrad" and manifest.get("conversions", {}).get("emittance_m_to_mm_mrad") == 1e6):
        return "explicit normalized-RMS manifest and metre-to-mm-mrad conversion"
    raise ValueError(f"{role}/{name}: normalized RMS definition is not established by names, metadata or manifest")


def absolute_emittance(table, ref, plane, role, definition_basis):
    name = "absolute_normalized_emittance_error_" + plane
    values = table["emit_n" + plane]
    target = ref["phase_space_reference"]["normalized_emittance_m"][plane]
    indices = [i for i, value in enumerate(values) if fodo.finite_number(value)]
    if not indices:
        return unavailable(name, role, "no finite normalized RMS emittance measurements"), []
    errors = [100*abs(values[i]/target - 1) for i in indices]
    peak = indices[errors.index(max(errors))]
    result = checked(name, role, max(errors), 0, "%", ref["absolute_emittance_tolerance_pct"],
                     reference_emittance_m=target, measured_emittance_at_peak_m=values[peak],
                     peak_s_m=finite_or_none(table["s"][peak]), samples=len(values), evaluated_samples=len(indices),
                     complete_history=len(values) == len(indices), definition_basis=definition_basis,
                     history_interval_m=[finite_or_none(table["s"][0]), finite_or_none(table["s"][-1])])
    if len(indices) != len(values):
        result.update(metric_is_lower_bound=True, diagnostic="finite-sample maximum retained; some recorded emittance values are unavailable")
        if result["verdict"] != "fail":
            result["verdict"] = "unscorable"
    diagnostics = []
    if fodo.finite_number(values[0]) and values[0] > 0:
        drifts = [100*abs(values[i]/values[0] - 1) for i in indices]
        i = indices[drifts.index(max(drifts))]
        diagnostics.append(dict(check="peak_relative_emittance_drift_" + plane, source_role=role,
                                observed=max(drifts), unit="%", first_emittance_m=values[0],
                                first_s_m=finite_or_none(table["s"][0]), peak_s_m=finite_or_none(table["s"][i]),
                                complete_history=len(values) == len(indices), contributes_to_physics_success=False))
    return result, diagnostics


def score(artifacts, ref, emittance_source="statistics"):
    validate_reference(ref)
    if emittance_source not in ("statistics", "snapshots"):
        raise ValueError("emittance_source must be statistics or snapshots")
    checks, diagnostics = [], []
    def table(role, fields):
        return artifacts.table(role, fields, validate_history=False, allow_nonfinite=True)
    try:
        s = table("statistics", {"s": fodo.LENGTH})["s"]
        if not s or not fodo.finite_number(s[-1]):
            checks.append(unavailable("tracking_distance_error", "statistics", "last statistics position unavailable"))
        else:
            checks.append(checked("tracking_distance_error", "statistics", s[-1]-ref["cell_length_m"], 0, "m",
                                  ref["tracking_distance_tolerance_m"], final_statistics_s_m=s[-1],
                                  cell_length_m=ref["cell_length_m"], position_basis="final recorded statistics sample; not proven simulation termination"))
        checks.append(coverage(s, ref))
    except BAD as exc:
        checks.extend(unavailable(name, "statistics", exc) for name in ("tracking_distance_error", "tracking_coverage"))
    try:
        checks.append(population(table("statistics", {"s": fodo.LENGTH, "numParticles": fodo.COUNT}), ref))
    except BAD as exc:
        checks.append(unavailable("particle_conservation", "statistics", exc))
    for plane in "xy":
        try:
            checks.append(envelope_error(table("statistics", {"s": fodo.LENGTH, "rms_"+plane: fodo.LENGTH}), ref, plane))
        except BAD as exc:
            checks.append(unavailable("envelope_rms_error_" + plane, "statistics", exc))
        try:
            history = table(emittance_source, {"s": fodo.LENGTH, "emit_n"+plane: fodo.EMITTANCE})
            basis = normalization(artifacts, emittance_source, plane)
            check, drift = absolute_emittance(history, ref, plane, emittance_source, basis)
            checks.append(check)
            diagnostics.extend(drift)
        except BAD as exc:
            checks.append(unavailable("absolute_normalized_emittance_error_" + plane, emittance_source, exc))
    if ref["benchmark"].endswith("vague"):
        for plane in "xy":
            try:
                curve = table("analytic_curve", {"s": fodo.LENGTH, "rms_"+plane: fodo.LENGTH})
                checks.append(envelope_error(curve, ref, plane, "analytic_curve", complete_cell=True))
            except BAD as exc:
                checks.append(unavailable("agent_analytic_envelope_rms_error_" + plane, "analytic_curve", exc))
    return checks, [], diagnostics
