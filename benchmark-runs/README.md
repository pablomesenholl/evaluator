# Published benchmark dataset

Forty registered, scored runs: five per benchmark for each of Codex and MiniMax.
The two cohorts retain the original IDs and infrastructure-exclusion records.
Scored physics failures and incomplete/unknown scientific verdicts remain in the
sample. The sample measures capability of retained executions, not service reliability.

Each cohort contains one current score report per attempt, plus launch records,
logs, automatic and reviewed mappings, telemetry, scientific audits and short
per-run reviews. Reports are the files named by `cohort.json`.
FODO uses physics revision 2, completed analytical evidence and reviewed input-repair
metrics. DBA uses its compact physics-v2 categories; see the
[DBA verdict comparison](../results/evidence/dba/README.md). The [supporting evidence](../results/evidence/fodo/README.md) is stored
outside the unchanged raw-data archives. Earlier scores are available in Git history.

## Restore raw evidence

From the evaluator checkout:

```bash
python3 results/archive_benchmarks.py verify
python3 results/archive_benchmarks.py restore --id fodo-precise-codex-01
# Restore every run:
python3 results/archive_benchmarks.py restore
```

The lossless gzip/tar archives are split into files of at most 49 MiB, avoiding
GitHub's individual-file limit without Git LFS. `manifest.json` indexes the chunks
and every restored file's size/SHA-256. Verification reads every archive member.
Restoration rejects unexpected paths and preserves differing existing files.

Raw evidence is restored to `COHORT/benchmark-runs/ATTEMPT/`:

- `output/`: all saved scientific inputs, results, analyses and reports, including
  unsuccessful simulation trials within a completed attempt.
- `source/`: the approved committed agent snapshot; the host-specific `.venv`
  runtime symlink is excluded. Rebuild dependencies from its lock with `prepare`.
- `telemetry/codex.jsonl`: the attempt's original native rollout, or
  `telemetry/minimax.sqlite`: only the selected session's message and usage tables.

No authentication files, account configuration, caches or full runner home are
published. Native exports are checked against the saved counters/timing using
the existing evaluator capture implementation. MiniMax tables are copied through
SQLite's transactional reader so WAL-resident messages are included. The exported
database is a selected-session derivative, not a byte copy of the original database.
Model usage can still be partial; preserve the final runner's completeness flag.

## Recompute telemetry and scores

After restoration, use the session ID in `launch.json` and the matching native file:

```bash
python3 -m evaluator capture --runner codex --id ATTEMPT \
  --session-id SESSION --source PATH/telemetry/codex.jsonl --output /tmp/usage.json
```

For MiniMax use `--runner minimax --source PATH/telemetry/minimax.sqlite`.
For all 20 FODO runs, after restoring their raw evidence:

```bash
python3 results/rescore_fodo.py
```

This stages the saved evaluator-owned evidence derivatives and recomputes the
registered FODO reports. Recompute the 20 DBA reports with
`python3 results/rescore_dba.py`; historical replay and resource consistency are
checked before writing. See
[results/README.md](../results/README.md) for the combined/model-specific tables.

The archive builder is a publication tool for an operator with the original local
runs. `build` scans candidate files for known credentials and token/private-key
patterns, and resumes by verifying existing archive parts rather than replacing them. Restoring the dataset
does not restore authentication or enable a model call.
