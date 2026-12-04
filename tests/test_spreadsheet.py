"""Excel overview preserves the one-row sample, numeric missingness and literal text."""

import importlib.util
from pathlib import Path
import tempfile
import unittest

HAS_EXCEL = all(importlib.util.find_spec(p) for p in ('pandas', 'openpyxl'))
if HAS_EXCEL:
    import pandas as pd
    from openpyxl import load_workbook
    from results.spreadsheet import write_workbook


@unittest.skipUnless(HAS_EXCEL, 'Excel tests need optional results/requirements.txt dependencies')
class SpreadsheetTests(unittest.TestCase):
    def test_excel_roundtrip_keeps_ids_zeros_missing_metrics_and_formula_like_text(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'overview.xlsx'
            runs = pd.DataFrame([dict(attempt_id='0001', runner='codex', benchmark='fodo', model='model',
                                      physics_verdict='pass', end_to_end_status='success',
                                      parser_repair_iterations=0, output_tokens=None, comment='=1+1',
                                      envelope_rms_error_x_pct=.000000001)])
            checks = pd.DataFrame([dict(check='envelope', observed=0, unit='%', verdict='pass')])
            measurements = pd.DataFrame([dict(category='opalx_full_tune_error', check='y', observed=-.0001)])
            write_workbook(dict(runs=runs, checks=checks, physics_measurements=measurements,
                                input_repairs=pd.DataFrame(columns=['attempt_id'])), path)
            book = load_workbook(path, data_only=False)
            sheet = book['Overview']
            self.assertEqual(sheet.max_row, 2)
            self.assertEqual(sheet.freeze_panes, 'E2')
            columns = {cell.value: cell.column for cell in sheet[1]}
            value = lambda name: sheet.cell(2, columns[name])
            self.assertEqual(value('attempt_id').value, '0001')
            self.assertEqual(value('attempt_id').data_type, 's')
            self.assertEqual(value('parser_repair_iterations').value, 0)
            self.assertIsNone(value('output_tokens').value)
            self.assertEqual(value('comment').value, '=1+1')
            self.assertEqual(value('comment').data_type, 's')
            self.assertAlmostEqual(value('envelope_rms_error_x_pct').value, 1e-9)
            self.assertIn('E+', value('envelope_rms_error_x_pct').number_format)
            self.assertIn('BenchmarkRuns', sheet.tables)
            self.assertIn('Physics checks', book.sheetnames)
            self.assertEqual(book['Physics measurements'].cell(2, 3).value, -.0001)
            self.assertIn('Notes', book.sheetnames)


if __name__ == '__main__':
    unittest.main()
