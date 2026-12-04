"""Reviewed input repairs are separate from parser, checker and reporting repairs."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from evaluator.artifacts import Artifacts
from evaluator.metrics import collect, INPUT_REPAIR_FIELDS


class InputRepairTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'validation.md').write_text('Confirmed layer-2 input correction.')
        (self.root / 'cell.in').write_text('CORR=corrected;')
        self.review = dict(schema_version=1, attempt_id='attempt', run_id=self.root.name,
                           scope='lattice_input_only', review_status='complete', repairs=[],
                           sources={name: hashlib.sha256((self.root / name).read_bytes()).hexdigest()
                                    for name in ('validation.md', 'cell.in')})
        self.mapping = dict(files={'input_repair_review': 'review.json'}, parser_chains=[])

    def result(self):
        (self.root / 'review.json').write_text(json.dumps(self.review))
        return collect(Artifacts(self.root, self.mapping), self.mapping, None, None, ident='attempt')

    def event(self, ident='corr'):
        return dict(id=ident, layer=2, kind='lattice_input_change', detected_at='validation',
                    parser_repair_already_counted=False, input_lineage='main',
                    before_digest='a'*64, after_digest='b'*64,
                    evidence=['validation.md'], affected_inputs=['cell.in'])

    def test_reviewed_zero_is_distinct_from_absent_or_incomplete_review(self):
        self.assertTrue(all(self.result()['values'][name] == 0 for name in INPUT_REPAIR_FIELDS))
        absent = dict(files={}, parser_chains=[])
        result = collect(Artifacts(self.root, absent), absent, None, None)
        self.assertNotIn('other_validation_input_repair_iterations', result['values'])
        self.review['review_status'] = 'incomplete'
        result = self.result()
        self.assertTrue(all(result['values'][name] is None for name in INPUT_REPAIR_FIELDS))
        self.assertTrue(any('input_repair_review' in d for d in result['diagnostics']))

    def test_layers_iterations_inputs_and_runtime_subset(self):
        self.review['repairs'] = [self.event('one'), dict(self.event('two'), detected_at='runtime'),
                                  dict(self.event('three'), layer=3), dict(self.event('four'), layer=4)]
        result = self.result()['values']
        self.assertEqual(result['validation_layer2_input_repair_iterations'], 2)
        self.assertEqual(result['validation_layer3_input_repair_iterations'], 1)
        self.assertEqual(result['validation_layer4_input_repair_iterations'], 1)
        self.assertEqual(result['runtime_detected_input_repair_iterations'], 1)
        self.assertEqual(result['other_validation_repaired_inputs'], 1)
        self.assertEqual(result['total_lattice_input_repair_iterations'], 4)
        self.assertEqual(result['lattice_input_required_repair'], 1)

    def test_no_double_counting_or_non_input_repairs(self):
        for changes in ({'layer': 1}, {'parser_repair_already_counted': True},
                        {'kind': 'analysis_script_repair'}, {'kind': 'validation_checker_repair'},
                        {'before_digest': 'b'*64}):
            self.review['repairs'] = [dict(self.event(), **changes)]
            self.assertIsNone(self.result()['values']['other_validation_input_repair_iterations'])
        self.review['repairs'] = [self.event(), self.event()]
        self.assertIsNone(self.result()['values']['other_validation_input_repair_iterations'])

    def test_changed_evidence_or_wrong_attempt_is_not_a_valid_review(self):
        (self.root / 'cell.in').write_text('changed')
        self.assertIsNone(self.result()['values']['total_lattice_input_repair_iterations'])
        self.review['attempt_id'] = 'other'
        self.assertIsNone(self.result()['values']['other_validation_input_repair_iterations'])


if __name__ == '__main__':
    unittest.main()
