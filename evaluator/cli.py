"""Command-line entry point for offline analysis scoring."""

import argparse
import csv
import json
import shlex
import sys
import sqlite3
from pathlib import Path

from . import __version__, capture, cohort, dba, dba_v2, fodo, fodo_v2, lattice, turns, vague, mapping as automap, metrics, register
from . import dba_lattice_v3
from . import dba_lattice_v4
from .artifacts import Artifacts, digest, json_object
from .checks import unavailable

DEFAULT_REFERENCE = Path(__file__).parent / "references" / "fodo-precise.json"
HISTORICAL_REFERENCE = DEFAULT_REFERENCE.parent / "historical" / "fodo-precise-v1.json"
FIGURES = ("envelope_figure", "emittance_figure", "distribution_figure")
INPUT_ERRORS = (KeyError, ValueError, OSError, TypeError, OverflowError, csv.Error, RecursionError, sqlite3.Error)


def read_config(path):
    data = path.read_bytes()
    try:
        return json_object(data), digest(data)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def fodo_checks(artifacts, reference, primary):
    if primary not in ("statistics", "snapshots"):
        raise ValueError("emittance_source must be statistics or snapshots")
    checks = []
    try:
        table = artifacts.table("statistics", fodo.STATISTICS)
        checks.append(fodo.compare("end_of_tracking", "statistics", table["s"][-1],
                                   reference["cell_length_m"], "m", reference["end_window_m"]))
        checks.extend(fodo.envelope(table, reference))
    except INPUT_ERRORS as exc:
        checks.append(unavailable("envelope", "statistics", exc))

    def drift(role):
        fields = fodo.STAT_EMITTANCE if role == "statistics" else fodo.SNAPSHOTS
        try:
            return fodo.emittance(artifacts.table(role, fields), reference, role)
        except INPUT_ERRORS as exc:
            return [unavailable("emittance", role, exc)]

    checks.extend(drift(primary))
    supplemental = drift("snapshots") if primary == "statistics" and artifacts.has("snapshots") else []
    return checks, supplemental


def score(run, mapping_path, reference_path=None, telemetry=None, session=None, registration=None,
          *, completion_policy=cohort.LEGACY_COMPLETION_POLICY):
    """Score artifacts; the Python default preserves frozen historical replays.

    CLI scoring and current review scripts select COMPLETION_POLICY explicitly.
    """
    mapping, mapping_hash = read_config(mapping_path)
    if "run_id" in mapping and mapping["run_id"] != run.resolve().name:
        raise ValueError(f"artifact mapping belongs to {mapping['run_id']!r}, selected run is {run.resolve().name!r}")
    profiles = {"fodo-no-spacecharge-precise": DEFAULT_REFERENCE,
                automap.VAGUE: DEFAULT_REFERENCE.with_name("fodo-vague.json"),
                "dba-lattice": DEFAULT_REFERENCE.with_name("dba-lattice.json"),
                "dba-cof": DEFAULT_REFERENCE.with_name("dba-cof.json")}
    if registration:
        for key, value in {"attempt_id": registration["id"], "benchmark": registration["benchmark"],
                           **register.metadata(registration)}.items():
            if key == "runner" and str(mapping.get(key)).casefold() == value.casefold():
                mapping[key] = value
            if key in mapping and mapping[key] != value:
                raise ValueError(f"registration and artifact mapping disagree on {key}")
            mapping[key] = value
    requested = mapping.get("benchmark")
    if requested is not None and requested not in profiles:
        raise ValueError(f"unknown benchmark {requested!r}")
    reference, reference_hash = read_config(reference_path or profiles[requested or "fodo-no-spacecharge-precise"])
    benchmark = reference.get("benchmark")
    if benchmark not in profiles or (requested and requested != benchmark):
        raise ValueError("benchmark and reference are incompatible")
    if benchmark == automap.VAGUE:
        shared_path = DEFAULT_REFERENCE if reference.get("scoring_revision") == fodo_v2.REVISION else HISTORICAL_REFERENCE
        shared, shared_hash = read_config(shared_path)
        if reference.get("shared_optics_sha256") != shared_hash:
            raise ValueError("vague FODO profile requires the specified independent envelope reference")
        reference = {**shared, **reference}
    workflow = mapping.get("workflow_status")
    if workflow not in (None, "completed", "failed", "cancelled"):
        raise ValueError("workflow_status must be completed, failed or cancelled")
    ident = mapping.get("attempt_id", run.resolve().name)
    if not isinstance(ident, str) or not ident.strip():
        raise ValueError("attempt_id must be a nonempty string")
    if session is not None and not telemetry:
        raise ValueError("--telemetry-session requires --telemetry")
    provenance = {}
    for key in ("session_id", "runner", "agent_revision", "model", "prompt_sha256", "registered_at"):
        if key in mapping:
            if not isinstance(mapping[key], str):
                raise ValueError(f"{key} must be a string in the artifact mapping")
            provenance[key] = mapping[key]
    bound_path = mapping_path.with_suffix(".binding.json")
    if bound_path.is_file():
        binding = turns.read_binding(bound_path)
        if binding["run_id"] != run.resolve().name or binding["attempt_id"] != ident:
            raise ValueError("binding and selected run or attempt disagree")
        metrics.verify_capture(binding, ident, provenance)
        if session or (telemetry and read_config(telemetry)[0] != binding):
            raise ValueError("supplied telemetry conflicts with frozen binding")
        telemetry = bound_path
        provenance.setdefault("runner", binding["runner"])
        provenance["session_id"] = binding["session_id"]
    artifacts = Artifacts(run, mapping)
    if registration and registration.get("prompt_sha256") and artifacts.has("run_prompt"):
        if digest(artifacts.read("run_prompt")) != registration["prompt_sha256"]:
            raise ValueError("archived run prompt differs from registered prompt")
    supplemental = []
    diagnostics = []
    if benchmark == "dba-lattice" and reference.get("scoring_revision") == dba_lattice_v4.REVISION:
        dba_lattice_v4.validate_reference(reference)
        checks, diagnostics = dba_lattice_v4.score(artifacts, reference, mapping.get("cof_simulation"))
        figures = ()
    elif benchmark == "dba-lattice" and reference.get("scoring_revision") == dba_lattice_v3.REVISION:
        dba_lattice_v3.validate_reference(reference)
        checks, diagnostics = dba_lattice_v3.score(artifacts, reference, mapping.get("cof_simulation"))
        figures = ()
    elif benchmark in dba_v2.REVISIONS and reference.get("scoring_revision") == dba_v2.REVISIONS[benchmark]:
        dba_v2.validate_reference(reference)
        if benchmark == "dba-cof":
            checks, diagnostics = dba_v2.score_cof(artifacts, reference, mapping.get("dba_cases"))
        else:
            checks, diagnostics = dba_v2.score_lattice(artifacts, reference, mapping.get("cof_simulation"))
        figures = ()
    elif benchmark == "dba-cof":
        dba.validate_reference(reference)
        checks = dba.score(artifacts, reference, mapping.get("dba_cases"))
        figures = ()
    elif benchmark == "dba-lattice":
        lattice.validate_reference(reference)
        checks = lattice.score(artifacts, reference, mapping.get("cof_simulation"))
        figures = ()
    else:
        figures = FIGURES if benchmark == automap.BENCHMARK else ()
        if reference.get("scoring_revision") == fodo_v2.REVISION:
            checks, supplemental, diagnostics = fodo_v2.score(artifacts, reference, mapping.get("emittance_source", "statistics"))
        else:
            fodo.validate_reference(reference)
            legacy_source = "snapshots" if artifacts.has("snapshots") else "statistics"
            checks, supplemental = fodo_checks(artifacts, reference, mapping.get("emittance_source", legacy_source))
            diagnostics = fodo.phase_space_diagnostics(artifacts, reference, checks)
            if benchmark == automap.VAGUE:
                for calculate in (vague.matching, vague.analytic_curve):
                    try:
                        checks.extend(calculate(artifacts, reference))
                    except INPUT_ERRORS + (KeyError, IndexError) as exc:
                        checks.append(unavailable(calculate.__name__, calculate.__name__, exc))
    delivery = {}
    for role in ("manifest", *figures, "study_record", "final_report"):
        if not artifacts.has(role):
            delivery[role] = {"status": "unmapped"}
            continue
        try:
            data = artifacts.read(role)
            if role == "final_report" and not data.startswith(b"%PDF-"):
                raise ValueError("expected a PDF report")
            delivery[role] = {"status": "present"}
            if role == "manifest":
                obj = json_object(data)
                content = obj if "status" in obj else obj.get("data")
                if isinstance(content, dict) and isinstance(content.get("status"), str):
                    delivery[role]["reported_analysis_status"] = content.get("status")
        except INPUT_ERRORS as exc:
            delivery[role] = {"status": "unavailable", "diagnostic": str(exc)}

    verdicts = {item["verdict"] for item in checks}
    revised = reference.get("scoring_revision") in (fodo_v2.REVISION, dba_lattice_v3.REVISION, dba_lattice_v4.REVISION, *dba_v2.REVISIONS.values())
    order = ("fail", "unscorable", "pass") if revised else ("unscorable", "fail", "pass")
    verdict = next(v for v in order if v in verdicts)
    measurements = metrics.collect(artifacts, mapping, telemetry, session, ident=ident, provenance=provenance)
    if registration and registration.get("turn_claim"):
        if register.turn_claim(artifacts.sources.get("runner_record", {})) != registration["turn_claim"]:
            raise ValueError("score requires telemetry for the registered turns")
    end_to_end = cohort.outcome(checks, delivery, workflow, measurements["runner_status"],
                                completion_policy=completion_policy)
    report = dict(schema_version=2, attempt_id=ident, end_to_end=end_to_end,
                metrics=measurements, evaluator_version=__version__, run=run.resolve().name,
                benchmark=reference["benchmark"], reference_status=reference.get("status", "unspecified"),
                reference_sha256=reference_hash, mapping_sha256=mapping_hash,
                declared_run_provenance=provenance,
                physics_verdict=verdict, physics_diagnostics=diagnostics, checks=checks, supplemental_checks=supplemental, delivery=delivery, sources=artifacts.sources)
    if benchmark.startswith("fodo-"):
        report["scoring_revision"] = reference.get("scoring_revision", "fodo-physics-v1")
    elif revised:
        report["scoring_revision"] = reference["scoring_revision"]
    if completion_policy != cohort.LEGACY_COMPLETION_POLICY:
        report["completion_policy"] = completion_policy
    return report


def display(report):
    print(f"{report['physics_verdict'].upper()}  {report.get('run', '')}")
    if "diagnostic" in report:
        print(report["diagnostic"])
        return
    print(f"Benchmark {report['benchmark']} ({report['reference_status']} reference)")
    for item in report["checks"] + report["supplemental_checks"]:
        if item.get("diagnostic"):
            detail = item["diagnostic"]
        elif item.get("observed") is None:
            detail = "; ".join(m.get("diagnostic", "missing evidence") for m in item.get("measurements", [])
                               if m["verdict"] == "unscorable") or "missing numerical evidence"
        else:
            detail = (f"{item['observed']:.6g} {item['unit']}  "
                      f"(expected {item['reference']:.6g} ± {item['tolerance']:.4g})")
        label = " (supplemental snapshots)" if item in report["supplemental_checks"] else ""
        print(f"  {item['verdict']:10} {item['check']:25} {detail}{label}")
    for item in report["physics_diagnostics"]:
        detail = item.get("diagnostic")
        if detail is None:
            if "metric_category" in item:
                detail = f"{item['observed']:.6g} {item['unit']} (diagnostic only)" if item.get("observed") is not None else "unavailable (diagnostic only)"
            elif "contributes_to_physics_success" in item:
                detail = f"{item['observed']:.6g} {item['unit']} at {item['peak_s_m']} m (diagnostic only)"
            else:
                detail = (f"{item['observed']:.6g} {item['unit']} at {item['s_m']:.6g} m "
                          f"(analytic {item['reference']:.6g}, difference {item['difference']:+.4g})")
        print(f"  diagnostic {item['check']:25} {detail}")
    for name, info in report["delivery"].items():
        detail = info.get("diagnostic", info.get("reported_analysis_status", ""))
        print(f"  {info['status']:10} {name}  {detail}".rstrip())
    end = report["end_to_end"]
    print(f"End-to-end {end['status']} ({end['reason']})")
    values = report["metrics"]["values"]
    source = report["sources"].get("runner_record", {})
    if source.get("scope"):
        print(f"  Runner scope: {source['scope']} ({source.get('timing_basis', 'session timing')})")
    for note in source.get("coverage_notes", []):
        print("  " + note)
    for name, value in values.items():
        if value is not None:
            print(f"  {name}: {value:.8g}" if type(value) is float else f"  {name}: {value}")
    coverage = report["metrics"]["opalx_coverage"]
    if coverage["identified"] is not None:
        detail = ", additional executions unresolved" if coverage["unresolved_execution_records"] else ""
        print(f"  OPALX timing coverage: {coverage['timed']}/{coverage['identified']} ({coverage['basis']}{detail})")
    unknown = [key for key, value in values.items() if value is None]
    if unknown:
        print("  Unavailable: " + ", ".join(unknown))
    for message in report["metrics"]["diagnostics"]:
        print("  " + message)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Launch registered accelerator-agent attempts and evaluate saved analysis exports offline.")
    sub = parser.add_subparsers(dest="command", required=True)
    launcher = sub.add_parser("launch", help="launch a registered attempt inside Bubblewrap")
    prep = sub.add_parser("prepare", help="install a registered runner and locked runtime")
    prep.add_argument("--offline", action="store_true", help="install only from the uv cache")
    for cmd in (prep, launcher):
        cmd.add_argument("cohort", type=Path)
        cmd.add_argument("--id", required=True)
        cmd.add_argument("--agent", required=True, type=Path, help="accelerator-agent Git checkout")
        cmd.add_argument("--prompt", required=True, type=Path)
    launcher.add_argument("--config", type=Path, help="launcher JSON configuration")
    launcher.add_argument("--preflight", action="store_true", help="test the sandbox without a model or consuming the ID")
    launcher.add_argument("--check-network", action="store_true", help="also probe GitHub and Magnus before execution")
    launcher.add_argument("--exec", dest="argv", nargs=argparse.REMAINDER, help="runner argv (last option)")
    mapper = sub.add_parser("map", help="build an artifact mapping for a benchmark run")
    mapper.add_argument("--run", type=Path, required=True, help="saved benchmark run directory")
    mapper.add_argument("--output", type=Path, help="new mapping file (default score-RUN/artifacts.json)")
    mapper.add_argument("--analysis", help="select an analysis directory relative to the run")
    mapper.add_argument("--benchmark", choices=automap.BENCHMARKS, help="profile for a renamed run")
    mapper.add_argument("--nominal", help="DBA-COF nominal simulation ID")
    mapper.add_argument("--displaced", help="DBA-COF displaced simulation ID")
    mapper.add_argument("--workflow-status", choices=("completed", "failed", "cancelled"),
                        help="workflow outcome you verified in the study record")
    cmd = sub.add_parser("score", help="score a registered benchmark or standalone run")
    cmd.add_argument("--run", type=Path, required=True, help="saved run directory")
    cmd.add_argument("--artifacts", type=Path, required=True, help="evaluator-owned JSON file mapping")
    cmd.add_argument("--reference", type=Path, help="replacement benchmark reference JSON")
    cmd.add_argument("--completion-policy", choices=(cohort.COMPLETION_POLICY, cohort.LEGACY_COMPLETION_POLICY),
                     default=cohort.COMPLETION_POLICY, help="Manifest status interpretation; v1 replays historical outcomes")
    cmd.add_argument("--json", action="store_true", help="write a reproducible JSON report to stdout")
    cmd.add_argument("--telemetry", type=Path, help="post-run runner usage and timing JSON")
    cmd.add_argument("--telemetry-session", help="session key in an exported MiniMax audit")
    cmd.add_argument("--cohort", type=Path, help="read pre-registered attempt metadata")
    cmd.add_argument("--save", action="store_true", help="create the score file named in the registration")
    cmd.add_argument("--id", help="registered attempt ID (with --cohort)")
    reg = sub.add_parser("register", help="register a planned attempt before launch")
    reg.add_argument("cohort", type=Path)
    for flag in ("id", "runner", "model", "agent-revision"):
        reg.add_argument("--" + flag, required=True)
    reg.add_argument("--benchmark", choices=automap.BENCHMARKS, required=True)
    reg.add_argument("--prompt", type=Path, required=True, help="benchmark prompt to hash")
    reg.add_argument("--agent", type=Path, help="accelerator-agent Git checkout (required for dba-lattice)")
    reg.add_argument("--report", help="score report path relative to the roster (default ID.score.json)")
    for name in ("sessions", "bind"):
        selector = sub.add_parser(name, help="list candidate turns" if name == "sessions" else "freeze benchmark turns")
        selector.add_argument("--runner", required=True, choices=("codex", "minimax"))
        selector.add_argument("--run", required=True, type=Path)
        selector.add_argument("--source", type=Path)
        selector.add_argument("--session-id")
        if name == "sessions":
            selector.add_argument("--since", help="earliest UTC/offset timestamp")
            selector.add_argument("--cwd", type=Path, help="filter by runner workspace")
        if name == "bind":
            selector.add_argument("--cohort", type=Path, help="reserve turns for a registered attempt")
            selector.add_argument("--turn-id", action="append")
            selector.add_argument("--artifacts", type=Path, help="mapping to bind (default score-RUN/artifacts.json)")
            selector.add_argument("--id", help="registered attempt ID")
            selector.add_argument("--approval-audit", type=Path, help="session audit with complete paired approval intervals")
    cap = sub.add_parser("capture", help="export usage from one saved local session")
    cap.add_argument("--runner", choices=("codex", "minimax"))
    cap.add_argument("--id", help="attempt ID for the score")
    cap.add_argument("--session-id", help="exact runner session ID")
    cap.add_argument("--source", type=Path, help="Codex rollout JSONL or MiniMax SQLite database")
    cap.add_argument("--output", type=Path, help="create a telemetry file (default stdout)")
    cap.add_argument("--binding", type=Path, help="read a frozen turn binding")
    fail = sub.add_parser("fail", help="record a registered attempt that ended before scoring")
    fail.add_argument("cohort", type=Path)
    fail.add_argument("--id", required=True)
    fail.add_argument("--reason", required=True)
    fail.add_argument("--telemetry", type=Path, help="optional captured usage for this attempt")
    summary = sub.add_parser("summarize", help="compute the success rate across a roster of attempts")
    summary.add_argument("cohort", type=Path, help="JSON roster of attempt IDs and score reports")
    summary.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            from .prepare import prepare
            return prepare(args)
        if args.command == "launch":
            from .launch import launch
            return launch(args)
        if args.command == "map":
            path = args.output or Path("score-" + args.run.resolve().name) / "artifacts.json"
            if path.resolve().is_relative_to(args.run.resolve()):
                raise ValueError("choose an output outside the saved run")
            result, notes = automap.discover(args.run, args.analysis, args.benchmark, args.nominal, args.displaced)
            if args.workflow_status:
                result["workflow_status"] = args.workflow_status
            if path.exists():
                raise ValueError(f"{path} already exists. Use --output to choose a new mapping.")
            path.parent.mkdir(parents=True, exist_ok=True)
            register.write_json(path, result)
            print(f"Wrote {path} for {result['run_id']}")
            for note in notes:
                print(f"  {note}")
            if not args.workflow_status:
                print("  Workflow outcome awaits review of the study record.")
            print(shlex.join(["python3", "-m", "evaluator", "score", "--run", str(args.run),
                              "--artifacts", str(path)]))
            return 0
        if args.command == "register":
            item = register.register(args)
            print(f"Registered {item['id']} in {args.cohort}. Report: {item['report']}")
            return 0
        if args.command == "sessions":
            rows = turns.candidates(args.runner, args.session_id, args.source, args.run.resolve(strict=True))
            if args.since:
                since = capture.timestamp(args.since).timestamp()
                rows = [row for row in rows if row["start"] >= since]
            if args.cwd:
                rows = [row for row in rows if row["cwd"] and Path(row["cwd"]).resolve() == args.cwd.resolve()]
            print(json.dumps(rows, indent=2))
            return 0
        if args.command == "bind":
            run = args.run.resolve(strict=True)
            mapping_path = args.artifacts or Path("score-" + run.name) / "artifacts.json"
            path = mapping_path.with_suffix(".binding.json")
            if path.resolve().is_relative_to(run) or path == mapping_path:
                raise ValueError("select an evaluator-owned mapping outside the run")
            mapping = read_config(mapping_path)[0]
            if path.exists() and args.cohort is None:
                raise ValueError(f"{path} already exists; use capture --binding to read the frozen measurement")
            if mapping.get("run_id", run.name) != run.name:
                raise ValueError("mapping belongs to another run")
            args.id = args.id or mapping.get("attempt_id", run.name)
            if args.id != mapping.get("attempt_id", args.id):
                raise ValueError("mapping belongs to another attempt")
            if mapping.get("session_id") and args.session_id and mapping["session_id"] != args.session_id:
                raise ValueError("session conflicts with mapped session")
            args.session_id = args.session_id or mapping.get("session_id")
            binding = turns.bind(args)
            metrics.verify_capture(binding, args.id, mapping)
            if path.exists() and turns.read_binding(path) != binding:
                raise ValueError("existing turn binding differs; select a fresh mapping")
            if args.cohort:
                register.record_claim(args.cohort, args.id, binding)
            if not path.exists():
                register.write_json(path, binding)
            print(f"Bound {len(binding['turn_ids'])} turn(s) in {path}")
            return 0
        if args.command == "capture":
            if args.binding:
                if any((args.id, args.source, args.runner, args.session_id)):
                    raise ValueError("use --binding alone or with --output")
                result = turns.read_binding(args.binding)
            else:
                if not all((args.runner, args.session_id, args.id)):
                    raise ValueError("supply --binding or --runner, --session-id and --id")
                result = capture.export(args.runner, args.session_id, args.id, args.source)
            if args.output:
                register.write_json(args.output, result)
                print(f"Captured {result['runner']} session {result['session_id']} in {args.output}")
            else:
                print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == "fail":
            item = register.entry(args.cohort, args.id)
            if not args.reason.strip():
                raise ValueError("supply a reason for this failure")
            artifacts = Artifacts(args.cohort.parent, {"files": {}})
            prov = register.metadata(item)
            measured = metrics.collect(artifacts, {}, args.telemetry, None, ident=args.id, provenance=prov, verify_run=False)
            if measured["diagnostics"]:
                raise ValueError(", ".join(measured["diagnostics"]))
            result = dict(schema_version=2, evaluator_version=__version__, attempt_id=args.id,
                          benchmark=item["benchmark"], declared_run_provenance=prov,
                          physics_verdict="unscorable", end_to_end=dict(status="failed", reason=args.reason),
                          metrics=measured, sources=artifacts.sources)
            register.record_claim(args.cohort, args.id, result["sources"].get("runner_record", {}), result)
            print(f"Recorded failed attempt {args.id}")
            return 0
        if args.command == "summarize":
            result = cohort.summarize(args.cohort)
            if args.json:
                print(json.dumps(result, indent=2, sort_keys=True))
            else:
                print(f"{result['successes']}/{result['attempts']} confirmed successes "
                      f"({result['confirmed_success_rate']:.1%}), {result['failures']} failed, "
                      f"{result['unknown']} unknown")
                for row in result["rows"]:
                    print(f"  {row['id']}  {row['status']}  {row['reason']}")
            return 0
        if args.save and not args.cohort:
            raise ValueError("--save requires --cohort and --id")
        if bool(args.cohort) != bool(args.id):
            raise ValueError("use --cohort and --id together")
        item = register.entry(args.cohort, args.id) if args.cohort else None
        report = score(args.run, args.artifacts, args.reference, args.telemetry, args.telemetry_session, item,
                       completion_policy=args.completion_policy)
        if args.save:
            register.record_claim(args.cohort, args.id, report["sources"].get("runner_record", {}), report)
    except INPUT_ERRORS as exc:
        if args.command in ("prepare", "launch", "map", "register", "capture", "fail", "bind", "sessions"):
            print(f"{args.command}: {exc}", file=sys.stderr)
            return 2
        if args.command == "summarize":
            error = {"diagnostic": str(exc)}
            print(json.dumps(error) if args.json else f"Cohort error: {exc}")
            return 2
        report = {"schema_version": 1, "physics_verdict": "unscorable", "diagnostic": str(exc)}
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    else:
        display(report)
    return {"pass": 0, "fail": 1, "unscorable": 2}[report["physics_verdict"]]
