"""Reported matched tunes do not determine physics; independent/native tunes do."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from evaluator import dba_lattice_v3 as v3, dba_lattice_v4 as v4, dba_v2
from evaluator.cli import score
from tests import test_dba_lattice_v3 as fixtures

ROOT=Path(__file__).resolve().parents[1]

def load(path): return json.loads(path.read_text())

class LatticeV4Tests(unittest.TestCase):
    def setUp(self):
        old=fixtures.LatticeV3Tests();old.setUp()
        self.roles=copy.deepcopy(old.roles)
        self.ref=load(ROOT/'evaluator/references/dba-lattice.json')

    def result(self): return v4.score(fixtures.Evidence(self.roles),self.ref,None)
    def check(self,name): return next(c for c in self.result()[0] if c['check']==name)
    def diagnostic(self): return next(c for c in self.result()[1] if c['check']=='matched_reported_full_tune_error')

    def test_primary_tune_membership_and_tolerance(self):
        v4.validate_reference(self.ref)
        check=self.check('analytical_full_tune_error')
        self.assertEqual([m['check'] for m in check['measurements']],
            ['baseline_reported_x','baseline_reported_y','matched_independent_x','matched_independent_y'])
        self.assertTrue(all(m['tolerance']==1e-3 for m in check['measurements']))
        self.assertEqual(len(self.result()[0]),7)
        diagnostic=self.diagnostic()
        self.assertEqual(len(diagnostic['measurements']),2)
        self.assertFalse(diagnostic['contributes_to_physics_success'])
        self.assertTrue(all(m['tolerance']==1e-3 for m in diagnostic['measurements']))

    def test_wrong_or_missing_reported_matched_tunes_are_only_diagnostic(self):
        self.roles['matched']['full_tunes']=[1.8,.7]
        self.assertEqual(dba_v2.verdict(self.result()[0]),'pass')
        diag=self.diagnostic()
        self.assertTrue(all(m['verdict']=='fail' for m in diag['measurements']))
        self.assertAlmostEqual(diag['measurements'][0]['observed'],1.)
        self.assertAlmostEqual(diag['measurements'][1]['observed'],-1.)
        self.roles['matched'].pop('full_tunes')
        self.assertEqual(dba_v2.verdict(self.result()[0]),'pass')
        self.assertFalse(self.diagnostic()['complete_evidence'])
        self.assertTrue(all(m['verdict']=='unscorable' for m in self.diagnostic()['measurements']))

    def test_baseline_independent_matched_and_native_checks_still_reject_wrong_tunes(self):
        self.roles['baseline']['full_tunes'][0]+=.01
        self.assertEqual(self.check('analytical_full_tune_error')['verdict'],'fail')
        self.setUp();self.roles['matched']['parameters']['drift_length_m']=1.10
        self.assertEqual(self.check('analytical_full_tune_error')['verdict'],'fail')
        self.setUp();self.roles['cof']['opalx_full_tunes']=[.8,.7]
        self.assertEqual(self.check('opalx_full_tune_error')['verdict'],'fail')

    def test_reported_target_tunes_cannot_replace_missing_optimized_parameters(self):
        self.roles['matched'].pop('parameters')
        self.roles['matched']['full_tunes']=[.8,1.7]
        self.assertEqual(self.check('analytical_full_tune_error')['verdict'],'unscorable')
        self.assertEqual(self.check('opalx_full_tune_error')['verdict'],'pass')

    def test_other_primary_checks_and_existing_diagnostics_are_identical_to_v3(self):
        previous_checks,previous_diagnostics=v3.score(fixtures.Evidence(self.roles),self.ref,None)
        checks,diagnostics=self.result()
        self.assertEqual([c for c in checks if c['check']!='analytical_full_tune_error'],
                         [c for c in previous_checks if c['check']!='analytical_full_tune_error'])
        self.assertEqual(diagnostics[:-1],previous_diagnostics)

    def test_cli_preserves_historical_v3_and_routes_v4(self):
        self.roles['matched']['full_tunes']=[1.8,.7]
        with tempfile.TemporaryDirectory() as scratch:
            root=Path(scratch);files={}
            for role,data in self.roles.items():
                p=root/(role+'.json');p.write_text(json.dumps(data));files[role]=p.name
            mapping=root/'mapping.json';mapping.write_text(json.dumps(dict(benchmark='dba-lattice',files=files)))
            current=score(root,mapping)
            historical=score(root,mapping,reference_path=ROOT/'evaluator/references/historical/dba-lattice-v3.json')
            self.assertEqual(current['scoring_revision'],v4.REVISION)
            self.assertEqual(current['physics_verdict'],'pass')
            self.assertEqual(historical['scoring_revision'],v3.REVISION)
            self.assertEqual(historical['physics_verdict'],'fail')

    def test_all_ten_current_reports_and_history(self):
        manifest=load(ROOT/'results/evidence/dba-lattice-v4/sources.json')
        comparison=load(ROOT/'results/evidence/dba-lattice-v4/comparison.json')
        self.assertEqual(len(manifest['attempts']),10)
        self.assertEqual(comparison['changed_verdicts'],[])
        for item in manifest['attempts']:
            report=load(ROOT/item['score'])
            self.assertEqual(report['scoring_revision'],v4.REVISION)
            self.assertEqual(report['previous_physics_score']['sha256'],item['previous_score_sha256'])
            self.assertEqual(report['physics_verdict'],'pass')
            self.assertEqual(len(next(c for c in report['checks'] if c['check']=='analytical_full_tune_error')['measurements']),4)

if __name__=='__main__': unittest.main()
