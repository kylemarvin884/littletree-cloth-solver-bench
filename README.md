# Cloth Solver Bench

**A deterministic, offline benchmark for iterative solvers on an implicit mass-spring cloth.**
One command runs Jacobi, Gauss-Seidel, SOR, CG and Jacobi-preconditioned CG over the same
cloth scene and writes per-frame metrics, a JSON summary and a self-contained HTML report.

## Why this exists

Implicit cloth simulation needs one symmetric-positive-definite solve per frame. Papers and
engines report "12 iterations to converge", but that number means nothing unless the scene,
time step, stiffness, tolerance, initial guess and per-iteration cost are the same. This tool
fixes all of them, records the numbers that can expose a bad result (true error against a
dense direct solve, pinned-point drift, mechanical energy) and gives custom or learned
solvers a documented plug-in point so they can be compared on the same ruler.

It is deliberately **not** a reproduction of any learned-optimizer paper: no model is trained,
no external service is contacted, and no paper metric is quoted.

## Features

- Regular-grid mass-spring cloth with structural, shear and bending springs, configurable
  stiffness, mass, damping, gravity and pinned vertices.
- Implicit Euler with a matrix-free spring operator and Dirichlet pin handling; one SPD
  system per frame.
- Five solvers behind one interface: Jacobi, Gauss-Seidel, SOR, CG and PCG (Jacobi
  preconditioner), with cold or warm starts.
- Per-frame metrics: iterations, matvecs, relative residual, dense direct-solve error,
  pin drift, kinetic/elastic/potential/total mechanical energy.
- TOML scenes and three bundled scenes (`hanging`, `drape`, `flag`).
- `run`, `scenes` and `validate` subcommands.
- Deterministic `metrics.csv` (byte-identical across runs, no timestamps), `summary.json`
  and a single-file `report.html` with inline CSS/SVG and no JavaScript.
- Policy plug-in point plus three non-learned baselines: residual-triggered, fixed iteration
  count and adaptive restart.
- 121 pytest tests, a numerical self-check command and GitHub Actions CI.

## Requirements

- Python 3.11 or newer
- NumPy (the only runtime dependency)
- No network access, GPU, API keys or external services at runtime

## Install

From a clean checkout:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
python -m pip install -e .
```

For development:

```bash
python -m pip install -e . pytest
```

## Quickstart

```bash
python -m pytest
clothbench scenes
clothbench validate
clothbench run --scene hanging --frames 120 --out out
```

Open `out/report.html` in a browser. The run writes:

| File | Contents |
| --- | --- |
| `out/metrics.csv` | Deterministic per-frame metrics for every solver/start-mode |
| `out/timing.csv` | Wall-clock time of the solver call only (machine-dependent, not reproducible) |
| `out/summary.json` | Aggregated statistics and explicit `converged` flags |
| `out/report.html` | Standalone report: tables plus four inline SVG charts |

A committed snapshot of the default `hanging` report is in
[`site/index.html`](site/index.html) (mirrored at
[`docs/report-hanging.html`](docs/report-hanging.html)).

## Usage

### List the bundled scenes

```bash
clothbench scenes
clothbench scenes --json
```

### Run a benchmark

```bash
clothbench run --scene hanging --frames 120 --out out
clothbench run --scene drape --solvers cg,jacobi --start-mode both --out out/drape
clothbench run --scene-file my-scene.toml --frames 60 --policy fixed --policy-iterations 40 --out out/custom
```

`run` options:

| Option | Default | Meaning |
| --- | --- | --- |
| `--scene NAME\|PATH` | `hanging` | Bundled scene name or path to a TOML file |
| `--scene-file PATH` | — | Explicit scene file (mutually exclusive with `--scene`) |
| `--frames N` | scene value | Override the number of simulated frames |
| `--out DIR` | `out` | Output directory |
| `--solvers LIST` | `jacobi,gs,sor,cg,pcg` | Comma-separated solver names |
| `--tol X` | `1e-6` | Stop when `||r||₂ / ||b||₂ ≤ X` (must be > 0) |
| `--max-iter N` | `4 × vertices` | Per-frame iteration cap |
| `--omega X` | `1.5` | SOR relaxation factor, `0 < X < 2` |
| `--start-mode {cold,warm,both}` | `cold` | Current positions, linear extrapolation, or both |
| `--policy {residual,fixed,adaptive}` | `residual` | Per-frame budget policy |
| `--policy-iterations N` | `100` | Iteration count for `--policy fixed` |
| `--dense-limit N` | `700` | Compute the dense reference when free DOFs ≤ N; `0` disables |
| `--report-name NAME` | `report.html` | Report file name |

A solver that does not reach the tolerance is not an error: it is reported with
`converged=false` in `summary.json` and `metrics.csv`, and the CLI prints a warning.

### Validate the numerics

```bash
clothbench validate
```

The command checks the bundled scenes, symmetry and positive definiteness of the assembled
operator, CG against a dense direct solve on a 10×10 grid, pin invariance over several
frames, and byte-level determinism of `metrics.csv`.

### Custom solvers and policies (Python)

The CLI reads names from two process-local registries:

```python
from clothbench.solvers import SolveOptions, SolveResult, get_solver, register_solver
from clothbench.bench import RunConfig, run_benchmark
from clothbench.scene import load_builtin


class WrappedCG:
    """A new solver name that delegates to CG; replace the body with your method."""

    name = "my-solver"

    def __init__(self) -> None:
        self._inner = get_solver("cg")

    def solve(self, system, b, x0, options: SolveOptions) -> SolveResult:
        return self._inner.solve(system, b, x0, options)


register_solver(WrappedCG())
result = run_benchmark(load_builtin("hanging"), RunConfig(frames=10, solvers=("my-solver",)))
```

Register the solver **before** building the CLI parser or calling `run_benchmark`. A solver
needs only a `name` and a `solve(system, b, x0, options) -> SolveResult` method; the
`SolveResult` fields are `solution`, `iterations`, `matvecs`, `rel_residual`, `converged`,
`finite` and `history`. `system.apply(y)` is the only operator a solver needs.

Policies decide a frame's budget and are called once per frame:

```python
from clothbench.policy import PolicyFeedback, PolicyRequest, register_policy
from clothbench.solvers import SolveOptions


class OneExtraIteration:
    name = "extra"

    def plan(self, request: PolicyRequest) -> SolveOptions:
        return SolveOptions(request.tolerance, request.max_iterations, request.omega)

    def observe(self, feedback: PolicyFeedback) -> None:
        pass


register_policy("extra", lambda *, max_iterations, fixed_iterations, **_: OneExtraIteration())
```

(A `Policy` instance is created once per solver/start-mode run, so stateful policies are
fine.)

## Scene format

Scenes are TOML documents. All keys are required and unknown keys are rejected:

```toml
name = "hanging"          # [A-Za-z0-9][A-Za-z0-9_.-]{0,63}
grid = [12, 12]           # [rows, cols], each 2..64, at most 4096 vertices
spacing = 0.04            # rest spacing, > 0 and <= 1
vertex_mass = 0.02        # mass per vertex, > 0
gravity = [0.0, -9.81, 0.0]
dt = 0.01                 # time step, > 0 and <= 0.1
frames = 120              # default frame count, 1..100000
damping = 0.02            # stiffness-proportional damping beta, >= 0

[stiffness]
structural = 500.0        # each >= 0 and <= 1e7
shear = 150.0
bending = 40.0

[pins]
vertices = [[0, 0], [0, 11]]   # [row, col] pairs; may be empty, must be unique and in range
```

Row 0 is the top edge; gravity pulls towards negative `y`. Springs are generated
deterministically from the grid: axis-aligned structural springs, both diagonals as shear
springs, and two-step axis-aligned bending springs. All rest lengths come from the initial
grid.

## How the numbers are defined

With vertex mass `m`, time step `dt`, damping `beta`, mass matrix `M = m I`, and the
weighted spring Laplacian

```
(K x)_i = sum_j k_ij (x_i - x_j)      (k_ij is the stiffness of the spring between i and j)
```

each frame solves the SPD system

```
A x = b,    A = M/dt² + (1 + beta/dt) K,
b = A x_n + M v_n/dt + f(x_n) + M g
```

restricted to the unpinned vertices. Pinned rows and columns are removed (Dirichlet
conditions), so `A` stays symmetric positive definite; pinned positions are never updated.

- **Relative residual**: `||b − A x||₂ / ||b||₂`, recomputed after each update by Jacobi
  and GS/SOR; CG/PCG report their recurrence residual (the tests cross-check it against a
  fresh recomputation). The tolerance applies to this quantity.
- **Dense error**: maximum absolute difference between the iterative solution and the dense
  Cholesky/direct solve of the same `A` and `b`. It is computed only when the free system has
  at most `--dense-limit` degrees of freedom, and checked against `numpy.linalg.solve` by
  `clothbench validate` and the test suite.
- **Pin drift**: maximum Euclidean displacement of any pinned vertex from its initial
  position. It is zero by construction; the metric exists to catch regressions.
- **Mechanical energy**: kinetic `½ m Σ|v|²`, elastic `Σ ½ k (|d| − L0)²`, gravitational
  `−m g · Σx`, and their sum.
- **Iterations vs. matvecs**: Jacobi and CG/PCG perform one matvec per iteration. GS/SOR use
  a five-colour (independent-set) ordering so each colour updates in place with vectorised
  NumPy; one reported iteration is one full sweep, which costs five matvecs. `matvecs` is
  reported so iteration counts can be cost-normalised.
- **Start modes**: cold uses the current positions; warm uses the linear extrapolation
  `2x_n − x_{n−1}` (frame 1 is always cold).

## Determinism and timings

`metrics.csv` contains no timestamps and uses LF line endings; two identical commands produce
byte-identical files. `report.html`, `summary.json` and `timing.csv` also use LF line endings,
so determinism does not depend on the platform's newline convention. Wall-clock times are
inherently machine-dependent, so they live only in `timing.csv` and the `timing` section of
`summary.json`; the HTML report deliberately omits them. `solve_ms` times the solver call
alone: building the right-hand side and the optional dense reference solve are excluded, so
variants are comparable.

## Project layout

```
pyproject.toml
src/clothbench/
  mesh.py        grid topology, colours, spring rest lengths
  scene.py       TOML parsing and validation
  operators.py   matrix-free SPD system, diagonal, dense reference
  solvers.py     Jacobi, GS, SOR, CG, PCG and solver registration
  stepper.py     implicit-Euler step, forces, energies, pin drift
  policy.py      Policy protocol, three baseline policies, registration
  bench.py       per-frame orchestration and RunConfig
  metrics.py     CSV/JSON writers and the summary
  report.py      self-contained HTML/SVG report
  cli.py         run / scenes / validate
  scenes/        hanging.toml, drape.toml, flag.toml
tests/           121 tests (unit, numerical and end-to-end)
site/index.html  committed report snapshot (GitHub Pages friendly)
docs/            report snapshot for direct viewing
.github/workflows/ci.yml
```

## Testing

```bash
python -m pytest -q
```

The suite covers mesh counts and colour independence, scene validation and error paths,
operator symmetry/SPD and dense agreement, every solver's residual and cost accounting,
CG-vs-Jacobi iteration counts on a 20×20 mesh, 120-frame pin invariance, monotone energy on
the damped scene, policy behaviour, CSV determinism, report escaping/self-containment and
the CLI.

## Limitations

- The implicit operator uses the **linearised, isotropic spring Laplacian** (`k` applied to
  all three components rather than the exact direction-dependent spring Hessian). This is a
  documented benchmark simplification that keeps `A` constant and SPD; it is not the most
  accurate cloth model.
- No self-collision, friction, StVK/co-rotational bending, GPU backend or real-time
  rendering. Bending is a two-step spring, not an angle constraint.
- Scenes are small by design (at most 4096 vertices) and the dense reference is computed only
  below the configured DOF limit. Timing numbers are not comparable across machines.
- GS/SOR are implemented as five-colour sweeps for vectorisation; iteration counts are not
  identical to a lexicographic sweep, which is why matvec counts are reported.
- The `Policy` interface controls solver budgets and restarts only. It is not a learned
  solver, and this project does not train or evaluate any model.

## License

MIT. See [LICENSE](LICENSE).
