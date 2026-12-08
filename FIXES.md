# Fix log

## Round 1 — correctness review

### B1: solver timings included diagnostics (high)

`solve_ms` was measured around the whole `step()` call, so it included `build_rhs` and the
default dense reference solve (cached Cholesky plus triangular solves). The first variant
also paid the one-time factorisation.

- `StepOutcome` now carries `solve_ms`, measured only around `solver.solve`.
- `bench._run_variant` uses that value; the right-hand side and dense diagnostics stay
  outside the timed region.
- README and `BUILD.md` describe the timed region, and a test injects 0.25 s sleeps into
  `build_rhs` and `dense_solve` and asserts the recorded solve time excludes both.

Verification: `python -m pytest -q tests/test_bench.py -k timing` and
`python -m clothbench run --scene hanging --frames 30 --solvers cg --out cfg-dense` vs
`--dense-limit 0` (median `solve_ms` 1.459 ms vs 1.402 ms on this machine).

### B2: non-UTF-8 scene file crashed with a traceback (medium)

`Path.read_text(encoding="utf-8")` raised an uncaught `UnicodeDecodeError`.

- `load_scene_file` catches `UnicodeError` and raises `SceneError` with a "not valid UTF-8"
  message, which `main` turns into `error: ...` and exit code 2.
- Tests cover the scene loader and the CLI invocation.

Verification: `python -m pytest -q tests/test_scene.py tests/test_cli.py -k utf8`.

### B3: policy budgets exceeded `--max-iter` (medium)

`AdaptiveRestartPolicy` floored the budget at 8 even when `--max-iter` was smaller, and
`FixedIterationsPolicy` ignored the run cap, while `summary.json` displayed the cap.

- Both policies now clamp their budget to `request.max_iterations` (and adaptive also to its
  own cap); the 8-iteration floor cannot exceed either bound.
- Tests assert the clamped values and a CLI run with `--max-iter 2 --policy adaptive`
  records two iterations per frame and reports `run.max_iterations = 2`.

Verification: `python -m pytest -q tests/test_policy.py tests/test_cli.py -k "adaptive or fixed"`.

### T2: recorded test failures

The review's failing commands were the three defects above. After the fixes the full suite
passes.

Verification: `python -m pytest -q` → **121 passed**.

### Other review notes addressed

- CG/PCG residual documentation now says they report the recurrence residual; the dense
  reference is described as a cached Cholesky solve in the report and README.
- Removed duplicated diagonal/colour computation in `build_system`; `FreeSystem` owns them.
- CLI summary header labels the frame-count column as `frames`.
- `report.html`, `summary.json` and `timing.csv` use LF endings on all platforms;
  `--report-name` is restricted to a plain file name inside `--out` (tested).
- Added an SVG well-formedness test, so the `BUILD.md` claim is backed by the suite.

Verification: `python -m pytest -q`, `python -m clothbench validate`,
`python -m clothbench run --scene hanging --frames 120 --out out`.
