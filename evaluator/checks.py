from math import isfinite


def compare(name, role, observed, reference, unit, tolerance, **details):
    error = abs(observed - reference)
    if not isfinite(error):
        raise ValueError(f"{name}: nonfinite error")
    return dict(check=name, source_role=role, observed=observed, reference=reference,
                unit=unit, absolute_error=error, tolerance=tolerance,
                verdict="pass" if error <= tolerance else "fail", **details)


def unavailable(name, role, reason):
    return dict(check=name, source_role=role, verdict="unscorable", observed=None,
                reference=None, absolute_error=None, tolerance=None, unit=None, diagnostic=str(reason))
