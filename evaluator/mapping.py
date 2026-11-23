"""Discover supported analyzer exports in one saved benchmark run."""

import csv
import re
from pathlib import Path

from .metrics import timer_seconds
from . import fodo
from .artifacts import inside, json_object

BENCHMARK = "fodo-no-spacecharge-precise"
VAGUE = "fodo-no-spacecharge-vague"
BENCHMARKS = (BENCHMARK, VAGUE, "dba-cof", "dba-lattice")
FIGURE_STEMS = {
    "envelope_figure": {"envelope_evolution", "rms-envelope"},
    "emittance_figure": {"emittance_evolution", "normalized-emittance"},
    "distribution_figure": {"transverse_first_last", "transverse_distribution_first_last_dump",
                            "transverse-distribution", "phase_space_first_last_dump"},
}
HISTORY_COLUMNS = {"s": "s_m", "numParticles": "num_particles",
                   "rms_x": "rms_x_mm", "rms_y": "rms_y_mm"}
HISTORY_UNITS = {"s_m": "m", "num_particles": "1", "rms_x_mm": "mm", "rms_y_mm": "mm",
                 "emit_x_mm_mrad": "mm mrad", "emit_y_mm_mrad": "mm mrad",
                 "mean_x_mm": "mm", "mean_y_mm": "mm", "xpx": "1", "ypy": "1"}


def study_targets(root, study):
    links = set()
    for name in re.findall(r"\]\(([^)]+)\)", study):
        name = name.split("#", 1)[0]
        if name.startswith("../"):
            name = name[3:]
        if name.startswith(("simulations/", "scientific-reports/", "analysis/")):
            links.add(inside(root, name))
    # Study records also cite run-relative report paths as inline code.
    for name in re.findall(r"`(scientific-reports/[^`\n]+\.pdf)`", study):
        links.add(inside(root, name))
    return links


def select_manifest(root, linked, analysis):
    if analysis:
        selected = inside(root, analysis) / "manifest.json"
    else:
        choices = linked or set(root.glob("simulations/*/analysis/*/manifest.json"))
        if len(choices) != 1:
            names = ", ".join(str(p.parent.relative_to(root)) for p in sorted(choices))
            raise ValueError(f"expected one final analysis manifest, found {len(choices)}"
                             + (f" ({names}). Select one with --analysis." if names else " in this run."))
        selected = choices.pop()
    selected = inside(root, str(selected.relative_to(root)))
    if not selected.match("simulations/*/analysis/*/manifest.json") or not selected.is_file():
        raise ValueError(f"expected an existing simulations/<id>/analysis/<id>/manifest.json at {selected}")
    return selected


def listed(manifest, key, base):
    products = manifest.get("products", {})
    names = manifest.get(key, products.get(key, []) if isinstance(products, dict) else products)
    if isinstance(names, str):
        names = [names]
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError(f"manifest {key} must list relative paths")
    result = set()
    for name in names:
        if key == "figures" and Path(name).name == name:
            name = "figures/" + name
        result.add(inside(base, name))
    return result


def header(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        fields = next(csv.reader(stream, strict=True), [])
    if len(fields) != len(set(fields)):
        raise ValueError(f"duplicate columns in {path.name}")
    return set(fields)


def choose(candidates, role, notes):
    if len(candidates) == 1:
        return next(iter(candidates))
    names = ", ".join(str(p.name) for p in sorted(candidates))
    notes.append(f"{role} unmapped: " + (f"ambiguous exports ({names})" if names else "no supported export"))
    return None


def sidecar_for(path, exports):
    names = {path.with_suffix(".metadata.json"), path.with_name(path.name + ".metadata.json")} & exports
    if len(names) > 1:
        raise ValueError(f"conflicting metadata files for {path.name}")
    if names:
        sidecar = names.pop()
        return sidecar, json_object(sidecar.read_bytes())
    return None, {}


def normalized_pair(fields, meta, manifest, suffixed):
    if {"emit_nx", "emit_ny"} <= fields:
        return {f"emit_n{p}": f"emit_n{p}" for p in "xy"}
    if suffixed:
        # This analyzer's manifest defines both columns and records its conversion.
        pair = {f"emit_n{p}": f"emit_{p}_mm_mrad" for p in "xy"}
        conversions = manifest.get("conversions")
        documented = (isinstance(conversions, dict) and manifest.get("definition") ==
                      "OPALX-reported normalized RMS emittance and centered transverse RMS sizes"
                      and conversions.get("emittance_m_to_mm_mrad") == 1e6)
    else:
        pair = {f"emit_n{p}": f"emit_{p}" for p in "xy"}
        details = meta.get("columns")
        documented = isinstance(details, dict) and all(
            isinstance(details.get(name), dict) and
            re.fullmatch(r"(?:\d+\s+)?normali[sz]ed (?:rms )?emittance " + plane,
                         str(details[name].get("description", "")), re.I)
            for plane, name in zip("xy", pair.values()))
    return pair if documented and set(pair.values()) <= fields else {}


def map_tables(mapping, base, exports, manifest, notes):
    files = mapping["files"]
    candidates = {}
    snapshots = {}
    for path in sorted(exports):
        if path.suffix.lower() != ".csv":
            continue
        if not path.is_file():
            notes.append(f"Missing listed export {path.relative_to(base)}")
            continue
        try:
            sidecar, meta = sidecar_for(path, exports)
            fields = header(path)
        except (OSError, ValueError, csv.Error) as exc:
            notes.append(f"Could not map {path.relative_to(base)}: {exc}")
            continue
        kind = meta.get("kind")
        if kind == "analysis_series" or path.name == "snapshot_observables.csv":
            if set(fodo.SNAPSHOTS) <= fields and sidecar:
                snapshots[path] = sidecar
            continue
        if kind != "statistics" and path.name not in ("statistics.csv", "history.csv"):
            continue
        suffixed = set(HISTORY_COLUMNS.values()) <= fields
        cols = HISTORY_COLUMNS.copy() if suffixed else {k: k for k in fodo.STATISTICS}
        if not set(cols.values()) <= fields or not (sidecar or suffixed):
            continue
        pair = normalized_pair(fields, meta, manifest, suffixed)
        units = meta.get("units", {}) if sidecar else HISTORY_UNITS
        if not isinstance(units, dict) or not all(
                isinstance(units.get(name), str) and units[name] in fodo.STATISTICS[key]
                for key, name in cols.items()):
            notes.append(f"Unsupported or missing statistics units for {path.name}")
            continue
        if pair and all(isinstance(units.get(name), str) and units[name] in fodo.EMITTANCE for name in pair.values()):
            cols.update(pair)
        for plane in "xy":
            mean = "mean_" + plane
            corr = plane + "p" + plane
            for key, field, allowed in ((mean, mean, fodo.LENGTH), (corr, corr, fodo.COUNT),
                                        (mean, mean + "_mm", fodo.LENGTH)):
                if field in fields and isinstance(units.get(field), str) and units[field] in allowed and key not in cols:
                    cols[key] = field
        candidates[path] = cols, sidecar, units

    stat = choose(candidates, "statistics", notes)
    primary = None
    if stat:
        cols, sidecar, units = candidates[stat]
        mapping["columns"] = {"statistics": cols}
        files["statistics"] = str(stat.relative_to(base))
        if sidecar:
            files["statistics_metadata"] = str(sidecar.relative_to(base))
        else:
            mapping["units"] = {"statistics": {name: units[name] for name in cols.values()}}
        if "emit_nx" in cols:
            primary = "statistics"
    if snapshots:
        snap = choose(snapshots, "snapshots", notes)
        if snap:
            files["snapshots"] = str(snap.relative_to(base))
            files["snapshots_metadata"] = str(snapshots[snap].relative_to(base))
            primary = primary or "snapshots"
    if primary:
        mapping["emittance_source"] = primary
        notes.append(f"Normalized emittance from {primary}")
    else:
        notes.append("Normalized emittance unresolved. Review the column definitions and units.")


def map_job(mapping, root, sim, manifest, notes):
    simulations = inside(root, "simulations")
    if sum(p.is_dir() for p in simulations.iterdir()) != 1:
        notes.append("Review job timings and parser chains across all simulations.")
        return
    sources = manifest.get("sources")
    sources = sources if isinstance(sources, dict) else {}
    job = manifest.get("job_id") or sources.get("magnus_job_id")
    progress = inside(root, str(sim.relative_to(root) / "progress"))
    if isinstance(job, str) and job:
        for name in ("progress/simulation-backend.log", "results/timing.dat"):
            p = inside(root, str(sim.relative_to(root) / name))
            if p.is_file():
                mapping["opalx_timings"] = {job: str(p.relative_to(root))}
                break
    logs = [inside(root, str(p.relative_to(root))) for p in sorted(progress.glob("native-parser-*.json"))]
    # The native parser IDs are opaque. Recover the order only from recorded evidence.
    final_id = sources.get("parser_job_id")
    final = [p for p in logs if p.stem == f"native-parser-{final_id}"]
    if len(logs) == 2 and len(final) == 1:
        earlier = next(p for p in logs if p != final[0])
        validation = inside(root, str(sim.relative_to(root) / "progress/validation.md"))
        if validation.is_file() and any(
                "earlier attempt" in line.lower() and earlier.stem in line
                for line in validation.read_text().splitlines()):
            mapping["parser_chains"] = [[str(p.relative_to(root)) for p in (earlier, final[0])]]
            return
    if len(logs) != 1:
        notes.append("Parser chain unresolved. Verify records and chronological order.")
        return
    mapping["parser_chains"] = [[str(logs[0].relative_to(root))]]


def discover(run, analysis=None, benchmark=None, nominal=None, displaced=None):
    root = run.resolve(strict=True)
    if benchmark is None:
        benchmark = next((key for key in BENCHMARKS if root.name == key or root.name.startswith(key + "-")), None)
    if not root.is_dir() or benchmark not in BENCHMARKS or root.name.startswith("dba-cof-design"):
        raise ValueError("unsupported run name. Select a supported profile with --benchmark for a renamed run")
    notes = []
    study = inside(root, "progress/study.md")
    links = study_targets(root, study.read_text()) if study.is_file() else set()
    linked = {p.parent / "manifest.json" for p in links
              if p.parent.parent.name == "analysis" and p.name in ("manifest.json", "analysis_summary.md")}
    if benchmark.startswith("dba-"):
        return discover_ring(root, benchmark, analysis, linked, links, study, nominal, displaced)
    path = select_manifest(root, linked, analysis)
    base = path.parent
    sim = base.parent.parent
    doc = json_object(path.read_bytes())
    manifest = doc["data"] if isinstance(doc.get("data"), dict) else doc
    for key, expected in (("run_id", root.name), ("parent_run_id", root.name),
                          ("parent_run", root.name), ("source_simulation", sim.name), ("simulation_id", sim.name), ("source_simulation_id", sim.name)):
        if key in manifest and manifest[key] != expected:
            raise ValueError(f"manifest {key} disagrees with selected run or simulation")
    files = {"manifest": "manifest.json"}
    run_files = {}
    mapping = dict(benchmark=benchmark, run_id=root.name, analysis_root=str(base.relative_to(root)),
                   files=files, run_files=run_files)
    map_tables(mapping, base, listed(manifest, "data", base), manifest, notes)
    if benchmark == VAGUE:
        exports = listed(manifest, "data", base)
        match = {p for p in exports if p.name in ("matching.json", "numerical_summary.json")}
        generation_match = inside(root, str(sim.relative_to(root) / "progress/match.json"))
        if not match and generation_match.is_file():
            run_files["matching"] = str(generation_match.relative_to(root))
        else:
            source = choose(match, "matching", notes)
            if source:
                files["matching"] = str(source.relative_to(base))
        # Recognize the nominal periodic prediction by its column labels. A
        # sampled-beam prediction would answer a different question.
        curves = {}
        for source in sorted(exports):
            if source.suffix == ".csv" and source.is_file():
                fields = header(source)
                for pattern, unit in (("{}_target_analytic_m", "m"), ("{}_periodic_mm", "mm")):
                    cols = {"s": "s_m", "rms_x": pattern.format("x"), "rms_y": pattern.format("y")}
                    if set(cols.values()) <= fields:
                        curves[source] = cols, unit
        source = choose(curves, "analytic_curve", notes)
        if source:
            cols, unit = curves[source]
            files["analytic_curve"] = str(source.relative_to(base))
            mapping.setdefault("columns", {})["analytic_curve"] = cols
            mapping.setdefault("units", {})["analytic_curve"] = {
                cols["s"]: "m", cols["rms_x"]: unit, cols["rms_y"]: unit}
    figures = listed(manifest, "figures", base)
    for role, stems in (FIGURE_STEMS.items() if benchmark == BENCHMARK else ()):
        matches = {p for p in figures if p.stem in stems and p.suffix in (".png", ".pdf") and p.is_file()}
        # Prefer the PNG rendering of the same figure.
        matches = {p for p in matches if p.suffix == ".png" or p.with_suffix(".png") not in matches}
        p = choose(matches, role, notes)
        if p:
            files[role] = str(p.relative_to(base))
    if study.is_file():
        run_files["study_record"] = str(study.relative_to(root))
    if linked and linked != {path}:
        notes.append("Review which report covers the selected analysis.")
    else:
        report = choose({p for p in links if p.is_relative_to(root / "scientific-reports")
                         and p.suffix == ".pdf"}, "final_report", notes)
        if report:
            run_files["final_report"] = str(report.relative_to(root))
    if inside(root, "prompt/input-prompt.md").is_file():
        run_files["run_prompt"] = "prompt/input-prompt.md"
    map_job(mapping, root, sim, manifest, notes)
    inventory_jobs(root, mapping, notes)
    return mapping, notes


def discover_ring(root, benchmark, analysis, linked, links, study, nominal, displaced):
    notes = []
    manifests = {}
    for path in sorted(root.glob("analysis/*/manifest.json")):
        path = inside(root, str(path.relative_to(root)))
        doc = json_object(path.read_bytes())
        if doc.get("run_id", doc.get("parent_run", root.name)) != root.name:
            raise ValueError(f"foreign run in {path}")
        names = doc.get("data", doc.get("products", []))
        if isinstance(names, dict):
            names = names.get("data", [])
        if isinstance(names, str):
            names = [names]
        if not isinstance(names, list):
            raise ValueError(f"expected listed analysis products in {path}")
        products = set()
        for name in names:
            if not isinstance(name, str):
                raise ValueError("expected relative product path")
            file = inside(root if name.startswith("analysis/") else path.parent, name)
            if not file.is_relative_to(path.parent):
                raise ValueError("analysis product outside owning analysis")
            products.add(file)
        manifests[path] = doc, products
    cof_names = {"cof_summary.json", "cof_verification.json"} if benchmark == "dba-lattice" else {"comparison.json"}
    options = {p for p, (_, files) in manifests.items() if any(f.name in cof_names for f in files)}
    if not options and benchmark == "dba-lattice":
        options = {p for p, (_, files) in manifests.items()
                   if any(f.name in ("matched.json", "matched_optics.json") for f in files)}
    if analysis:
        options = options & {inside(root, analysis) / "manifest.json"}
    elif options & linked:
        options &= linked
    if len(options) != 1:
        raise ValueError("expected one final DBA analysis with COF evidence. Select it with --analysis or supply a manual mapping")
    path = options.pop()
    doc, products = manifests[path]
    files = {"manifest": str(path.relative_to(root))}
    mapping = dict(benchmark=benchmark, run_id=root.name, files=files)
    def select(role, pool, names):
        choice = choose({p for p in pool if p.name in names}, role, notes)
        if choice:
            files[role] = str(choice.relative_to(root))
        return choice
    if benchmark == "dba-lattice":
        select("cof", products, cof_names)
        model_products = products
        if not any(p.name in ("matched.json", "matched_optics.json") for p in products):
            models = [v for _, v in manifests.values() if any(p.name in ("matched.json", "matched_optics.json") for p in v)]
            model_products = models[0] if len(models) == 1 else set()
        for role in ("baseline", "matched"):
            select(role, model_products, {role+".json", role+"_optics.json"})
        accepted = doc.get("key_results", {}).get("accepted_simulation")
        if accepted:
            mapping["cof_simulation"] = accepted
    else:
        comparison = select("comparison", products, cof_names)
        if comparison is None:
            raise ValueError("expected one analyzer comparison file")
        rows = json_object(comparison.read_bytes()).get("rows", [])
        cases = {}
        for role, selected in (("nominal", nominal), ("displaced", displaced)):
            candidates = [r for r in rows if isinstance(r, dict) and isinstance(r.get("simulation"), str)
                          and (r["simulation"] == selected if selected else role in r["simulation"].split("-"))]
            if len(candidates) != 1:
                raise ValueError(f"select the final {role} seed with --{role} SIMULATION_ID")
            row = candidates[0]
            cases[role] = row["simulation"]
            # Some manifests list only the comparison. Bind sibling validated exports by recorded source.
            matches = set()
            for candidate in comparison.parent.glob("*.json"):
                candidate = inside(root, str(candidate.relative_to(root)))
                orbit = json_object(candidate.read_bytes())
                if (orbit.get("kind") == "closed_orbit" and row.get("source") and
                        orbit.get("source", {}).get("path") == row["source"]):
                    matches.add(candidate)
            match = choose(matches, role+"_orbit", notes)
            if match:
                files[role+"_orbit"] = str(match.relative_to(root))
        if cases["nominal"] == cases["displaced"]:
            raise ValueError("select distinct nominal and displaced cases")
        mapping["dba_cases"] = cases
    if study.is_file():
        files["study_record"] = str(study.relative_to(root))
    select("final_report", links, {p.name for p in links if p.suffix == ".pdf" and p.is_relative_to(root/"scientific-reports")})
    if inside(root, "prompt/input-prompt.md").is_file():
        files["run_prompt"] = "prompt/input-prompt.md"
    simulations = list(inside(root, "simulations").glob("*/progress"))
    if len(simulations) == 1:
        map_job(mapping, root, simulations[0].parent, doc, notes)
    else:
        notes.append("Review all job timings and parser chains before reporting resource totals.")
    inventory_jobs(root, mapping, notes)
    return mapping, notes


def inventory_jobs(root, mapping, notes):
    """Inventory recorded execution IDs independently of whether a timer survived."""
    timings = mapping.get("opalx_timings", {}).copy()
    jobs = set(timings)
    incomplete = False
    for sim in sorted((root/"simulations").glob("*")):
        progress = inside(root, str((sim/"progress").relative_to(root)))
        record = inside(root, str((progress/"simulation.md").relative_to(root)))
        if not record.is_file():
            if inside(root,str((sim/"results").relative_to(root))).is_dir():
                incomplete = True
            continue
        ids = set(re.findall(r"(?i)\bjob(?:\s+id)?\s*[:=#]?\s*[*`]*(\b[0-9a-f]{8,32}\b)",record.read_text()))
        known = {job for job,file in timings.items() if Path(file).is_relative_to(sim.relative_to(root))}
        ids.update(known)
        if not ids:
            incomplete = True
        jobs.update(ids)
        # Shared results/timing.dat in a retried directory cannot identify which attempt it timed.
        if len(ids) > 1:
            for job in known:
                if job not in Path(timings[job]).name:
                    del timings[job]
        for job in ids - timings.keys():
            options = list(progress.glob(f"*{job}*.log")) + list(progress.glob(f"*{job}*.txt"))
            if len(ids) == 1:
                options.extend([progress/"simulation-backend.log",sim/"results/timing.dat",
                                progress/"simulation-run.txt",progress/"execution-final.log"])
            for option in options:
                path = inside(root,str(option.relative_to(root)))
                if path.is_file():
                    try:
                        timer_seconds(path.read_bytes())
                    except ValueError:
                        continue
                    timings[job] = str(path.relative_to(root))
                    break
    if jobs:
        mapping.update(opalx_jobs=sorted(jobs),opalx_timings=timings)
    if incomplete:
        mapping["opalx_inventory_incomplete"] = True
        notes.append("Execution records with unresolved job IDs limit OPALX coverage.")
