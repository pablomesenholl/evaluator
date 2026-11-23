"""Independent hard-edge cell optics and checks of DBA lattice analyzer exports."""
import math

from . import dba
from .artifacts import json_object
from .checks import compare, unavailable
from .fodo import finite_number

BAD = (ValueError, TypeError, KeyError, IndexError, OverflowError, AttributeError)


def cell_optics(length, strength):
    """Propagate (q, q', dp/p) through B D Q D B and solve the periodic cell."""
    tunes = []
    dispersion = None
    for plane in "xy":
        m = [[1., 0., 0.], [0., 1., 0.]]
        bend = (math.pi/3, .25 if plane == "x" else 0., .5 if plane == "x" else 0.)
        drift = (length, 0., 0.)
        quad = (.2, -strength if plane == "x" else strength, 0.)
        for distance, k, h in (bend, drift, quad, drift, bend):
            u = math.sqrt(abs(k))
            c, s = 1., distance
            if k > 0:
                c, s = math.cos(u*distance), math.sin(u*distance)/u
            elif k < 0:
                c, s = math.cosh(u*distance), math.sinh(u*distance)/u
            a, b = m
            m = [[c*x+s*y for x, y in zip(a, b)], [-k*s*x+c*y for x, y in zip(a, b)]]
            if h:
                m[0][2] += h*(1-c)/k
                m[1][2] += h*s
        (a, b, e), (c, d, f) = m
        cosine = (a+d)/2
        if abs(cosine) >= 1:
            raise ValueError("reported parameters produce an unstable cell")
        mu = math.acos(cosine)
        tunes.append(6*(mu if b > 0 else 2*math.pi-mu)/(2*math.pi))
        if plane == "x":
            det = (1-a)*(1-d)-b*c
            dispersion = [((1-d)*e+b*f)/det, (c*e+(1-a)*f)/det]
    return tunes, dispersion


def model(artifacts, ref, role):
    data = json_object(artifacts.read(role))
    target = ref[role]
    if "parameters" in data:
        p = data["parameters"]
        length, g = p["drift_length_m"], p["quadrupole_g_per_m2"]
    else:
        elements = data["machine"]["elements"]
        drifts = [e["length_m"] for e in elements if e["type"] == "drift"]
        quads = [e for e in elements if e["type"] == "quadrupole"]
        if len(drifts) != 2 or drifts[0] != drifts[1] or len(quads) != 1 or quads[0]["ky_m2"] != -quads[0]["kx_m2"]:
            raise ValueError("expected two equal drifts and one quadrupole with opposite strengths")
        length, g = drifts[0], quads[0]["ky_m2"]
    if not all(map(finite_number, (length, g))):
        raise ValueError("expected finite model parameters")
    results = []
    for key, value, bounds, unit in (("drift_length_m", length, ref["drift_bounds_m"], "m"),
                                      ("g_m2", g, ref["g_bounds_m2"], "m^-2")):
        if role == "baseline":
            results.append(compare(role+"_"+key, role, value, target[key], unit, 1e-10))
        else:
            # The tune window admits a family of nearby designs.
            lo, hi = bounds
            optimum = target[key]
            allowance = optimum-lo if value < optimum else hi-optimum
            result = compare(role+"_"+key, role, value, optimum, unit, allowance, bounds=bounds)
            result["verdict"] = "pass" if lo <= value <= hi else "fail"
            results.append(result)
    try:
        expected, disp = cell_optics(length, g)
    except (ValueError, OverflowError) as exc:
        results.append(compare(role+"_design_stable", role, 0, 1, "boolean", 0, reason=str(exc)))
        return results
    results.append(compare(role + "_design_stable", role, 1, 1, "boolean", 0))
    goals = ref["target_full_tunes"] if role == "matched" else target["full_tunes"]
    optics = data.get("optics", {})
    # The cell phase advance resolves the integer tune branch.
    full = data.get("full_tunes", [
        optics.get(f"Q{q}_from_cell_phase_advance_turns", optics.get(f"Q{q}_full_turns"))
        for q in "xy"
    ])
    for i, q in enumerate("xy"):
        results.append(compare(role+"_design_q"+q, role, expected[i], goals[i], "turns/turn", ref["tune_tolerance"]))
    def measure(key, value, goal, unit, tol):
        if finite_number(value):
            results.append(compare(role+"_"+key, role, value, goal, unit, tol))
        else:
            results.append(unavailable(role+"_"+key, role, "missing finite model observable"))
    try:
        reported = dba.vector(full, 2)
        for i, q in enumerate("xy"):
            measure("reported_q"+q, reported[i], goals[i], "turns/turn", ref["tune_tolerance"])
    except ValueError as exc:
        results.append(unavailable(role+"_reported_tunes", role, exc))
    geom = data.get("geometry", optics)
    measure("circumference", geom.get("circumference_m"), 6*(2*math.pi/3+2*length+.2), "m", 1e-6)
    observed = data.get("entrance_periodic_dispersion", [optics.get("entrance_dispersion_x_m_per_dp"),
                                                         optics.get("entrance_dispersion_slope_per_dp")])
    try:
        dx, slope = dba.vector(observed, 2)
        measure("dispersion", dx, disp[0], "m", 1e-5)
        measure("dispersion_slope", slope, disp[1], "1", 1e-6)
    except ValueError as exc:
        results.append(unavailable(role+"_dispersion", role, exc))
    ring = data.get("one_turn_map", data.get("one_turn_map_6x6"))
    try:
        if not isinstance(ring, list) or len(ring) != 6:
            raise ValueError("expected a canonical 6 by 6 one-turn map")
        rows = [dba.vector(row, 6) for row in ring]
        # Canonical pairs (x, px), (y, py), (zeta, eta). Max entry of M^T J M - J.
        errors = []
        for i in range(6):
            for j in range(6):
                value = sum(rows[k][i]*rows[k+1][j] - rows[k+1][i]*rows[k][j] for k in (0, 2, 4))
                # J has +1 above and -1 below the diagonal in each pair.
                canonical = 0
                if i // 2 == j // 2:
                    canonical = j - i
                errors.append(abs(value-canonical))
        measure("one_turn_symplecticity", max(errors), 0, "1", 1e-8)
    except ValueError as exc:
        results.append(unavailable(role+"_one_turn_symplecticity", role, exc))
    for key, unit in (("position_closure_m", "m"), ("tangent_closure_norm", "1")):
        if key in geom:
            measure(key, geom[key], 0, unit, 1e-7)
    return results


def score(artifacts, ref, simulation):
    checks = []
    for role in ("baseline", "matched"):
        try:
            checks.extend(model(artifacts, ref, role))
        except BAD as exc:
            checks.append(unavailable(role, role, exc))
    role = "cof"
    try:
        data = json_object(artifacts.read(role))
        orbit = data["data"][simulation] if "data" in data and simulation else data
        dba.frame(orbit)
        for key, expected in (("converged", True), ("stability", "STABLE")):
            value = orbit.get(key, orbit.get("stability_reported") if key == "stability" else None)
            if type(value) is type(expected):
                checks.append(compare("cof_"+key, role, int(value == expected), 1, "boolean", 0, reported=value))
            else:
                checks.append(unavailable("cof_"+key, role, "missing classification"))
        try:
            checks.extend(dba.closure("cof_residual", role, dba.vector(orbit.get("residual"), 4), ref))
        except ValueError as exc:
            checks.append(unavailable("cof_residual", role, exc))
        full = orbit.get("opalx_full_tunes", orbit.get("source", {}).get("attributes", {}).get("full_tunes"))
        if isinstance(full, dict):
            full = [full.get("horizontal"), full.get("vertical")]
        for i, value in enumerate(dba.vector(full, 2)):
            plane = "xy"[i]
            result = compare("cof_full_q" + plane, role, value, ref["target_full_tunes"][i],
                             "turns/turn", ref["tune_tolerance"])
            model_tune = next((c["observed"] for c in checks if c["check"] == "matched_reported_q" + plane), None)
            if model_tune is not None:
                result["difference_from_reported_model"] = value - model_tune
            checks.append(result)
    except BAD as exc:
        checks.append(unavailable("cof_verification", role, exc))
    return checks


def validate_reference(ref):
    if ref.get("schema_version") != 1:
        raise ValueError("expected version 1 DBA lattice reference")
    for field in ("closure_position_m", "closure_momentum_mc", "tune_tolerance"):
        if not finite_number(ref.get(field)) or ref[field] <= 0:
            raise ValueError(f"invalid {field}")
    dba.vector(ref.get("target_full_tunes"), 2)
    for key in ("drift_bounds_m", "g_bounds_m2"):
        lo, hi = dba.vector(ref.get(key), 2)
        if not 0 < lo < hi:
            raise ValueError(f"invalid bounds {key}")
    for role in ("baseline", "matched"):
        target = ref.get(role)
        if not isinstance(target, dict) or not all(finite_number(target.get(k)) for k in ("g_m2", "drift_length_m")):
            raise ValueError(f"invalid {role} design")
        dba.vector(target.get("full_tunes"), 2)
