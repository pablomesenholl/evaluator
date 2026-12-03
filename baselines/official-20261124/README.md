# Published benchmark baseline

| Component | Recorded version |
| --- | --- |
| accelerator-agent | `69a814d5bd5aa602649368fabccc397fa15a2615` |
| Codex CLI / model | 0.171.0 / `gpt-6.2-sol` |
| MCode / model | 0.7.9 / `minimax/MiniMax-M3.1-Flash` |
| Agent job revision | `c26b61283c4078c2647dd1e764426dba5e3b6ed8` |
| OPALX revision | `147a7ef7afb916fff41d30447fca4d7af00f4861` |

The baseline JSON manifests freeze source/profile hashes, dependency-lock and
runtime identities, OPALX image/executable/blueprint identities and calibration
evidence. The calibration directory contains reviewed reports, independent optics
and selected native outputs. Keep these files when reproducing historical scores.

`baseline.json` records the initial configuration. `timeout-20m-baseline.json`
adds MiniMax's 20-minute first-event timeout; `login-guard-baseline.json` records
the later four-hour credential-validity guard. Original launch records identify
the settings actually used. Models, scientific prompts and physics profiles did
not change with these operational updates. Reasoning settings were runner defaults.
Codex's inner sandbox was explicitly bypassed inside evaluator Bubblewrap; MCode
used full tool permission. Retry-wrapper qualification was deferred.

## Verify the original local setup

With the recorded accelerator-agent checkout and prepared runtimes installed:

```bash
python3 baselines/official-20261124/verify.py \
  --baseline baselines/official-20261124/login-guard-baseline.json
```

This checks local runtime and checkout identities as well as frozen evidence.
Reading/recomputing published scores requires no authenticated runner or local
Magnus installation; see the main README.

## Calibration scope

- FODO: 30 runs at 10,000 particles (19 fit, 10 holdout, one mismatch control).
  Retained 3% envelope/exit and 0.5% emittance limits passed all holdouts and
  rejected the control. A tighter fitted candidate failed one holdout. Vague
  matching tolerances are prescribed checks, not particle-noise estimates.
- Electron DBA-COF: the independent hard-edge map and tune branches remain
  the targets; numerical solver sensitivity was checked for both initial seeds.
- Proton DBA lattice: baseline and matched native cases verified the full tunes.
  This is not a complete solver-convergence sweep.

See each study's `CALIBRATION_RESULTS*.md` for numerical details. Profiles remain
provisional; the vague-FODO coverage policy and reporting ambiguity are documented
in the saved reviews. Native runner timing and launcher timing remain separate.
