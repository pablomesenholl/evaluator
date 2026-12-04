# Independent FODO absolute-emittance calibration — physics v2

## Result

**Use 5.0% in each plane**, for both precise and vague FODO. The metric is the maximum absolute relative discrepancy from the independent matched normalized RMS emittance over every recorded history sample. The joint error is the larger plane-wise maximum. All relative errors below are percentages.

The 19 fitting seeds have a largest joint error of 4.784932%. The rule was fixed before inspecting new holdout errors: round this maximum upward to the next 0.5 percentage point. It proposes 5.0%, without a distributional assumption or using any agent-generated results. The 10 held-out seeds all pass, so no holdout-based adjustment was made.

Holdout absolute-emittance acceptance: **10/10**; combined tracking-physics acceptance: **10/10**. The exact two-sided 95% binomial acceptance interval is [0.6915, 1.0000]. This small sample does not establish universal reliability.

## Fitting and holdout distributions

| Group | Metric | Minimum [%] | Median [%] | Mean [%] | Sample SD [pp] | 95th percentile [%] | Maximum [%] |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fit | x_pct | 0.803244 | 2.679820 | 2.721816 | 0.980854 | 4.257089 | 4.572071 |
| fit | y_pct | 1.038884 | 2.619928 | 2.671574 | 0.957410 | 4.166772 | 4.784932 |
| fit | joint_pct | 1.677069 | 3.339530 | 3.262033 | 0.859956 | 4.593357 | 4.784932 |
| holdout | x_pct | 1.361212 | 2.067303 | 2.306463 | 0.888530 | 3.594767 | 3.744096 |
| holdout | y_pct | 1.861976 | 2.850562 | 2.841947 | 0.511930 | 3.541739 | 3.715982 |
| holdout | joint_pct | 1.861976 | 2.909694 | 2.972765 | 0.606549 | 3.731444 | 3.744096 |

## All 30 independent runs

| Group | Seed | Horizontal error [%] | Peak s [m] | Vertical error [%] | Peak s [m] | Joint error [%] | Emittance accepted | Combined physics accepted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| fit | 1101 | 4.572071 | 0.502198 | 3.466431 | 0.001840 | 4.572071 | yes | yes |
| fit | 1102 | 3.562841 | 0.995198 | 2.993986 | 0.001840 | 3.562841 | yes | yes |
| fit | 1103 | 1.661188 | 0.995198 | 4.098088 | 0.001840 | 4.098088 | yes | yes |
| fit | 1104 | 3.082974 | 0.491160 | 3.008457 | 0.001840 | 3.082974 | yes | yes |
| fit | 1105 | 0.803244 | 0.001840 | 2.040580 | 0.001840 | 2.040580 | yes | yes |
| fit | 1106 | 3.339530 | 0.001840 | 2.531220 | 0.001840 | 3.339530 | yes | yes |
| fit | 1107 | 2.074069 | 0.001840 | 4.784932 | 0.001840 | 4.784932 | yes | yes |
| fit | 1108 | 2.679820 | 0.005519 | 3.355867 | 0.001840 | 3.355867 | yes | yes |
| fit | 1109 | 4.222092 | 0.001840 | 1.994818 | 0.001840 | 4.222092 | yes | yes |
| fit | 1110 | 3.127068 | 0.001840 | 1.807115 | 1.504753 | 3.127068 | yes | yes |
| fit | 1111 | 1.531596 | 0.505877 | 1.677069 | 0.491160 | 1.677069 | yes | yes |
| fit | 1112 | 1.533313 | 0.001840 | 1.689825 | 0.001840 | 1.689825 | yes | yes |
| fit | 1113 | 2.577155 | 0.003679 | 3.269290 | 0.989679 | 3.269290 | yes | yes |
| fit | 1114 | 3.676414 | 0.513235 | 1.038884 | 1.502914 | 3.676414 | yes | yes |
| fit | 1115 | 2.534010 | 0.001840 | 2.892407 | 1.999593 | 2.892407 | yes | yes |
| fit | 1116 | 3.475631 | 0.001840 | 2.165883 | 1.508432 | 3.475631 | yes | yes |
| fit | 1117 | 2.002692 | 0.489321 | 2.619928 | 0.001840 | 2.619928 | yes | yes |
| fit | 1118 | 2.371280 | 1.501074 | 3.604486 | 0.001840 | 3.604486 | yes | yes |
| fit | 1119 | 2.887525 | 0.494839 | 1.720643 | 0.003679 | 2.887525 | yes | yes |
| holdout | 2101 | 1.563998 | 0.001840 | 2.794709 | 0.504037 | 2.794709 | yes | yes |
| holdout | 2102 | 1.433994 | 0.496679 | 3.010478 | 1.504753 | 3.010478 | yes | yes |
| holdout | 2103 | 3.744096 | 0.498519 | 2.892213 | 0.001840 | 3.744096 | yes | yes |
| holdout | 2104 | 1.987130 | 0.001840 | 2.808911 | 0.500358 | 2.808911 | yes | yes |
| holdout | 2105 | 1.509665 | 0.498519 | 1.861976 | 0.498519 | 1.861976 | yes | yes |
| holdout | 2106 | 1.361212 | 0.502198 | 2.251825 | 0.991518 | 2.251825 | yes | yes |
| holdout | 2107 | 3.412255 | 0.487481 | 2.955953 | 0.001840 | 3.412255 | yes | yes |
| holdout | 2108 | 3.033752 | 0.511395 | 3.328776 | 0.001840 | 3.328776 | yes | yes |
| holdout | 2109 | 2.871057 | 0.005519 | 3.715982 | 0.003679 | 3.715982 | yes | yes |
| holdout | 2110 | 2.147475 | 0.986000 | 2.798646 | 0.003679 | 2.798646 | yes | yes |
| control | 3101 | 2.271560 | 0.001840 | 2.054635 | 0.509556 | 2.271560 | yes | no |

## Control

Seed 3101 reverses the horizontal entrance correlation. Its absolute emittance errors are 2.271560% (x) and 2.054635% (y); emittance acceptance is True. Its envelope errors are 42.614088% (x) and 1.102609% (y), so the combined physics criteria reject it. Reversing a correlation can preserve emittance magnitude, so rejection by the emittance metric alone is not required.

## Provenance and limitations

Raw statistics for all 30 runs were available in `FODO-no-spacecharge-1cell/for_benchmarking/runs/fodo-10000/`. Each run was checked against its archived statistics SHA-256, prepared and executed deck hashes, seed, successful exit and pinned image. The pinned image is `opalx@sha256:1aebe286fc6699e9707caf0361c174189e03ce9cde800f6ef15d84fc16d80be0`. Native SDDS columns declare normalized emittance in metres; these are centered RMS emittances (not geometric or 4-RMS emittances). No OPALX simulations, model calls or agent-generated data were used for this reanalysis.

The normalized RMS definition was also checked in OPALX revision `147a7ef7afb916fff41d30447fca4d7af00f4861`: `src/Structure/StatWriter.cpp` writes `getNormEmit()` as `emit_x/y` in metres; `src/PartBunch/ParticleContainer.hpp` forwards the normalized distribution moments, and `src/Algorithms/DistributionMoments.cpp` computes the square root of the centered covariance determinant in position and normalized momentum. Geometric emittance is a separate quantity obtained by dividing by beta-gamma.

The independent targets are **1.9499077745582878e-7 m** (x) and **2.8757495117229734e-7 m** (y), from `analytic-optics.json`. OPALX normalized RMS emittance in metres multiplied by 1e6 is in mm mrad. They correspond to nominal analytical matched covariance, not the measured initial sample. Finite particle sampling and distribution truncation contribute to these errors.

The calibration tests **10,000 macroparticles**, the archived Gaussian generator, statistics cadence and pinned OPALX image. It does not automatically validate 5% at arbitrary populations allowed by vague FODO, or for a different estimator/sparse snapshot history. Sampled maxima cannot bound unrecorded excursions. One existing benchmark explicitly selects snapshots; the score records this source and does not silently switch estimators.

`fit-proposal.json` records the fitting-only proposal; `calibration.json` records all 30 measurements, source hashes and holdout evaluation. The 5% tolerance was not changed after inspecting holdouts.

## Reproduce without running OPALX

From the evaluator checkout, choose fresh output names (existing different calibration files are never overwritten):

```bash
py="$HOME/semester-project/opalx-simulations/.venv/bin/python"
ref="$HOME/semester-project/opalx-simulations/FODO-no-spacecharge-1cell/for_benchmarking"
export PYTHONPATH="$HOME/semester-project/evaluator${PYTHONPATH:+:$PYTHONPATH}"
"$py" baselines/fodo-physics-v2/calibrate_emittance.py fit "$ref/runs/fodo-10000" \
  --reference-root "$ref" --output /tmp/fodo-fit-new.json
"$py" baselines/fodo-physics-v2/calibrate_emittance.py evaluate "$ref/runs/fodo-10000" \
  --reference-root "$ref" --proposal /tmp/fodo-fit-new.json --output /tmp/fodo-calibration-new.json
```

If raw statistics are missing, stop: do not substitute benchmark data. The archived independent `case.in` decks, command records and pinned image can reproduce the simulations in fresh directories, but regenerating outputs is a new calibration observation and must retain its own hashes and report. Existing `report.json` and raw results must remain unchanged.
