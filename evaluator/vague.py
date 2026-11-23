"""Agent-derived matching and linear-optics evidence for the vague FODO prompt."""
import math

from . import fodo
from .artifacts import json_object
from .checks import compare, unavailable


def matching(artifacts, ref):
    doc = json_object(artifacts.read("matching"))
    data = doc.get("data", doc)
    if not isinstance(data, dict):
        raise ValueError("expected matching data object")
    planes = data.get("matching", data)
    results = []
    phase = ref["phase_space_reference"]
    bg = math.sqrt((1 + phase["kinetic_energy_MeV"] / phase["proton_rest_energy_MeV"])**2 - 1)
    for i, plane in enumerate("xy", 1):
        role = "matching"
        try:
            item = planes[plane]
            if "sigma_p_mc" in item:
                width, corr = item["sigma_p_mc"], item.get("correlation", item.get("rho"))
            else:
                # Agent's geometric covariance in (position [m], slope [rad]).
                cov = item["covariance"]
                if (not isinstance(cov, list) or len(cov) != 2 or
                        any(len(row) != 2 or not all(map(fodo.finite_number, row)) for row in cov)
                        or min(cov[0][0], cov[1][1]) <= 0 or not math.isclose(cov[0][1], cov[1][0])):
                    raise ValueError("invalid 2 by 2 position/slope covariance")
                width = bg * math.sqrt(cov[1][1])
                corr = cov[0][1] / math.sqrt(cov[0][0] * cov[1][1])
            if not all(map(fodo.finite_number, (width, corr))):
                raise ValueError("expected a finite width and signed correlation")
            rho = phase["entrance_s_rho_x_rho_y"][0][i]
            size = ref["curve_s_sigma_x_sigma_y_m"][0][i]
            target = phase["normalized_emittance_m"][plane] / (size * math.sqrt(1-rho*rho))
            results.append(compare("derived_sigma_p" + plane, role, width, target, "p/(mc)",
                                   target * ref["matching_relative_tolerance"]))
            results.append(compare("derived_correlation_" + plane, role, corr, rho, "1",
                                   ref["matching_correlation_tolerance"]))
        except (TypeError, ValueError, IndexError, KeyError) as exc:
            results.append(unavailable("derived_matching_" + plane, role, exc))
    return results


def analytic_curve(artifacts, ref):
    table = artifacts.table("analytic_curve", {name: fodo.LENGTH for name in ("s", "rms_x", "rms_y")})
    s = table["s"]
    if max(b-a for a, b in zip(s, s[1:])) > ref["max_analytic_gap_m"] + 1e-12:
        raise ValueError("insufficient sampling of agent's analytic curve")
    results = []
    for i, plane in enumerate("xy", 1):
        sizes = table["rms_" + plane]
        if min(sizes) <= 0:
            raise ValueError("nonpositive analytic beam size")
        errors = [100*(fodo.interpolate(s, sizes, row[0])/row[i]-1) for row in fodo.grid(ref)]
        rms = math.sqrt(sum(v*v for v in errors)/len(errors))
        results.append(compare("agent_analytic_envelope_" + plane, "analytic_curve", rms, 0, "%",
                               ref["analytic_curve_tolerance_pct"]))
    return results
