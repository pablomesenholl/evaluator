"""Validate canonical maps against independent matrix exponentials; no agent data."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from evaluator import dba_lattice_v3 as scoring

DIRECTORY = Path(__file__).resolve().parent
ARCHIVE = ROOT / 'baselines/official-20261124/calibration/dba-lattice/analytic'

def load(path):
    return json.loads(path.read_text())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def analyze():
    source = DIRECTORY / 'independent/machine.py'
    spec = importlib.util.spec_from_file_location('independent_dba', source)
    independent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(independent)
    ref = load(ROOT / 'evaluator/references/dba-lattice.json')
    gamma = ref['gamma0']
    inputs = {str(source.relative_to(ROOT)): sha(source)}
    cases = []
    for role in ('baseline', 'matched'):
        cell, machine = [ARCHIVE / (role + '-' + name + '.json') for name in ('cell', 'machine')]
        for path in (cell, machine):
            inputs[str(path.relative_to(ROOT))] = sha(path)
        spec = load(cell)
        length, strength = spec['elements'][1]['length_m'], spec['elements'][2]['ky_m2']
        observed = scoring.reference_map(length, strength, gamma)
        error = np.max(np.abs(np.array(observed)-load(machine)['ring_map_6d']))
        cases.append(dict(case=role, archived_matrix_max_error=float(error)))
    # Cover the full permitted design box, independent of benchmark outcomes.
    sweep = []
    for length in np.linspace(.95, 1.10, 5):
        for strength in np.linspace(2.70, 3.00, 5):
            cell = load(ARCHIVE / 'baseline-cell.json')
            for el in cell['elements']:
                if el['type'] == 'drift': el['length_m'] = float(length)
                if el['type'] == 'quadrupole': el.update(kx_m2=-float(strength), ky_m2=float(strength))
            exact = np.eye(6)
            sliced = np.eye(6)
            # Separate SciPy matrix-exponential implementation, also composed in slices.
            gamma_prompt = 1 + 2.5/938.27208816
            alternate = np.eye(6)
            for _ in range(6):
                for el in cell['elements']:
                    exact = independent.element_map(el, gamma) @ exact
                    alternate = independent.element_map(el, gamma_prompt) @ alternate
                    partial = dict(el, length_m=el['length_m']/8)
                    for _ in range(8): sliced = independent.element_map(partial, gamma) @ sliced
            own = np.array(scoring.reference_map(float(length), float(strength), gamma))
            sweep.append(dict(drift_length_m=float(length), g_m2=float(strength),
                closed_form_vs_expm=float(np.max(np.abs(own-exact))),
                sliced_vs_expm=float(np.max(np.abs(sliced-exact))),
                reference_constant_sensitivity=float(np.max(np.abs(alternate-exact)))))
    numerical = max([c['archived_matrix_max_error'] for c in cases] +
                    [max(r['closed_form_vs_expm'], r['sliced_vs_expm']) for r in sweep])
    constants = max(r['reference_constant_sensitivity'] for r in sweep)
    return dict(scoring_revision=scoring.REVISION, canonical_coordinates=scoring.COORDINATES,
                dimensionless_coordinates=['x/L0','px/p0','y/L0','py/p0','zeta/L0','eta'],
                characteristic_length_m=1., tolerance=ref['matrix_tolerance'], comparison='<=',
                numerical_max_error=numerical, physical_constant_sensitivity_max=constants,
                supported=max(numerical, constants)<ref['matrix_tolerance'], benchmark_runs_used=False,
                tolerance_justification='1e-8 is a rounded analytical-consistency allowance above independently measured floating-point/composition and proton-rest-mass convention differences. It is not a confidence bound or a uniquely necessary physical tolerance.',
                archived_cases=cases, parameter_sweep=sweep, source_sha256=inputs,
                reference_map_implementation_sha256=sha(Path(scoring.__file__)),
                analysis_sha256=sha(Path(__file__)),
                limitations=['Fixed quadratic Hamiltonian and hard edges; this does not validate higher-order beam dynamics.',
                             'Grid and composition checks establish numerical agreement, not statistical acceptance coverage.',
                             'The reference uses archived full-precision gamma; supplied rest-mass rounding is tested separately.'])

if __name__ == '__main__':
    report = analyze()
    (DIRECTORY / 'calibration.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    print(json.dumps({k:report[k] for k in ('numerical_max_error','physical_constant_sensitivity_max','tolerance','supported')},indent=2))
    if not report['supported']: raise SystemExit('Independent matrix tolerance validation failed')
