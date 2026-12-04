# DBA dimensionless closure validation

The prescribed strict limit is **1e-7** for closure and electron seed agreement.
All **six independent electron cases**, **three seed pairs** and **two proton cases** pass.
No benchmark-agent results were used and no tolerance was fitted.

## Definition

Use `z_hat = (x/L0, px/(mc)/(beta0*gamma0), y/L0, py/(mc)/(beta0*gamma0))`,
with `L0 = 1 m`. Closure is the infinity norm of the native return residual after
this scaling; seed agreement is the same norm of the two closed-orbit solutions.
The design momentum is 490.23677597553325 for electrons and 0.07304823084391622
for 2.5 MeV protons. The proton value is `beta0*gamma0` from the archived independent machine.

## All independent cases

All quantities below are maxima over the applicable components. Original signed
four-vectors and source hashes are retained in `calibration.json`. Old/new columns
refer specifically to closure acceptance, not convergence, stability or tune validity.

| Study / case | Position [m] | Momentum [p/(mc)] | Slope | Dimensionless closure | Old | Revised |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| dba-cof / baseline-nominal | 3.008296e-13 | 5.958777e-11 | 1.215490e-13 | 3.008296e-13 | pass | pass |
| dba-cof / baseline-displaced | 1.081737e-12 | 4.127255e-11 | 8.418902e-14 | 1.081737e-12 | pass | pass |
| dba-cof / double-fd-nominal | 3.008296e-13 | 5.958777e-11 | 1.215490e-13 | 3.008296e-13 | pass | pass |
| dba-cof / double-fd-displaced | 1.391551e-13 | 5.056345e-12 | 1.031409e-14 | 1.391551e-13 | pass | pass |
| dba-cof / half-dt-nominal | 3.280767e-14 | 1.240061e-11 | 2.529514e-14 | 3.280767e-14 | pass | pass |
| dba-cof / half-dt-displaced | 4.942604e-13 | 6.565490e-12 | 1.339249e-14 | 4.942604e-13 | pass | pass |
| dba-lattice / baseline | 1.757963e-13 | 3.056570e-16 | 4.184318e-15 | 1.757963e-13 | pass | pass |
| dba-lattice / matched | 1.241537e-13 | 3.238938e-16 | 4.433972e-15 | 1.241537e-13 | pass | pass |

| Electron setting | Dimensionless seed agreement | Old | Revised |
| --- | ---: | --- | --- |
| baseline | 9.985948e-13 | pass | pass |
| double-fd | 4.314787e-14 | pass | pass |
| half-dt | 4.533648e-13 | pass | pass |

## Interpretation and provenance

The largest electron closure is **1.081737e-12** and largest seed difference is
**9.985948e-13**. The largest proton closure is **1.757963e-13**. Both coordinate
criteria are attainable with ample margin. All eight cases also passed the original
component-wise closure limits; the proposed conversion changes no calibration closure verdict.

The original electron `baseline-nominal` case is classified **UNSTABLE** despite
passing closure. It still fails the stability criterion. These are three numerical
settings with two starts, not independent random trials or a statistical holdout study.
The two proton cases do not establish a full numerical-convergence sweep.

A 1e-7 criterion with a 1 m characteristic length corresponds to 100 nm and
100 nrad component limits. This is a consistent coordinate scale, not a proof
that it is the only physically necessary threshold. The paraxial approximation
and fixed reference momentum are explicit assumptions. The original mechanical
momentum limit implied about 0.204 nrad for electrons and 1.369 microrad for protons.

`sources.json` identifies all eight original outputs, prepared decks, archived
batch/report hashes and original locations in `opalx-simulations`. Four electron
cases absent from the evaluator archive are copied under `cases/`; the remaining
cases reuse the unchanged archived baseline. Native result and prepared input
hashes were checked against the original independent reports and batch manifests.
The original calibration reports and historical profiles remain unchanged.

## Reproduce without simulations

From a checkout of evaluator:

```bash
python3 baselines/dba-physics-v2/calibrate.py --output /tmp/dba-calibration.json
```

Only the Python standard library is required. The report binds the analysis script,
coordinate-transform implementation and archived evidence by SHA-256.
