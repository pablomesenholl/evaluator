"""DBA tune matching: canonical matrix accuracy and matched design validity.

The frozen v2 scorer remains available for historical replay. Reference maps use
the same quadratic Hamiltonian and hard edges as the archived independent model.
"""

import math

from . import dba, dba_v2 as v2, lattice
from .checks import compare

from .dba_v2 import (read, model_parameters, number, measure, full_tunes, symplectic_error,
                     threshold, flag, residual_measurement, tune_pair, finite_number, BAD, category)


REVISION = "dba-lattice-physics-v3"
COORDINATES = ["x_m", "px_over_p0", "y_m", "py_over_p0", "zeta_m", "eta"]


def matrix(values):
    if not isinstance(values, list) or len(values) != 6:
        raise ValueError("expected a canonical 6 by 6 one-turn map")
    return [dba.vector(row, 6) for row in values]


def multiply(a, b):
    return [[math.fsum(a[i][k]*b[k][j] for k in range(6)) for j in range(6)] for i in range(6)]


def reference_map(length, strength, gamma):
    """Exact hard-edge maps: x''+kx*x=h*eta, zeta'=-h*x+eta/gamma²."""
    ring = [[float(i == j) for j in range(6)] for i in range(6)]
    cell = ring
    for distance, kx, ky, h in ((math.pi/3, .25, 0., .5), (length, 0., 0., 0.),
                                (.2, -strength, strength, 0.), (length, 0., 0., 0.),
                                (math.pi/3, .25, 0., .5)):
        element = [[float(i == j) for j in range(6)] for i in range(6)]
        for start, k in ((0, kx), (2, ky)):
            u = math.sqrt(abs(k))
            c, s = (1., distance) if k == 0 else ((math.cos(u*distance), math.sin(u*distance)/u)
                      if k > 0 else (math.cosh(u*distance), math.sinh(u*distance)/u))
            element[start][start], element[start][start+1] = c, s
            element[start+1][start], element[start+1][start+1] = -k*s, c
            if h and start == 0:
                element[0][5], element[1][5] = h*(1-c)/k, h*s
                element[4][0], element[4][1] = -h*s, -h*(1-c)/k
                element[4][5] = distance/gamma**2-h*h*(distance-s)/k
        if not h:
            element[4][5] = distance/gamma**2
        cell = multiply(element, cell)
    for _ in range(6):
        ring = multiply(cell, ring)
    return ring


def dimensionless_map(values, length_scale):
    if length_scale <= 0:
        raise ValueError("expected positive characteristic length")
    raw = matrix(values)
    scales = [length_scale, 1.] * 3
    return [[value*scales[j]/scales[i] for j, value in enumerate(row)] for i, row in enumerate(raw)]


def matrix_error(data, reference, length_scale):
    if data.get("canonical_coordinates", COORDINATES) != COORDINATES:
        raise ValueError("unsupported declared canonical coordinate convention")
    observed = dimensionless_map(data.get("one_turn_map", data.get("one_turn_map_6x6")), length_scale)
    expected = dimensionless_map(reference, length_scale)
    error, i, j = max((abs(observed[i][j]-expected[i][j]), i, j) for i in range(6) for j in range(6))
    return error, [i, j]


def validate_reference(ref):
    if ref.get("scoring_revision") != REVISION or ref.get("benchmark") != "dba-lattice":
        raise ValueError("unsupported DBA lattice scoring revision")
    v2.validate_reference(dict(ref, scoring_revision=v2.REVISIONS["dba-lattice"]))
    if ref.get("canonical_coordinates") != COORDINATES:
        raise ValueError("unsupported canonical reference coordinates")
    if not v2.number(ref.get("matrix_tolerance")) > 0 or not v2.number(ref.get("gamma0")) > 1:
        raise ValueError("invalid matrix tolerance or reference gamma")
    matrix(ref["baseline"]["canonical_one_turn_map"])


def score(artifacts, ref, simulation):
    groups = {name: [] for name in ("lattice_parameter_validity", "geometric_closure", "symplecticity_residual",
                                   "analytical_full_tune_error", "cof_validity", "opalx_full_tune_error")}
    dispersion, baseline_consistency = [], []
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
            (baseline_consistency if role == "baseline" else groups["lattice_parameter_validity"]).append(measure(role+"_"+key, role, lambda: parameter(i)))

        def stable():
            parameters = model_parameters(data)
            try:
                lattice.cell_optics(*parameters)
                return flag(role+"_linearly_stable", role, True, True)
            except (ValueError, OverflowError) as exc:
                return compare(role+"_linearly_stable", role, 0, 1, "boolean", 0, diagnostic=str(exc))
        if role == "matched":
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
            for origin in (("reported",) if role == "baseline" else ("reported", "independent")):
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
    groups["analytical_one_turn_matrix_error"] = []
    for role, data in models.items():
        def canonical_error():
            reference = (ref["baseline"]["canonical_one_turn_map"] if role == "baseline" else
                         reference_map(*model_parameters(data), ref["gamma0"]))
            error, entry = matrix_error(data, reference, ref["characteristic_length_m"])
            return threshold(role, role, error, ref["matrix_tolerance"], peak_entry_zero_based=entry,
                             coordinate_order=COORDINATES, characteristic_length_m=ref["characteristic_length_m"])
        groups["analytical_one_turn_matrix_error"].append(measure(role, role, canonical_error))
    numeric["analytical_one_turn_matrix_error"] = ("1", ref["matrix_tolerance"])
    checks = [category(name, values, unit=numeric.get(name, ("boolean", 0))[0], tolerance=numeric.get(name, (None, 0))[1])
              for name, values in groups.items()]
    consistency = category("baseline_parameter_consistency", baseline_consistency, diagnostic=True)
    consistency["consistent"] = (all(m["verdict"] == "pass" for m in baseline_consistency)
                                 if consistency["complete_evidence"] else None)
    consistency["observed"] = int(consistency["consistent"]) if consistency["consistent"] is not None else None
    consistency["absolute_error"] = 1-consistency["observed"] if consistency["observed"] is not None else None
    return checks, [category("periodic_horizontal_dispersion_error", dispersion, unit="m", diagnostic=True), consistency]
