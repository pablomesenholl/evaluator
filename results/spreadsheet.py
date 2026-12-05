"""Readable Excel presentation of the existing run dataframe and audit details."""

import json

import pandas as pd

CORE_COLUMNS = ["attempt_id", "runner", "benchmark", "model", "physics_verdict", "end_to_end_status",
                "end_to_end_reason", "runner_status", "wall_seconds", "launcher_wall_seconds",
                "identified_simulations", "mapped_simulations", "opalx_job_seconds_sum",
                "opalx_timed_subtotal_seconds", "parser_attempts", "parser_unsuccessful", "parser_repair_iterations",
                "validation_layer2_input_repair_iterations", "validation_layer3_input_repair_iterations",
                "validation_layer4_input_repair_iterations", "other_validation_input_repair_iterations",
                "other_validation_repaired_inputs",
                "runtime_detected_input_repair_iterations", "total_lattice_input_repair_iterations",
                "lattice_input_required_repair", "input_tokens", "cached_tokens", "output_tokens",
                "reasoning_tokens", "usage_incomplete", "input_tokens_uncached", "input_tokens_with_cache_read",
                "final_statistics_s_m", "tracking_distance_error_m", "tracking_coverage_verdict",
                "envelope_rms_error_x_pct", "envelope_rms_error_y_pct",
                "absolute_normalized_emittance_error_x_pct", "absolute_normalized_emittance_error_y_pct",
                "agent_analytic_envelope_rms_error_x_pct", "agent_analytic_envelope_rms_error_y_pct"]

NOTES = [
    ("Overview", "One row per scored attempt (40 retained runs). This is the runs dataframe, with columns reordered for reading; filter runner and benchmark in the header. Source metadata and per-check reference/unit/tolerance columns are grouped and hidden initially; expand the + controls to see all columns."),
    ("Physics checks", "Every primary check also appears in Overview as physics__CHECK__observed/reference/unit/tolerance/verdict. This sheet provides the full detailed evidence and supplemental checks."),
    ("DBA categories", "DBA COF v2 has six primary categories; DBA lattice v4 has seven, including the canonical matrix error. Physics measurements contains the per-plane, per-seed and per-lattice details. Lattice dispersion, baseline parameter consistency and reported matched tunes are diagnostic only. Numerical category maxima use available evidence; an incomplete category never passes."),
    ("Blank cells", "Missing, unavailable or inapplicable values remain blank; they are not zero. All 40 retained runs have completed lattice-input repair reviews, including reviewed zeros."),
    ("Input repairs", "Layers 2/3/4 are structural-semantic / specification / physical-consistency checks. Only confirmed lattice-input changes are counted; analysis, report, shell and checker repairs are excluded."),
    ("No double counting", "Other-validation counts exclude native parser repairs. Total = parser repairs + other-validation repairs. Runtime-detected input repairs are a subset of other-validation repairs, not an extra summand."),
    ("Reviewed zero", "All 40 FODO and DBA runs have reviewed counts, including explicit zeros. The review is of preserved evidence, not proof about unrecorded actions. Refinements such as timestep studies or diagnostic additions are excluded."),
    ("Simulation count", "identified_simulations counts distinct execution jobs, including failed jobs. mapped_simulations counts jobs with usable timers; it does not count all jobs. Parse-only jobs are excluded."),
    ("Timing", "Times are seconds. wall_seconds is native runner timing; launcher_wall_seconds is separate. OPALX partial subtotals and complete sums remain distinct."),
    ("Tokens", "Native definitions and partial-usage flags are retained. MiniMax input excludes cache reads; Codex input includes them. Use aligned uncached/cache-inclusive columns carefully; missing usage_incomplete is not proof of complete usage."),
    ("Relative physics errors", "Values with unit % are already percentages: 3 means 3%, not 300%. They are not Excel fraction-style percentages. Check verdict and coverage before comparing errors."),
    ("Reviews", "scoring_review contains the per-run review. Current verdict columns and completion_review record the scoring and any human completion decision."),
    ("Reproducibility", "Source/report/mapping hashes and paths remain in Overview. The original scores and artifacts are not changed by spreadsheet export. Generated workbooks are replaced by collect.py --excel."),
]


def excel_value(value):
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False)
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        value = value.item()
    return value


def write_workbook(tables, path):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.worksheet.table import Table, TableStyleInfo
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise ValueError("Excel export needs openpyxl; install results/requirements.txt in the analysis environment") from exc

    workbook = Workbook()
    workbook.remove(workbook.active)

    def sheet(title, frame, table_name):
        ws = workbook.create_sheet(title)
        headers = list(frame.columns)
        ws.append(headers)
        verdicts = {"pass": "E2F0D9", "success": "E2F0D9", "fail": "FCE4D6", "failed": "FCE4D6",
                    "unknown": "FFF2CC", "unscorable": "FFF2CC"}
        for values in frame.itertuples(index=False, name=None):
            ws.append([excel_value(value) for value in values])
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, str):
                    if len(cell.value) > 32767:
                        raise ValueError(f"{title}/{cell.coordinate}: text exceeds Excel cell limit; use the CSV for lossless export")
                    cell.data_type = "s"  # Treat reviewed/agent text literally, never as an Excel formula.
                    if cell.value in verdicts:
                        cell.fill = PatternFill("solid", fgColor=verdicts[cell.value])
                elif isinstance(cell.value, float) and cell.value != 0 and abs(cell.value) < .0001:
                    cell.number_format = "0.000000E+00"
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="243A4C")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[1].height = 65
        ws.freeze_panes = "E2" if title == "Overview" else "B2"
        for i, name in enumerate(headers, 1):
            width = 24 if title == "Overview" else 22
            if name in ("attempt_id", "benchmark", "model"):
                width = 32
            ws.column_dimensions[get_column_letter(i)].width = width
        if headers and len(frame):
            table = Table(displayName=table_name, ref=f"A1:{get_column_letter(len(headers))}{len(frame)+1}")
            table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
            ws.add_table(table)
        return ws

    runs = tables["runs"].sort_values(["runner", "benchmark", "attempt_id"], kind="stable")
    first = [name for name in CORE_COLUMNS if name in runs]
    primary = [name for name in runs if name.startswith("physics__")]
    remaining = [name for name in runs if name not in first and name not in primary]
    overview = sheet("Overview", runs[first + primary + remaining], "BenchmarkRuns")
    visible = set(first) | {name for name in primary if name.endswith("__observed") and name.count("__") == 2}
    hidden_start = None
    headers = first + primary + remaining
    for i in range(1, len(headers) + 2):
        hidden = i <= len(headers) and headers[i-1] not in visible
        if hidden and hidden_start is None:
            hidden_start = i
        if not hidden and hidden_start is not None:
            overview.column_dimensions.group(get_column_letter(hidden_start), get_column_letter(i-1), hidden=True)
            hidden_start = None
    overview.sheet_properties.outlinePr.summaryRight = False
    sheet("Physics checks", tables["checks"], "PhysicsChecks")
    if "physics_measurements" in tables:
        sheet("Physics measurements", tables["physics_measurements"], "PhysicsMeasurements")
    if "input_repairs" in tables:
        sheet("Input repair events", tables["input_repairs"], "InputRepairEvents")
    notes = workbook.create_sheet("Notes")
    for row in NOTES:
        notes.append(row)
    notes.column_dimensions["A"].width = 26
    notes.column_dimensions["B"].width = 110
    for row in notes:
        row[0].font = Font(bold=True)
        row[1].alignment = Alignment(wrap_text=True, vertical="top")
        notes.row_dimensions[row[0].row].height = 50
    workbook.save(path)
