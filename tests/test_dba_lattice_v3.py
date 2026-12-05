"""Canonical DBA maps: independent validation, convention and missing-evidence tests."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from evaluator.cli import score as score_run
from unittest.mock import patch
from evaluator import dba_lattice_v3 as v3, dba_v2, lattice
from tests import test_dba_v2 as fixtures
Evidence = fixtures.Evidence

ROOT = Path(__file__).resolve().parents[1]

def load(path): return json.loads(path.read_text())

class LatticeV3Tests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.DbaV2Tests()
        fixture.setUp()
        self.roles = copy.deepcopy(fixture.lattice_roles)
        self.ref = load(ROOT / 'evaluator/references/historical/dba-lattice-v3.json')

    def result(self):
        return v3.score(Evidence(self.roles), self.ref, None)

    def checks(self): return {c['check']: c for c in self.result()[0]}

    def test_seven_categories_and_frozen_baseline_reference(self):
        v3.validate_reference(self.ref)
        self.assertEqual(len(self.checks()),7)
        self.assertEqual(dba_v2.verdict(self.result()[0]), 'pass')
        self.assertEqual(len(self.checks()['analytical_full_tune_error']['measurements']),6)
        self.assertFalse(any(m['check'].startswith('baseline') for m in self.checks()['lattice_parameter_validity']['measurements']))
        # No baseline parameter-based tune recomputation (dispersion is separate).
        calls=[]
        original=lattice.cell_optics
        def record(*args): calls.append(args); return original(*args)
        with patch('evaluator.dba_lattice_v3.lattice.cell_optics', side_effect=record): self.result()
        self.assertEqual(calls.count((1.,2.84)),1) # dispersion diagnostic only

    def test_baseline_parameter_consistency_is_diagnostic_only(self):
        self.roles['baseline']['parameters']['drift_length_m']=1.02
        checks,diagnostics=self.result()
        self.assertEqual(dba_v2.verdict(checks),'pass')
        consistency=next(c for c in diagnostics if c['check']=='baseline_parameter_consistency')
        self.assertFalse(consistency['consistent'])
        self.assertEqual(consistency['observed'],0)
        del self.roles['baseline']['parameters']
        self.assertEqual(dba_v2.verdict(self.result()[0]),'pass')
        self.roles['baseline']['full_tunes'][0]+=.01
        self.assertEqual(self.checks()['analytical_full_tune_error']['verdict'],'fail')

    def test_full_six_dimensional_map_detects_symplectic_wrong_longitudinal_shear(self):
        self.roles['matched']['one_turn_map'][4][5] += 1e-5
        checks=self.checks()
        self.assertEqual(checks['symplecticity_residual']['verdict'],'pass')
        self.assertEqual(checks['analytical_one_turn_matrix_error']['verdict'],'fail')
        self.assertEqual(checks['analytical_one_turn_matrix_error']['measurements'][1]['peak_entry_zero_based'],[4,5])

    def test_matched_reference_tracks_admissible_parameters_not_optimum(self):
        p=self.roles['matched']['parameters'];p['drift_length_m']+=1e-5
        length,g=p.values()
        self.roles['matched']['full_tunes'],self.roles['matched']['entrance_periodic_dispersion']=lattice.cell_optics(length,g)
        self.roles['matched']['one_turn_map']=v3.reference_map(length,g,self.ref['gamma0'])
        self.assertEqual(dba_v2.verdict(self.result()[0]),'pass')
        # Baseline must still use the prescribed reference, not its reported parameters.
        self.roles['baseline']['parameters']=copy.deepcopy(p)
        self.roles['baseline']['one_turn_map']=copy.deepcopy(self.roles['matched']['one_turn_map'])
        self.assertEqual(self.checks()['analytical_one_turn_matrix_error']['verdict'],'fail')

    def test_dimensionless_scaling_all_three_canonical_pairs(self):
        m=[[float(i==j) for j in range(6)] for i in range(6)]
        m[0][1]=2.;m[1][0]=3.;m[4][5]=4.
        transformed=v3.dimensionless_map(m,2.)
        self.assertEqual(transformed[0][1],1.)
        self.assertEqual(transformed[1][0],6.)
        self.assertEqual(transformed[4][5],2.)

    def test_missing_malformed_or_wrong_frame_map_preserves_other_evidence(self):
        for value in (None,[[1.]],[[float('nan')]*6]*6):
            self.roles['matched']['one_turn_map']=value
            self.assertEqual(self.checks()['analytical_one_turn_matrix_error']['verdict'],'unscorable')
            self.assertEqual(self.checks()['opalx_full_tune_error']['verdict'],'pass')
        self.setUp()
        self.roles['matched']['canonical_coordinates']=['wrong']*6
        self.assertEqual(self.checks()['analytical_one_turn_matrix_error']['verdict'],'unscorable')

    def test_diagnostics_never_override_known_failure_or_missing_evidence(self):
        self.roles['matched']['entrance_periodic_dispersion']=[1e6,0.]
        self.assertEqual(dba_v2.verdict(self.result()[0]),'pass')
        self.roles['matched'].pop('one_turn_map')
        self.assertEqual(dba_v2.verdict(self.result()[0]),'unscorable')
        self.roles['cof']['converged']=False
        self.assertEqual(dba_v2.verdict(self.result()[0]),'fail')

    def test_retained_acceptance_checks(self):
        for category, mutate in [
            ('lattice_parameter_validity', lambda: self.roles['matched']['parameters'].update(drift_length_m=1.2)),
            ('geometric_closure', lambda: self.roles['baseline']['geometry'].update(position_closure_m=1e-6)),
            ('symplecticity_residual', lambda: self.roles['matched']['one_turn_map'][0].__setitem__(0,2.)),
            ('analytical_full_tune_error', lambda: self.roles['matched']['full_tunes'].__setitem__(0,1.8)),
            ('cof_validity', lambda: self.roles['cof'].update(stability='UNSTABLE')),
            ('opalx_full_tune_error', lambda: self.roles['cof'].update(opalx_full_tunes=[.8,.7]))]:
            with self.subTest(category=category):
                self.setUp();mutate()
                self.assertEqual(self.checks()[category]['verdict'],'fail')

    def test_matrix_tolerance_is_inclusive_and_all_entries_are_compared(self):
        identity=[[float(i==j) for j in range(6)] for i in range(6)]
        changed=copy.deepcopy(identity);changed[0][2]=self.ref['matrix_tolerance']
        error,entry=v3.matrix_error({'one_turn_map':changed},identity,1.)
        self.assertEqual(entry,[0,2])
        self.assertEqual(dba_v2.threshold('matrix','matched',error,self.ref['matrix_tolerance'])['verdict'],'pass')
        changed[0][2]*=1.01
        error,_=v3.matrix_error({'one_turn_map':changed},identity,1.)
        self.assertEqual(dba_v2.threshold('matrix','matched',error,self.ref['matrix_tolerance'])['verdict'],'fail')

    def test_cli_routes_new_and_historical_profiles_and_preserves_fail_precedence(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);files={}
            self.roles['matched']['one_turn_map'][4][5]+=1e-5
            self.roles['baseline']['geometry'].pop('tangent_closure_norm')
            for role,data in self.roles.items():
                path=root/(role+'.json');path.write_text(json.dumps(data));files[role]=path.name
            mapping=root/'artifacts.json';mapping.write_text(json.dumps(dict(benchmark='dba-lattice',files=files)))
            current=score_run(root,mapping,reference_path=ROOT/'evaluator/references/historical/dba-lattice-v3.json')
            self.assertEqual(current['scoring_revision'],v3.REVISION)
            self.assertEqual(current['physics_verdict'],'fail')
            historical=score_run(root,mapping,reference_path=ROOT/'evaluator/references/historical/dba-lattice-v2.json')
            self.assertEqual(historical['scoring_revision'],'dba-lattice-physics-v2')
            self.assertEqual(historical['physics_verdict'],'unscorable')

    def test_all_ten_retained_lattice_reports_are_rescored(self):
        manifest=load(ROOT/'results/evidence/dba-lattice-v3/sources.json')
        comparison=load(ROOT/'results/evidence/dba-lattice-v3/comparison.json')
        self.assertEqual(len(manifest['attempts']),10)
        self.assertEqual(comparison['changed_verdicts'],[])
        for item in manifest['attempts']:
            report=load(ROOT/item['score'])
            self.assertEqual(report['scoring_revision'],'dba-lattice-physics-v4')
            self.assertEqual(report['physics_verdict'],'pass')
            self.assertEqual(report['physics_history'][1]['sha256'],item['previous_score_sha256'])
            matrix=next(c for c in report['checks'] if c['check']=='analytical_one_turn_matrix_error')
            self.assertEqual(len(matrix['measurements']),2)
            self.assertTrue(matrix['complete_evidence'])

    def test_independent_calibration_is_source_bound(self):
        report=load(ROOT/'baselines/dba-lattice-physics-v3/calibration.json')
        self.assertTrue(report['supported']);self.assertFalse(report['benchmark_runs_used'])
        self.assertEqual(self.ref['matrix_validation']['sha256'],hashlib.sha256((ROOT/'baselines/dba-lattice-physics-v3/calibration.json').read_bytes()).hexdigest())
        self.assertEqual(len(report['parameter_sweep']),25)
        self.assertLess(report['numerical_max_error'],1e-11)
        self.assertLess(report['physical_constant_sensitivity_max'],self.ref['matrix_tolerance'])
        for name,sha in report['source_sha256'].items():self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),sha)
        self.assertEqual(report['reference_map_implementation_sha256'],hashlib.sha256(Path(v3.__file__).read_bytes()).hexdigest())

if __name__=='__main__': unittest.main()
