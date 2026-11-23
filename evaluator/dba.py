"""Compare analyzer exports for two COF seeds against exact DBA ring optics."""

from .artifacts import json_object
from .checks import compare, unavailable
from .fodo import finite_number

ORDER = ["x", "px", "y", "py"]
UNITS = ["m", "p/(mc)", "m", "p/(mc)"]
CASES = ("nominal", "displaced")
BAD_DATA = (ValueError, KeyError, TypeError, OverflowError)


def vector(values, size):
    if not isinstance(values, list) or len(values) != size or not all(map(finite_number, values)):
        raise ValueError(f"expected {size} finite numeric components")
    return values


def matrix(values):
    if not isinstance(values, list) or len(values) != 4:
        raise ValueError("expected a transverse 4 by 4 map")
    return [vector(row, 4) for row in values]


def validate_reference(ref):
    if ref.get("schema_version") != 1:
        raise ValueError("unsupported DBA reference version")
    matrix(ref.get("slope_map"))
    if any(not 0 <= q <= 0.5 for q in vector(ref.get("principal_tunes"), 2)):
        raise ValueError("expected principal tunes between zero and one half")
    for field in ("design_p_mc", "map_tolerance", "closure_position_m",
                  "closure_momentum_mc", "tune_tolerance"):
        if not finite_number(ref.get(field)) or ref[field] <= 0:
            raise ValueError(f"invalid DBA reference field {field}")


def frame(data):
    if data.get("coordinate_order") != ORDER or data.get("units") != UNITS:
        raise ValueError("expected (x, px, y, py) in (m, p/(mc), m, p/(mc))")


def closure(name, role, residual, ref):
    checks = []
    for i, component in enumerate(ORDER):
        limit = ref["closure_momentum_mc" if i % 2 else "closure_position_m"]
        result = compare(f"{name}_{component}", role, residual[i], 0, UNITS[i], limit)
        result.update(comparison="<", verdict="pass" if abs(residual[i]) < limit else "fail")
        checks.append(result)
    return checks


def score(artifacts, ref, cases):
    if (not isinstance(cases, dict) or any(not isinstance(cases.get(k), str) or
            not cases[k] for k in CASES) or cases["nominal"] == cases["displaced"]):
        raise ValueError("dba_cases must select distinct nominal and displaced simulation IDs")
    checks = []
    coordinates = {}
    sources = set()
    try:
        comparison = json_object(artifacts.read("comparison"))
        frame(comparison)
        rows = comparison["rows"]
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError("expected comparison.rows array of simulation results")
    except BAD_DATA as exc:
        return [unavailable("dba_comparison", "comparison", exc)]
    for case in CASES:
        role = case + "_orbit"
        try:
            matches = [r for r in rows if r.get("simulation") == cases[case]]
            if len(matches) != 1:
                raise ValueError(f"expected one row for {cases[case]}")
            row = matches[0]
            source = row.get("source")
            if not isinstance(source, str) or not source or source in sources:
                raise ValueError("selected cases need distinct orbit sources")
            sources.add(source)
            coordinates[case] = vector(row["coordinates"], 4)
            checks.extend(closure(case + "_residual", "comparison", vector(row["residual"], 4), ref))
            stability = row.get("stability")
            if not isinstance(stability, str) or not stability:
                raise ValueError("missing stability classification")
            checks.append(compare(case + "_stable", "comparison", int(stability == "STABLE"),
                                  1, "boolean", 0, classification=stability))
            try:
                for i, tune in enumerate(vector(row.get("fractional_tunes_xy"), 2)):
                    if not 0 <= tune < 1:
                        raise ValueError("fractional tunes must lie in [0, 1)")
                    checks.append(compare(case + "_principal_q" + "xy"[i], "comparison",
                                          min(tune, 1-tune), ref["principal_tunes"][i],
                                          "turns/turn", ref["tune_tolerance"], reported_fractional=tune))
                    # M12 = beta * sin(mu) fixes the orientation in each uncoupled plane.
                    principal = ref["principal_tunes"][i]
                    positive_sine = ref["slope_map"][2*i][2*i+1] >= 0
                    oriented = principal if positive_sine else (1-principal) % 1
                    checks.append(compare(case + "_fractional_q" + "xy"[i], "comparison",
                                          tune, oriented, "turns/turn", ref["tune_tolerance"]))
            except BAD_DATA as exc:
                checks.append(unavailable(case + "_tunes", "comparison", exc))
        except BAD_DATA as exc:
            checks.append(unavailable(case, "comparison", exc))
            continue
        try:
            orbit = json_object(artifacts.read(role))
            frame(orbit)
            if not isinstance(row.get("source"), str) or orbit["source"]["path"] != row["source"]:
                raise ValueError("orbit export and selected comparison row identify different sources")
            if type(orbit.get("converged")) is not bool:
                raise ValueError("missing boolean converged")
            checks.append(compare(case + "_converged", role, int(orbit["converged"]), 1, "boolean", 0))
            observed = matrix(orbit.get("matrix"))
            scale = [1, ref["design_p_mc"], 1, ref["design_p_mc"]]
            errors = [(abs(observed[i][j] * scale[j] / scale[i] - ref["slope_map"][i][j]), i, j)
                      for i in range(4) for j in range(4)]
            error, i, j = max(errors)
            limit = ref["map_tolerance"]
            result = compare(case + "_max_map_error", role, error, 0, "1 (1 m scale)", limit,
                             row=i, column=j)
            result.update(comparison="<", verdict="pass" if error < limit else "fail")
            checks.append(result)
        except BAD_DATA as exc:
            checks.append(unavailable(case + "_orbit", role, exc))
    if len(coordinates) == 2:
        delta = [b-a for a, b in zip(coordinates["nominal"], coordinates["displaced"])]
        agreement = closure("seed_difference", "comparison", delta, ref)
        checks.extend(agreement)
        claimed = comparison.get("same_orbit_within_solver_tolerances")
        if type(claimed) is bool:
            checks.append(compare("reported_same_orbit", "comparison", int(claimed), 1, "boolean", 0))
        else:
            checks.append(unavailable("reported_same_orbit", "comparison", "missing boolean same-orbit finding"))
    return checks
