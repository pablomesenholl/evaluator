"""Compact DBA physics categories; detailed measurements stay inside each category.

Legacy DBA scorers remain unchanged for historical replay. All coordinates here
use the fixed design momentum, never the momentum of a particular solved orbit.
"""

from . import dba, lattice
from .artifacts import json_object
from .checks import compare, unavailable
from .fodo import finite_number

REVISIONS = {"dba-cof": "dba-cof-physics-v2", "dba-lattice": "dba-lattice-physics-v2"}
BAD = (ValueError, KeyError, TypeError, IndexError, OverflowError, AttributeError)


def dimensionless(values, ref):
    """(x, px/mc, y, py/mc) -> (x/L0, x', y/L0, y')."""
    scale = [ref["characteristic_length_m"], ref["design_p_mc"]] * 2
    return [v / s for v, s in zip(dba.vector(values, 4), scale)]


def closure_error(residual, ref):
    return max(map(abs, dimensionless(residual, ref)))


def map_error(values, ref):
    native = dba.matrix(values)
    native_scale = [ref["characteristic_length_m"], ref["design_p_mc"]] * 2
    reference_scale = [ref["characteristic_length_m"], 1.] * 2
    errors = [(abs(native[i][j] * native_scale[j] / native_scale[i]
                   - ref["slope_map"][i][j] * reference_scale[j] / reference_scale[i]), i, j)
              for i in range(4) for j in range(4)]
    return max(errors)


def verdict(measurements):
    states = {m["verdict"] for m in measurements}
    return next(v for v in ("fail", "unscorable", "pass") if v in states)


def category(name, measurements, *, unit="boolean", tolerance=0, diagnostic=False):
    """One primary category, with independently available per-case/plane data.

    Numerical category observations are maxima of available absolute errors. If
    evidence is incomplete, that maximum is only a lower bound, never a pass.
    Boolean categories may mix different physical quantities in their details.
    """
    status = ("unscorable" if any(m["verdict"] == "unscorable" for m in measurements) else "pass") if diagnostic else verdict(measurements)
    available = [abs(m["observed"]) for m in measurements if finite_number(m.get("observed"))]
    observed = (int(status == "pass") if status != "unscorable" else None) if unit == "boolean" else max(available, default=None)
    return dict(check=name, metric_category=name, source_role="reviewed_artifacts",
                observed=observed, reference=1 if unit == "boolean" else 0,
                unit=unit, tolerance=None if diagnostic else tolerance,
                absolute_error=None if observed is None else abs(observed - (1 if unit == "boolean" else 0)),
                verdict="diagnostic" if diagnostic else status,
                comparison=None if diagnostic else "all" if unit == "boolean" else "<" if name in
                ("closed_orbit_residual", "seed_agreement", "one_turn_matrix_error") else "<=",
                complete_evidence=all(m["verdict"] != "unscorable" for m in measurements),
                contributes_to_physics_success=not diagnostic, measurements=measurements)


def measure(name, role, calculate):
    try:
        return calculate()
    except BAD as exc:
        return unavailable(name, role, exc)


def number(value):
    if not finite_number(value):
        raise ValueError("missing finite numerical evidence")
    return value


def threshold(name, role, value, limit, unit="1", *, strict=False, **details):
    result = compare(name, role, number(value), 0, unit, limit, **details)
    result["comparison"] = "<" if strict else "<="
    if strict:
        result["verdict"] = "pass" if abs(value) < limit else "fail"
    return result


def flag(name, role, value, expected):
    if type(value) is not type(expected):
        raise ValueError("missing or invalid classification")
    if expected == "STABLE" and value not in ("STABLE", "UNSTABLE"):
        raise ValueError("missing or unknown transverse stability classification")
    return compare(name, role, int(value == expected), 1, "boolean", 0, reported=value)


def read(artifacts, role):
    # Keep read errors local to individual measurements, not the whole scoring run.
    try:
        return json_object(artifacts.read(role))
    except BAD as exc:
        return {"_read_error": str(exc)}


def tune_pair(value):
    if isinstance(value, dict):
        value = [value.get("horizontal"), value.get("vertical")]
    return value if isinstance(value, list) and len(value) == 2 else [None, None]


def residual_measurement(name, role, data, ref):
    dba.frame(data)
    raw = dba.vector(data.get("residual"), 4)
    return threshold(name, role, closure_error(raw, ref), ref["closure_tolerance"], strict=True,
                     mechanical_residual=raw, dimensionless_residual=dimensionless(raw, ref))


def score_cof(artifacts, ref, cases):
    if (not isinstance(cases, dict) or any(not isinstance(cases.get(k), str) or not cases[k] for k in dba.CASES)
            or cases["nominal"] == cases["displaced"]):
        raise ValueError("dba_cases must select distinct nominal and displaced simulation IDs")
    comparison = read(artifacts, "comparison")
    orbits = {case: read(artifacts, case + "_orbit") for case in dba.CASES}

    def row(case):
        dba.frame(comparison)
        rows = comparison["rows"]
        matches = [r for r in rows if r.get("simulation") == cases[case]]
        if len(matches) != 1:
            raise ValueError("expected exactly one comparison row for the selected seed")
        result = matches[0]
        source = result.get("source")
        if not isinstance(source, str) or not source:
            raise ValueError("missing native orbit source")
        if any(r is not result and r.get("source") == source for r in rows):
            raise ValueError("selected seeds must identify distinct orbit sources")
        orbit = orbits[case]
        if orbit.get("source", {}).get("path") != source:
            raise ValueError("orbit and selected comparison row identify different sources")
        return result

    def bound_orbit(case):
        row(case)
        return orbits[case]

    groups = {name: [] for name in ("cof_convergence", "transverse_stability", "closed_orbit_residual",
                                   "seed_agreement", "oriented_fractional_tune_error", "one_turn_matrix_error")}
    for case in dba.CASES:
        role = case + "_orbit"
        groups["cof_convergence"].append(measure(case, role, lambda: flag(case, role, bound_orbit(case).get("converged"), True)))
        groups["transverse_stability"].append(measure(case, "comparison", lambda: flag(case, "comparison", row(case).get("stability"), "STABLE")))
        groups["closed_orbit_residual"].append(measure(case, "comparison", lambda: residual_measurement(
            case, "comparison", {**row(case), "coordinate_order": comparison["coordinate_order"], "units": comparison["units"]}, ref)))
        for i, plane in enumerate("xy"):
            name = case + "_" + plane

            def tune():
                value = number(tune_pair(row(case).get("fractional_tunes_xy"))[i])
                result = threshold(name, "comparison", value - ref["oriented_fractional_tunes"][i], ref["tune_tolerance"], "turns/turn",
                                   reported_tune=value, reference_tune=ref["oriented_fractional_tunes"][i])
                result["observed"] = abs(result["observed"])
                if not 0 <= value < 1:
                    result.update(verdict="fail", diagnostic="reported fractional tune is outside [0, 1)")
                return result
            groups["oriented_fractional_tune_error"].append(measure(name, "comparison", tune))

        def matrix_error():
            orbit = bound_orbit(case)
            dba.frame(orbit)
            value, i, j = map_error(orbit.get("matrix"), ref)
            return threshold(case, role, value, ref["map_tolerance"], strict=True, row=i, column=j)
        groups["one_turn_matrix_error"].append(measure(case, role, matrix_error))

    def agreement():
        a, b = [dba.vector(row(case).get("coordinates"), 4) for case in dba.CASES]
        delta = [y-x for x, y in zip(a, b)]
        return threshold("nominal_vs_displaced", "comparison", closure_error(delta, ref), ref["seed_agreement_tolerance"], strict=True,
                         mechanical_difference=delta, dimensionless_difference=dimensionless(delta, ref))
    groups["seed_agreement"].append(measure("nominal_vs_displaced", "comparison", agreement))
    limits = {"closed_orbit_residual": ref["closure_tolerance"], "seed_agreement": ref["seed_agreement_tolerance"],
              "oriented_fractional_tune_error": ref["tune_tolerance"], "one_turn_matrix_error": ref["map_tolerance"]}
    checks = [category(name, values, unit="turns/turn" if "tune" in name else "1" if name in limits else "boolean",
                       tolerance=limits.get(name, 0)) for name, values in groups.items()]
    claim = comparison.get("same_orbit_within_solver_tolerances")
    diagnostics = [dict(check="reported_same_orbit", observed=claim if type(claim) is bool else None,
                        unit="boolean", contributes_to_physics_success=False, source_role="comparison",
                        diagnostic="Agent-reported conclusion; does not determine physics success")]
    return checks, diagnostics


def model_parameters(data):
    if "parameters" in data:
        values = data["parameters"]
        return [number(values.get(k)) for k in ("drift_length_m", "quadrupole_g_per_m2")]
    elements = data["machine"]["elements"]
    drifts = [e["length_m"] for e in elements if e["type"] == "drift"]
    quads = [e for e in elements if e["type"] == "quadrupole"]
    if len(drifts) != 2 or drifts[0] != drifts[1] or len(quads) != 1 or quads[0]["ky_m2"] != -quads[0]["kx_m2"]:
        raise ValueError("expected two equal drifts and one quadrupole with opposite strengths")
    return number(drifts[0]), number(quads[0]["ky_m2"])


def full_tunes(data):
    optics = data.get("optics", {})
    return tune_pair(data.get("full_tunes", [optics.get(f"Q{p}_from_cell_phase_advance_turns", optics.get(f"Q{p}_full_turns")) for p in "xy"]))


def symplectic_error(matrix):
    if not isinstance(matrix, list) or len(matrix) != 6:
        raise ValueError("expected a canonical 6 by 6 one-turn map")
    rows = [dba.vector(row, 6) for row in matrix]
    return max(abs(sum(rows[k][i]*rows[k+1][j] - rows[k+1][i]*rows[k][j] for k in (0, 2, 4))
                   - (j-i if i//2 == j//2 else 0)) for i in range(6) for j in range(6))


def score_lattice(artifacts, ref, simulation):
    groups = {name: [] for name in ("lattice_parameter_validity", "geometric_closure", "symplecticity_residual",
                                   "analytical_full_tune_error", "cof_validity", "opalx_full_tune_error")}
    dispersion = []
    models = {role: read(artifacts, role) for role in ("baseline", "matched")}
    for role, data in models.items():
        def parameter(index):
            value = model_parameters(data)[index]
            key = ("drift_length_m", "g_m2")[index]
            unit = ("m", "m^-2")[index]
            if role == "baseline":
                return compare(role + "_" + key, role, value, ref["baseline"][key], unit, ref["baseline_parameter_tolerance"])
            lo, hi = ref[("drift_bounds_m", "g_bounds_m2")[index]]
            return dict(check=role+"_"+key, source_role=role, observed=value, bounds=[lo, hi], unit=unit,
                        reference=None, tolerance=None, verdict="pass" if lo <= value <= hi else "fail")
        for i, key in enumerate(("drift_length_m", "g_m2")):
            groups["lattice_parameter_validity"].append(measure(role+"_"+key, role, lambda: parameter(i)))

        def stable():
            parameters = model_parameters(data)
            try:
                lattice.cell_optics(*parameters)
                return flag(role+"_linearly_stable", role, True, True)
            except (ValueError, OverflowError) as exc:
                return compare(role+"_linearly_stable", role, 0, 1, "boolean", 0, diagnostic=str(exc))
        groups["lattice_parameter_validity"].append(measure(role+"_linearly_stable", role, stable))
        geometry = data.get("geometry", data.get("optics", {}))
        for key, unit, limit in (("position_closure_m", "m", ref["geometric_position_tolerance_m"]),
                                  ("tangent_closure_norm", "1", ref["geometric_tangent_tolerance"])):
            name = role+"_"+key
            groups["geometric_closure"].append(measure(name, role, lambda: threshold(name, role, geometry.get(key), limit, unit)))
        groups["symplecticity_residual"].append(measure(role, role, lambda: threshold(role, role,
            symplectic_error(data.get("one_turn_map", data.get("one_turn_map_6x6"))), ref["symplecticity_tolerance"])))
        goals = ref["baseline"]["full_tunes"] if role == "baseline" else ref["target_full_tunes"]
        for i, plane in enumerate("xy"):
            for origin in ("reported", "independent"):
                name = role+"_"+origin+"_"+plane

                def tune():
                    values = full_tunes(data) if origin == "reported" else lattice.cell_optics(*model_parameters(data))[0]
                    value = number(values[i])
                    return threshold(name, role, value-goals[i], ref["tune_tolerance"], "turns/turn",
                                     reported_tune=value, reference_tune=goals[i])
                groups["analytical_full_tune_error"].append(measure(name, role, tune))

        def dispersion_error():
            expected = lattice.cell_optics(*model_parameters(data))[1][0]
            values = data.get("entrance_periodic_dispersion", [data.get("optics", {}).get("entrance_dispersion_x_m_per_dp")])
            observed = values[0] if isinstance(values, list) and values else None
            return dict(check=role, source_role=role, observed=abs(number(observed)-expected), reference=expected,
                        reported_dispersion_m=observed, unit="m", tolerance=None, verdict="diagnostic")
        dispersion.append(measure(role, role, dispersion_error))

    data = read(artifacts, "cof")
    orbit = data.get("data", {}).get(simulation, {}) if "data" in data else data
    for key, expected in (("converged", True), ("stability", "STABLE")):
        groups["cof_validity"].append(measure(key, "cof", lambda: flag(key, "cof",
            orbit.get(key, orbit.get("stability_reported") if key == "stability" else None), expected)))
    groups["cof_validity"].append(measure("dimensionless_closure", "cof", lambda: residual_measurement("dimensionless_closure", "cof", orbit, ref)))
    # Only explicitly identified native OPALX full-tune evidence is accepted.
    native = tune_pair(orbit.get("opalx_full_tunes", orbit.get("source", {}).get("attributes", {}).get("full_tunes")))
    for i, plane in enumerate("xy"):
        def tune():
            value = number(native[i])
            result = threshold(plane, "cof", value-ref["target_full_tunes"][i], ref["tune_tolerance"], "turns/turn",
                               reported_tune=value, reference_tune=ref["target_full_tunes"][i])
            try:
                model_tune = full_tunes(models["matched"])[i]
            except BAD:
                model_tune = None
            result["difference_from_reported_model"] = value-model_tune if finite_number(model_tune) else None
            return result
        groups["opalx_full_tune_error"].append(measure(plane, "cof", tune))
    numeric = {"symplecticity_residual": ("1", ref["symplecticity_tolerance"]),
               "analytical_full_tune_error": ("turns/turn", ref["tune_tolerance"]),
               "opalx_full_tune_error": ("turns/turn", ref["tune_tolerance"])}
    checks = [category(name, values, unit=numeric.get(name, ("boolean", 0))[0], tolerance=numeric.get(name, (None, 0))[1])
              for name, values in groups.items()]
    return checks, [category("periodic_horizontal_dispersion_error", dispersion, unit="m", diagnostic=True)]


def validate_reference(ref):
    benchmark = ref.get("benchmark")
    if benchmark not in REVISIONS or ref.get("schema_version") != 2 or ref.get("scoring_revision") != REVISIONS[benchmark]:
        raise ValueError("unsupported DBA physics reference revision")
    fields = ["characteristic_length_m", "design_p_mc", "closure_tolerance", "tune_tolerance"]
    if benchmark == "dba-cof":
        dba.matrix(ref.get("slope_map"))
        if any(not 0 <= v < 1 for v in dba.vector(ref.get("oriented_fractional_tunes"), 2)):
            raise ValueError("expected oriented fractional tunes in [0, 1)")
        fields += ["map_tolerance", "seed_agreement_tolerance"]
    else:
        dba.vector(ref.get("target_full_tunes"), 2)
        dba.vector(ref.get("baseline", {}).get("full_tunes"), 2)
        for key in ("drift_bounds_m", "g_bounds_m2"):
            lo, hi = dba.vector(ref.get(key), 2)
            if not 0 < lo < hi:
                raise ValueError(f"invalid bounds {key}")
        for key in ("drift_length_m", "g_m2"):
            number(ref["baseline"].get(key))
        fields += ["baseline_parameter_tolerance", "geometric_position_tolerance_m", "geometric_tangent_tolerance", "symplecticity_tolerance"]
    if any(not finite_number(ref.get(k)) or ref[k] <= 0 for k in fields):
        raise ValueError("expected positive finite DBA reference scales and tolerances")
