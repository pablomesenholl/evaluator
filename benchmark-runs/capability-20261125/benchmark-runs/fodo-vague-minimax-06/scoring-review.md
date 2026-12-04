# fodo-vague-minimax-06

- **Verdict:** physics pass (9 primary checks, FODO physics v2); end-to-end success.
- **Mapping:** automatic mapper rejects parent-level analysis layout (mapping-error.txt);
  `artifacts.json` explicitly records manual origin. Separate reviewed mapping uses
  original shared analysis, nominal analytic curve and both jobs. Existing matching
  values transcribed with source hash; raw SDDS exported without conversion under
  `output/<run>/evaluator-review/`. Prompt/input identity and 37 nominal HDF5 dumps verified.
- **Parser:** 3 calls, 1 failure, 1 repair. Missing failed-parser file recovered verbatim
  from saved chat tool result with tool-call/message provenance; no evidence invented.
- **Telemetry:** incomplete usage; recorded input/output/cache-read
  1,476,265 / 430,958 / 72,567,795; native/launcher 6,749.235 / 6,408.915 s.
  Two tracking jobs timed, OPALX total 440.624 s.
- **Qualitative:** report leaves a systematic, timestep-independent optics residual
  unresolved; this qualification is retained despite passing the frozen acceptance bands.

Score: `../../fodo-vague-minimax-06.score.json`.

Analytical comparison covers the full 0–2 m cell. The reviewed archived agent mathematics supplies the exported endpoints; independent reference values were not used for extraction.

Lattice-input repairs: 1 parser + 0 other validation = 1; non-lattice repairs excluded.
