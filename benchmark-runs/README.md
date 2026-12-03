# Published benchmark dataset

Forty registered, scored runs: five per benchmark for each of Codex and MiniMax.
The two cohorts retain the original IDs and infrastructure-exclusion records.
Scored physics failures and incomplete/unknown scientific verdicts remain in the
sample. The sample measures capability of retained executions, not service reliability.

Each cohort contains score reports and per-attempt launch records, logs, draft and
reviewed mappings, telemetry, scientific audits and short reviews. Physics profiles
are provisional; the original reference/mapping hashes are retained.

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
Saved `usage.json` and score reports remain unchanged. See the main README for
score reproduction and `results/README.md` for the combined/model-specific tables.

The archive builder is a publication tool for an operator with the original local
runs. `build` scans candidate files for known credentials and token/private-key
patterns, and resumes by verifying existing archive parts rather than replacing them. Restoring the dataset
does not restore authentication or enable a model call.
