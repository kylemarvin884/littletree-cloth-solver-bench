# Build and verification log

This file records the commands used to build and verify the project, the observed results,
and the known limitations. Numbers are from the machine described below and are not promises
about other hardware.

## Environment

- OS: Windows 10.0.26300 (x64)
- Python: 3.14.7
- NumPy: 2.5.2
- pytest: 9.1.1
- setuptools: 78.1.0

## Build and test commands

### 1. Editable install

```bash
python -m pip install --no-build-isolation -e .
```

Result: exit code 0, `clothbench 1.0.0` on the console script. Installing without build
isolation avoids any network access beyond the already-installed setuptools.

### 2. Test suite

```bash
python -m pytest -q
```

Result: **121 passed in 22.56 s** (exit code 0). The suite covers:

- mesh spring counts and independent-set five-colouring;
- TOML validation and every documented error path;
- operator symmetry, positive definiteness, matvec/dense agreement and the dense solve
  against `numpy.linalg.solve` (≤ 1e-11);
- each solver's convergence, truthfulness of the reported residual, and matvec accounting;
- CG on a 10×10 grid within 1e-8 of `numpy.linalg.solve`;
- 20×20 hanging: CG iteration count at least 4× below Jacobi with all frames converged;
- 120-frame pin invariance (≤ 1e-12);
- monotone mechanical energy on the damped `drape` scene (tolerance 1e-9);
- policy behaviour and runtime registration of solvers/policies;
- byte-identical `metrics.csv`, strict JSON (no NaN/Infinity) and explicit `converged=false`;
- report self-containment, SVG/XML well-formedness, and HTML escaping of hostile names;
- solve timings exclude right-hand-side assembly and the dense reference;
- non-UTF-8 scene files fail with a clean CLI error; `--report-name` stays inside `--out`;
- every policy budget is clamped to `--max-iter`;
- CLI exit codes for invalid invocations.

### 3. Numerical self-check

```bash
clothbench validate
```

Result: exit code 0, wall time 0.40 s.

```
PASS  bundled scenes load and match expected topology — 3 scenes: drape, flag, hanging
PASS  operator is symmetric and SPD — 98 free vertices, 294 DOFs, SPD and symmetric
PASS  CG matches the dense direct solve — max |CG - dense| = 1.366e-14 on a 10x10 grid
PASS  pinned vertices do not drift — max pin drift after 3 frames = 0.0e+00
PASS  metrics.csv is deterministic — metrics.csv byte-identical (945 bytes)
all 5 checks passed
```

### 4. Documented quickstart

```bash
clothbench run --scene hanging --frames 120 --out out/
```

Result: exit code 0 in **5.92 s** wall time. All five solvers reached the 1e-6 tolerance on
all 120 frames:

| Solver | Converged frames | Iterations mean / max | Max rel. residual | Max dense error |
| --- | --- | --- | --- | --- |
| jacobi | 120/120 | 138.1 / 284 | 1.000e-06 | 1.118e-06 |
| gs | 120/120 | 73.6 / 147 | 9.984e-07 | 9.427e-07 |
| sor | 120/120 | 26.7 / 48 | 9.995e-07 | 4.091e-07 |
| cg | 120/120 | 15.7 / 24 | 9.994e-07 | 6.746e-07 |
| pcg | 120/120 | 15.5 / 23 | 9.986e-07 | 5.971e-07 |

Pin drift was `0` on every frame. `metrics.csv` (80,981 bytes), `timing.csv`,
`summary.json` and `report.html` (115,330 bytes) were written.

### 5. Determinism

```bash
clothbench run --scene hanging --frames 120 --out tmp/second
cmp out/metrics.csv tmp/second/metrics.csv
cmp out/report.html tmp/second/report.html
```

Result: both files byte-identical; the second run took 5.95 s. `summary.json` and
`timing.csv` intentionally contain wall-clock data and are not compared.

### 6. 20×20 CG vs Jacobi (acceptance criterion)

An in-memory 20×20 `hanging` scene (two top corners pinned), 5 frames, tolerance 1e-6:

```
jacobi iterations [259, 285, 300, 310, 317]  (all converged)
cg     iterations [ 20,  22,  23,  23,  24]  (all converged)
```

CG uses roughly 13× fewer iterations in this measurement; the test asserts
`max(cg) * 4 < min(jacobi)`.

### 7. Clean-environment check

A fresh virtual environment was created with `--system-site-packages` (so only the
already-installed NumPy and pytest were available), the package was installed with
`python -m pip install --no-build-isolation -e .`, and both entry points were exercised from
an unrelated temporary working directory:

```bash
python -m venv .venv-check --system-site-packages
.venv-check/Scripts/python -m pip install --no-build-isolation -e .
cd <temporary directory>
.venv-check/Scripts/clothbench run --scene hanging --frames 5 --out check-out
.venv-check/Scripts/python -m clothbench scenes
```

Both commands succeeded and produced the expected four output files. No network access was
required at runtime.

### 8. Startup smoke of the alternative modes

```bash
clothbench scenes
clothbench run --scene drape --frames 4 --solvers cg --start-mode both \
  --policy fixed --policy-iterations 6 --dense-limit 0 --out tmp/both
```

Result: exit code 0; both cold and warm rows were written, six iterations were recorded per
frame, and each non-converged variant was reported with `converged=false` and a warning on
stderr (as designed for the fixed-iteration policy).

## Acceptance criteria mapping

| Criterion | Result |
| --- | --- |
| `run --scene hanging --frames 120` under 30 s, all outputs, non-converged solvers flagged | 5.92 s; all outputs written; flags implemented and tested |
| pytest green; pin drift ≤ 1e-12 after 120 frames | 121 passed; drift exactly 0 |
| Damped scene energy non-increasing (1e-9) | passed for CG and Jacobi over 120 frames |
| CG vs `numpy.linalg.solve` ≤ 1e-8 on 10×10 | 1.366e-14 (validate), test covers it |
| CG iterations well below Jacobi on 20×20 | 20–24 vs 259–317 |
| Two identical runs produce byte-identical `metrics.csv` | verified, including `report.html` |
| Only NumPy and pytest needed; no runtime network | verified in a fresh environment; no network code |

## Known limitations

- The implicit operator uses a linearised, isotropic spring Laplacian (`k` on all three
  components) rather than the exact direction-dependent spring Hessian. This is a benchmark
  simplification: it keeps `A` constant and SPD, but it is not the most accurate cloth model.
- No self-collision, friction, StVK/co-rotational bending, GPU backend or animation playback.
- Scenes are limited to 4096 vertices and 100,000 frames; the dense reference is computed only
  when the free system has at most `--dense-limit` degrees of freedom (700 by default).
- Gauss-Seidel and SOR update five independent colour classes per sweep, so one iteration
  costs five matvecs. Iteration counts are therefore not identical to a lexicographic sweep;
  `matvecs` is reported so cost can be normalised.
- Wall-clock timings depend on the machine, the BLAS build and CPU scheduling; they are
  reported only for the local run and excluded from the deterministic report.
- The `Policy` interface controls per-frame solver budgets/restarts only. It is not a learned
  solver, and no model is trained or evaluated.
