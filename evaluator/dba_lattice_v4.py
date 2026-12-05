"""Score optimized parameters independently; reported matched tunes are diagnostic."""

from . import dba_lattice_v3 as v3, dba_v2

REVISION = "dba-lattice-physics-v4"


def validate_reference(ref):
    if ref.get("scoring_revision") != REVISION:
        raise ValueError("unsupported DBA lattice scoring revision")
    v3.validate_reference(dict(ref, scoring_revision=v3.REVISION))


def score(artifacts, ref, simulation):
    checks, diagnostics = v3.score(artifacts, ref, simulation)
    for index, check in enumerate(checks):
        if check["check"] != "analytical_full_tune_error":
            continue
        reported = [m for m in check["measurements"] if m["check"].startswith("matched_reported_")]
        primary = [m for m in check["measurements"] if not m["check"].startswith("matched_reported_")]
        checks[index] = dba_v2.category(check["check"], primary, unit=check["unit"], tolerance=ref["tune_tolerance"])
        diagnostics.append(dba_v2.category("matched_reported_full_tune_error", reported,
                                          unit="turns/turn", diagnostic=True))
    return checks, diagnostics
