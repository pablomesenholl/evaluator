"""Physics checks for the single-cell FODO benchmarks."""

import csv
from bisect import bisect_left
from math import dist, isfinite, sqrt

from .checks import compare

LENGTH = {"m": 1, "mm": 1e-3, "cm": 1e-2}
EMITTANCE = {"m": 1, "m rad": 1, "mm mrad": 1e-6}
COUNT = {"1": 1}
STATISTICS = {"s": LENGTH, "rms_x": LENGTH, "rms_y": LENGTH, "numParticles": COUNT}
SNAPSHOTS = {"s": LENGTH, "emit_nx": EMITTANCE, "emit_ny": EMITTANCE, "num_particles": COUNT}
STAT_EMITTANCE = {"s": LENGTH, "emit_nx": EMITTANCE, "emit_ny": EMITTANCE, "numParticles": COUNT}


def finite_number(value):
    return type(value) in (int, float) and isfinite(value)


def validate_reference(ref):
    if ref.get("schema_version") != 1 or ref.get("benchmark") not in ("fodo-no-spacecharge-precise", "fodo-no-spacecharge-vague"):
        raise ValueError("expected a version 1 single-cell FODO reference")
    for key in ("cell_length_m", "end_window_m", "max_statistics_gap_m",
                "max_snapshot_gap_m", "envelope_tolerance_pct", "emittance_tolerance_pct"):
        if not finite_number(ref.get(key)) or ref[key] <= 0:
            raise ValueError(f"reference needs a positive finite {key}")
    if ref["benchmark"].endswith("precise") and not (finite_number(ref.get("particle_count")) and ref["particle_count"] > 0):
        raise ValueError("invalid reference particle count")
    if ref["benchmark"].endswith("vague"):
        for key in ("matching_relative_tolerance", "matching_correlation_tolerance",
                    "analytic_curve_tolerance_pct", "max_analytic_gap_m"):
            if not finite_number(ref.get(key)) or ref[key] <= 0:
                raise ValueError(f"invalid vague FODO tolerance {key}")
        if not isinstance(ref.get("phase_space_reference"), dict):
            raise ValueError("missing matching reference")
    phase = ref.get("phase_space_reference")
    if phase is not None:
        if not isinstance(phase, dict):
            raise ValueError("expected a phase_space_reference object")
        emit = phase.get("normalized_emittance_m")
        if not isinstance(emit, dict) or not all(finite_number(emit.get(q)) and emit[q] > 0 for q in "xy"):
            raise ValueError("expected positive normalized emittance targets in both planes")
        rows = phase.get("entrance_s_rho_x_rho_y")
        if (not isinstance(rows, list) or len(rows) < 2 or any(
                not isinstance(row, list) or len(row) != 3 or not all(map(finite_number, row))
                or max(abs(row[1]), abs(row[2])) > 1 for row in rows)
                or rows[0][0] != 0 or any(b[0] <= a[0] for a, b in zip(rows, rows[1:]))):
            raise ValueError("expected increasing stations and physical correlation targets")
    curve = ref.get("curve_s_sigma_x_sigma_y_m")
    if not isinstance(curve, list) or len(curve) < 3:
        raise ValueError("reference needs a sampled envelope curve")
    for row in curve:
        if (not isinstance(row, list) or len(row) != 3 or not all(map(finite_number, row))
                or min(row[1:]) <= 0):
            raise ValueError("expected finite [s, positive sigma_x, positive sigma_y] in metres")
    stations = [row[0] for row in curve]
    if (stations[0] != 0 or stations[-1] != ref["cell_length_m"]
            or any(b <= a for a, b in zip(stations, stations[1:]))):
        raise ValueError("reference curve must increase from 0 to cell_length_m")
    if not grid(ref):
        raise ValueError("reference needs interior sampling stations inside both coverage margins")


def grid(ref):
    margin = ref["end_window_m"]
    return [row for row in ref["curve_s_sigma_x_sigma_y_m"]
            if margin <= row[0] <= ref["cell_length_m"] - margin]


def interpolate(s, values, target):
    i = bisect_left(s, target)
    if i < len(s) and s[i] == target:
        return values[i]
    if i == 0 or i == len(s):
        raise ValueError(f"no data bracketing s={target:g} m")
    fraction = (target - s[i-1]) / (s[i] - s[i-1])
    return values[i-1] + fraction * (values[i] - values[i-1])


def check_history(table, ref, count_name, max_gap, first_window):
    s = table["s"]
    count = ref["particle_count"] if ref["particle_count"] is not None else table[count_name][0]
    if count < 1 or int(count) != count or min(table[count_name]) != count or max(table[count_name]) != count:
        raise ValueError(f"tolerances require {count} particles throughout the history")
    if abs(s[0]) > first_window or abs(s[-1] - ref["cell_length_m"]) > ref["end_window_m"]:
        raise ValueError(f"incomplete cell coverage: exported s spans {s[0]:g} to {s[-1]:g} m")
    if any(b - a > max_gap + 1e-12 for a, b in zip(s, s[1:])):
        raise ValueError(f"gap larger than {max_gap:g} m in exported history")


def envelope(table, ref):
    check_history(table, ref, "numParticles", ref["max_statistics_gap_m"], ref["end_window_m"])
    curve = ref["curve_s_sigma_x_sigma_y_m"]
    stations = [row[0] for row in curve]
    s = table["s"]
    exit_s = min(s[-1], ref["cell_length_m"])
    results = []
    for column, plane in enumerate("xy", 1):
        sizes = table["rms_" + plane]
        if min(sizes) <= 0:
            raise ValueError(f"nonpositive rms_{plane}")
        points = grid(ref)
        residuals = [(interpolate(s, sizes, row[0]) / row[column] - 1) * 100 for row in points]
        rms = dist(residuals, [0] * len(points)) / sqrt(len(points))
        limit = ref["envelope_tolerance_pct"]
        results.append(compare("envelope_curve_" + plane, "statistics", rms, 0, "%", limit,
                               grid_points=len(points)))
        expected = interpolate(stations, [row[column] for row in curve], exit_s)
        results.append(compare("exit_size_" + plane, "statistics", interpolate(s, sizes, exit_s),
                               expected, "m", expected * limit / 100, s_m=exit_s))
    return results


def emittance(table, ref, role):
    if role == "statistics":
        check_history(table, ref, "numParticles", ref["max_statistics_gap_m"], ref["end_window_m"])
    else:
        gap = ref["max_snapshot_gap_m"]
        check_history(table, ref, "num_particles", gap, gap)
    results = []
    for plane in "xy":
        values = table["emit_n" + plane]
        if min(values) <= 0:
            raise ValueError(f"nonpositive emit_n{plane}")
        drifts = [100 * abs(value / values[0] - 1) for value in values]
        i = drifts.index(max(drifts))
        results.append(compare("peak_emittance_drift_" + plane, role, drifts[i], 0, "%",
                               ref["emittance_tolerance_pct"], first_m=values[0],
                               at_peak_m=values[i], first_s_m=table["s"][0],
                               peak_s_m=table["s"][i], last_s_m=table["s"][-1]))
    return results

def phase_space_diagnostics(artifacts, ref, drift_checks):
    """Report measured offsets from analytic optics without imposing a tolerance."""
    results = []
    phase = ref.get("phase_space_reference", {})

    def record(name, role, value, target, unit, **details):
        results.append(dict(check=name, source_role=role, observed=value, reference=target,
                            difference=value-target, unit=unit, **details))

    for index, plane in enumerate("xy", 1):
        drift = next((c for c in drift_checks if c["check"] == "peak_emittance_drift_" + plane), {})
        name = "initial_normalized_emittance_" + plane
        if phase and abs(drift.get("first_s_m", float("inf"))) <= ref["end_window_m"]:
            record(name, drift["source_role"], drift["first_m"] * 1e6,
                   phase["normalized_emittance_m"][plane] * 1e6, "mm mrad", s_m=drift["first_s_m"])
        else:
            results.append(dict(check=name, diagnostic="requires an entrance emittance measurement and analytic target"))

        for metric, field, units in (("initial_correlation", plane + "p" + plane, COUNT),
                                     ("peak_centroid", "mean_" + plane, LENGTH)):
            name = metric + "_" + plane
            fields = {"s": LENGTH, "numParticles": COUNT, field: units}
            size = "rms_" + plane
            if metric == "peak_centroid":
                fields[size] = LENGTH
            try:
                table = artifacts.table("statistics", fields)
                check_history(table, ref, "numParticles", ref["max_statistics_gap_m"], ref["end_window_m"])
                if metric == "initial_correlation":
                    value = table[field][0]
                    if abs(value) > 1 or not phase:
                        raise ValueError("requires a signed Pearson coefficient and analytic target")
                    rows = phase["entrance_s_rho_x_rho_y"]
                    s = table["s"][0]
                    target = interpolate([r[0] for r in rows], [r[index] for r in rows], s)
                    record(name, "statistics", value, target, "1", s_m=s)
                else:
                    if min(table[size]) <= 0:
                        raise ValueError(f"nonpositive {size}")
                    ratios = [abs(mean)/width for mean, width in zip(table[field], table[size])]
                    i = ratios.index(max(ratios))
                    record(name, "statistics", ratios[i], 0, "rms beam sizes",
                           s_m=table["s"][i], signed_centroid_m=table[field][i])
            except (ValueError, OSError, csv.Error, OverflowError, TypeError) as exc:
                results.append(dict(check=name, source_role="statistics", diagnostic=str(exc)))
    return results
