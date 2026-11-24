"""Regression checks using the independently calibrated native DBA outputs."""
import json
from pathlib import Path
import unittest

from evaluator import dba, lattice

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'baselines/official-20261124'


def load(path):
    return json.loads(path.read_text())


class Evidence:
    def __init__(self, roles):
        self.roles = roles

    def read(self, role):
        return json.dumps(self.roles[role]).encode()


class ReferenceBaselineTests(unittest.TestCase):
    def test_review_preserves_existing_scoring_values(self):
        for original in (BUNDLE / 'pilot-profiles').glob('*.json'):
            current = load(ROOT / 'evaluator/references' / original.name)
            for key, value in load(original).items():
                if key not in ('status', 'shared_optics_sha256'):
                    self.assertEqual(current[key], value, (original.name, key))

    def test_electron_calibrated_starts_pass(self):
        roles, rows = {}, []
        for case in dba.CASES:
            path = BUNDLE / 'calibration/dba-cof-1/selected-cases' / ('double-fd-' + case) / 'closed-orbit.json'
            raw = load(path)
            roles[case + '_orbit'] = {**raw, 'coordinate_order': dba.ORDER,
                                     'units': dba.UNITS, 'source': {'path': str(path)}}
            # Native full tunes retain the phase orientation; fold only the integer part.
            rows.append({'simulation': case, 'source': str(path), 'coordinates': raw['coordinates'],
                         'residual': raw['residual'], 'stability': raw['stability'],
                         'fractional_tunes_xy': [raw['full_tunes'][p] % 1 for p in ('horizontal', 'vertical')]})
        roles['comparison'] = {'coordinate_order': dba.ORDER, 'units': dba.UNITS, 'rows': rows,
                               'same_orbit_within_solver_tolerances': all(
                                   abs(a-b) < 1e-7 for a, b in zip(rows[0]['coordinates'], rows[1]['coordinates']))}
        checks = dba.score(Evidence(roles), load(ROOT / 'evaluator/references/dba-cof.json'),
                           {'nominal': 'nominal', 'displaced': 'displaced'})
        self.assertEqual(len(checks), 27)
        self.assertTrue(all(c['verdict'] == 'pass' for c in checks), checks)

    def test_proton_analytic_machines_and_native_matched_tunes_pass(self):
        ref = load(ROOT / 'evaluator/references/dba-lattice.json')
        roles = {}
        for case in ('baseline', 'matched'):
            machine = load(BUNDLE / 'calibration/dba-lattice/analytic' / (case + '-machine.json'))
            roles[case] = {'parameters': {'drift_length_m': ref[case]['drift_length_m'],
                                         'quadrupole_g_per_m2': ref[case]['g_m2']},
                           'full_tunes': machine['full_tunes'],
                           'geometry': {'circumference_m': machine['circumference_m'],
                                        'position_closure_m': machine['position_closure_m']},
                           'entrance_periodic_dispersion': machine['periodic_dispersion_m_and_slope'],
                           'one_turn_map': machine['ring_map_6d']}
        raw = load(BUNDLE / 'calibration/dba-lattice/selected-cases/matched/bare-cof.json')
        roles['cof'] = {**raw, 'coordinate_order': dba.ORDER, 'units': dba.UNITS,
                        'opalx_full_tunes': raw['full_tunes']}
        checks = lattice.score(Evidence(roles), ref, None)
        self.assertEqual(len(checks), 32)
        self.assertTrue(all(c['verdict'] == 'pass' for c in checks), checks)
