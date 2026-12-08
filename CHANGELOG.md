# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-08

### Added

- Regular-grid mass-spring cloth with structural, shear and bending springs, configurable
  stiffness, mass, damping, gravity and pinned vertices, generated deterministically.
- Implicit Euler integration with a matrix-free spring operator and Dirichlet pin handling;
  one symmetric-positive-definite system per frame.
- Iterative solvers behind one interface: Jacobi, Gauss-Seidel (five-colour sweeps), SOR, CG
  and Jacobi-preconditioned CG, with cold and warm starts.
- Per-frame metrics: iterations, matvecs, relative residual, dense direct-solve error, pin
  drift, kinetic/elastic/potential/total mechanical energy.
- TOML scene definitions and three bundled scenes: `hanging`, `drape`, `flag`.
- CLI subcommands: `run` (CSV + JSON + self-contained HTML report), `scenes` and `validate`.
- Deterministic `metrics.csv` (no timestamps, LF endings), `timing.csv`, `summary.json` with
  explicit `converged` flags, and an inline-CSS/JS-free HTML report with four SVG charts.
- Policy plug-in point with three non-learned baselines: residual-triggered, fixed iteration
  count and adaptive restart.
- Runtime registration APIs for custom solvers and policies.
- 121 pytest tests covering topology, validation, SPD/dense agreement, solver accounting,
  CG-vs-Jacobi iteration counts, 120-frame pin invariance, monotone damped energy, policy
  behaviour, CSV determinism, report escaping and the CLI.
- GitHub Actions CI on Python 3.11, 3.12 and 3.13, README, CONTRIBUTING, SECURITY, MIT
  license and committed report snapshots under `site/` and `docs/`.

### Fixed

- `solve_ms` now times only the solver call; right-hand-side assembly and the dense
  reference solve are excluded, so solver timings are comparable across variants.
- Non-UTF-8 scene files raise a clean `SceneError` (CLI exit 2) instead of a traceback.
- Every policy budget, including the adaptive floor and fixed iteration count, is clamped
  to `--max-iter`, matching the value shown in `summary.json`.
- Report, summary and timing files use LF endings on every platform, and `--report-name`
  cannot escape `--out`.
- Documentation now distinguishes recomputed residuals (Jacobi/GS/SOR) from recurrence
  residuals (CG/PCG) and describes the dense reference as a cached Cholesky solve.
