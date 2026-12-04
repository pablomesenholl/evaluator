"""Regression checks using the independently calibrated native DBA outputs."""
import json
import hashlib
from pathlib import Path
import unittest

from evaluator import dba, lattice

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'baselines/official-20261124'


def load(path):
    return json.loads(path.read_text())


def published_fodo_reports():
    reports = {}
    for cohort in ROOT.glob('benchmark-runs/*/cohort.json'):
        for entry in load(cohort)['attempts']:
            if entry['benchmark'].startswith('fodo-'):
                reports[entry['id']] = load(cohort.parent / entry['report'])
    return reports


class Evidence:
    def __init__(self, roles):
        self.roles = roles

    def read(self, role):
        return json.dumps(self.roles[role]).encode()


class ReferenceBaselineTests(unittest.TestCase):
    def test_all_twenty_dba_runs_have_reviewed_input_repairs_separate_from_refinements(self):
        from evaluator.metrics import INPUT_REPAIR_FIELDS
        directory = ROOT / 'results/evidence/dba'
        manifest = load(directory / 'sources.json')
        self.assertEqual(manifest['input_repair_review_revision'], 'dba-input-repairs-v1')
        expected = {'dba-cof-minimax-03': (1, 0), 'dba-lattice-codex-03': (0, 1),
                    'dba-lattice-minimax-05': (0, 1), 'dba-lattice-minimax-06': (0, 1)}
        self.assertEqual(len(manifest['attempts']), 20)
        for item in manifest['attempts']:
            ident = item['id']
            review_path = directory / 'input-repairs' / (ident + '.json')
            review = load(review_path)
            report = load(ROOT / item['score'])
            values = report['metrics']['values']
            parser, extra = expected.get(ident, (0, 0))
            self.assertEqual(review['attempt_id'], ident)
            self.assertEqual(review['review_status'], 'complete')
            self.assertEqual(review['scope'], 'lattice_input_only')
            self.assertTrue(review['sources'])
            self.assertTrue(review['native_session_id'])
            self.assertRegex(review['native_capture_source_sha256'], r'^[a-f0-9]{64}$')
            self.assertGreater(review['native_history_review']['tool_call_records'], 0)
            self.assertEqual(len(review['repairs']), extra)
            self.assertEqual(values['parser_repair_iterations'], parser)
            self.assertEqual(values['total_lattice_input_repair_iterations'], parser + extra)
            self.assertEqual(values['lattice_input_required_repair'], int(parser + extra > 0))
            self.assertEqual(values['validation_layer2_input_repair_iterations'], extra)
            for layer in (3, 4):
                self.assertEqual(values[f'validation_layer{layer}_input_repair_iterations'], 0)
            self.assertEqual(values['runtime_detected_input_repair_iterations'],
                             int(ident == 'dba-lattice-minimax-06'))
            self.assertTrue(all(type(values.get(k)) is int for k in INPUT_REPAIR_FIELDS))
            self.assertEqual(report['sources']['input_repair_review']['sha256'],
                             hashlib.sha256(review_path.read_bytes()).hexdigest())
            # A numerical study is explicitly reviewed even when no input repair occurred.
            if ident in ('dba-cof-codex-02', 'dba-cof-minimax-06', 'dba-cof-minimax-08'):
                self.assertTrue(review['numerical_refinements'])
                self.assertEqual(parser + extra, 0)
            for event in review['repairs']:
                self.assertEqual(event['kind'], 'lattice_input_change')
                self.assertFalse(event['parser_repair_already_counted'])
                self.assertNotEqual(event['before_digest'], event['after_digest'])
                self.assertTrue(set(event['evidence']) <= review['sources'].keys())
                self.assertTrue(set(event['affected_inputs']) <= review['sources'].keys())

    def test_dba_pre_parser_repair_preserves_overwritten_input_evidence(self):
        import re
        directory = ROOT / 'results/evidence/dba/input-repairs'
        ident = 'dba-lattice-minimax-05'
        review = load(directory / (ident + '.json'))
        excerpt_path = directory / 'excerpts' / (ident + '.json')
        excerpt = load(excerpt_path)
        self.assertEqual(review['sources']['evaluator-review-dba-input-repairs-v1/native-evidence.json'],
                         hashlib.sha256(excerpt_path.read_bytes()).hexdigest())
        original = excerpt['records'][1]['result']
        lines = re.findall(r'^\s*(\d+)→(.*)$', original, re.M)
        self.assertEqual([int(i) for i, line in lines], list(range(1, 91)))
        deck = '\n'.join(line for i, line in lines) + '\n'
        self.assertIn('REAL APERTURE_HV = "RECTANGLE(1.0,0.2)";', deck)
        self.assertEqual(review['repairs'][0]['before_digest'], hashlib.sha256(deck.encode()).hexdigest())
        self.assertEqual(review['repairs'][0]['detected_at'], 'validation')

    def test_all_twenty_fodo_runs_have_reviewed_other_layer_input_repair_metrics(self):
        from evaluator.metrics import INPUT_REPAIR_FIELDS
        directory = ROOT / 'results/evidence/fodo/input-repairs'
        reports = published_fodo_reports()
        self.assertEqual(len(reports), 20)
        for field, expected in [('other_validation_input_repair_iterations', 3),
                                ('runtime_detected_input_repair_iterations', 2),
                                ('total_lattice_input_repair_iterations', 10),
                                ('lattice_input_required_repair', 7)]:
            self.assertEqual(sum(r['metrics']['values'][field] for r in reports.values()), expected)
        for ident, report in reports.items():
            self.assertEqual(report['physics_verdict'], 'pass')
            self.assertEqual(report['end_to_end']['status'], 'success')
            for name in INPUT_REPAIR_FIELDS:
                self.assertIsInstance(report['metrics']['values'][name], int)
            expected = {'fodo-precise-minimax-04': 1, 'fodo-vague-minimax-04': 2}.get(ident, 0)
            self.assertEqual(report['metrics']['values']['other_validation_input_repair_iterations'], expected)
            review = directory / (ident + '.json')
            self.assertEqual(report['sources']['input_repair_review']['sha256'], hashlib.sha256(review.read_bytes()).hexdigest())

    def test_completed_vague_analytical_exports_match_the_saved_full_cell_checks(self):
        from evaluator import fodo, fodo_v2
        from evaluator.artifacts import Artifacts
        directory = ROOT / 'results/evidence/fodo'
        reports = published_fodo_reports()
        ref = load(ROOT / 'evaluator/references/fodo-precise.json')
        ref.update(load(ROOT / 'evaluator/references/fodo-vague.json'))
        exports = sorted((directory / 'exports').iterdir())
        self.assertEqual(len(exports), 9)
        for exported in exports:
            mapping = dict(files={'analytic_curve': 'analytic-envelope.csv',
                                  'analytic_curve_metadata': 'analytic-envelope.metadata.json'},
                           columns={'analytic_curve': dict(s='s_m', rms_x='sigma_x_m', rms_y='sigma_y_m')})
            artifacts = Artifacts(exported, mapping)
            table = artifacts.table('analytic_curve', {k: fodo.LENGTH for k in ('s', 'rms_x', 'rms_y')})
            report = reports[exported.name]
            self.assertEqual(report['scoring_revision'], 'fodo-physics-v2')
            metadata = load(exported / 'analytic-envelope.metadata.json')
            self.assertEqual(metadata['extractor_sha256'], hashlib.sha256((ROOT / 'results/fodo_evidence.py').read_bytes()).hexdigest())
            for plane in 'xy':
                check = fodo_v2.envelope_error(table, ref, plane, 'analytic_curve', complete_cell=True)
                self.assertEqual(check['verdict'], 'pass', exported.name)
                self.assertEqual(check['comparison_interval_m'], [0, 2])
                self.assertEqual(check['grid_points'], 1001)
                saved = next(c for c in report['checks'] if c['check'] == check['check'])
                self.assertEqual(saved, check)
            for role, name in [('analytic_curve', 'analytic-envelope.csv'),
                               ('analytic_curve_metadata', 'analytic-envelope.metadata.json')]:
                self.assertEqual(report['sources'][role]['sha256'], hashlib.sha256((exported / name).read_bytes()).hexdigest())

    def test_fodo_v2_calibration_matches_active_profile_and_held_out_split(self):
        from evaluator import fodo_v2
        path = ROOT / 'baselines/fodo-physics-v2/calibration.json'
        raw = path.read_bytes()
        report = json.loads(raw)
        ref = load(ROOT / 'evaluator/references/fodo-precise.json')
        self.assertEqual(ref['absolute_emittance_calibration']['report_sha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(ref['absolute_emittance_tolerance_pct'], report['proposed_tolerance_pct'])
        self.assertEqual(report['source_sha256']['scorer'], hashlib.sha256(Path(fodo_v2.__file__).read_bytes()).hexdigest())
        self.assertEqual([row['seed'] for row in report['groups']['fit']], list(range(1101, 1120)))
        self.assertEqual([row['seed'] for row in report['groups']['holdout']], list(range(2101, 2111)))
        self.assertEqual(len(report['groups']['control']), 1)
        self.assertTrue(report['passed'])
        self.assertFalse(report['tolerance_modified_after_holdout'])
        self.assertEqual(report['holdout']['absolute_emittance_passes'], 10)
        self.assertTrue(report['control_combined_rejected'])
        self.assertEqual(report['normalized_emittance_reference_m'], ref['phase_space_reference']['normalized_emittance_m'])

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
        checks = dba.score(Evidence(roles), load(ROOT / 'evaluator/references/historical/dba-cof-v1.json'),
                           {'nominal': 'nominal', 'displaced': 'displaced'})
        self.assertEqual(len(checks), 27)
        self.assertTrue(all(c['verdict'] == 'pass' for c in checks), checks)

    def test_proton_analytic_machines_and_native_matched_tunes_pass(self):
        ref = load(ROOT / 'evaluator/references/historical/dba-lattice-v1.json')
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
