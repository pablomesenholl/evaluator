# Independent canonical matrix validation

The v3 analytical matrix tolerance is **E_M ≤ 1e-8**, using the maximum absolute
entry error of the dimensionless canonical one-turn map. It was fixed using
independent calculations before inspecting agent matrix errors. No benchmark
run, new agent session or OPALX simulation is used by this analysis.

The coordinates are `(x/L0, px/p0, y/L0, py/p0, zeta/L0, eta)`, L0=1 m. The
canonical longitudinal convention is the one in the archived independent machine:
`zeta=beta0*c*(s/(beta0*c)-t)`, `eta=(E-E0)/(beta0^2*E0)`. All three canonical
pairs use the same characteristic action scale. The native canonical matrices
transform as `M_hat=S M S^-1`, S=diag(1/L0,1,1/L0,1,1/L0,1).

`independent/machine.py` is an unchanged copy of the independent reference's
`for_benchmarking/inputs/machine.py`. It computes exact constant-Hamiltonian maps
with SciPy matrix exponentials. The scorer uses closed-form hard-edge maps of
the same Hamiltonian and standard-library matrix multiplication; no new runtime
dependency is needed by the evaluator.

Validation compares the closed-form construction with:

- The archived independent baseline and matched 6×6 one-turn matrices.
- SciPy matrix exponentials over a 5×5 grid covering the full allowed LD/g box.
- The same maps composed with eight slices per element.
- The archived proton gamma versus gamma calculated using the prompt's proton
  rest energy 938.27208816 MeV, to check physical-constant convention sensitivity.

The maximum numerical discrepancy is **2.203e-13**; maximum tested rest-mass
convention sensitivity is **1.927e-10**. A rounded 1e-8 allowance exceeds these
independent discrepancies by a comfortable margin (about 52× the larger one).
This is a conservative numerical-consistency threshold, not a confidence interval
or a uniquely necessary physical accuracy requirement. It does not validate
higher-order physics or establish statistical coverage across arbitrary models.

Reproduce (NumPy/SciPy analysis environment):

```bash
../opalx-simulations/.venv/bin/python baselines/dba-lattice-physics-v3/calibrate.py
```

`calibration.json` records each comparison and hashes of the independent inputs,
analysis script and scorer. Earlier calibration evidence remains unchanged.
