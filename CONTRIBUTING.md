# Contributing

Thanks for improving Cloth Solver Bench.

## Development setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
python -m pip install -e . pytest
python -m pytest -q
```

The only runtime dependency is NumPy. Do not add a dependency that requires network access at
runtime; the benchmark must stay offline and deterministic.

## What makes a good change

- **Determinism first.** `metrics.csv` must remain byte-identical for identical commands.
  Never add timestamps, random seeds, unordered iteration or locale-dependent formatting to
  deterministic outputs. Wall-clock numbers belong in `timing.csv`.
- **Same ruler.** Any new solver must implement the existing
  `solve(system, b, x0, options) -> SolveResult` contract, report iterations and matvecs
  truthfully, and stop on `||b − A x||₂ / ||b||₂ ≤ tolerance`.
- **No overclaiming.** Do not state speedups, accuracy or energy behaviour that a test or a
  committed measurement does not support. This project is not a paper reproduction.
- **Small, documented modules.** Follow the existing style; keep public functions typed and
  docstringed.

## Adding a scene

1. Add a TOML file under `src/clothbench/scenes/`. All keys are required; unknown keys are
   rejected by design.
2. Run `clothbench validate` (it loads every bundled scene and checks the topology).
3. If the scene becomes part of the documented defaults, mention it in `README.md`.

## Adding a solver

1. Implement a class with a `name: str` and
   `solve(self, system, b, x0, options: SolveOptions) -> SolveResult`.
2. Register it with `clothbench.solvers.register_solver` in your own code, or add it to the
   built-in `SOLVERS` registry if it belongs in the product.
3. Test it on a small 6×6 cloth: convergence at `1e-8`, truthful residual, matvec accounting,
   behaviour at `max_iterations=1`, and a non-finite guard.
4. Update `README.md` if it becomes a CLI option.

## Adding a policy

Implement the `Policy` protocol (`plan(request) -> SolveOptions`,
`observe(feedback) -> None`) and register it with
`clothbench.policy.register_policy`. Policies may not change the linear system, only the
budget/restart behaviour.

## Checklist before opening a pull request

- [ ] `python -m pytest -q` passes.
- [ ] `clothbench validate` passes.
- [ ] `clothbench run --scene hanging --frames 120 --out out` succeeds and
      `metrics.csv` matches a second run byte for byte.
- [ ] New or changed behaviour is covered by a deterministic test.
- [ ] `README.md` commands still work as written.
- [ ] No credentials, absolute local paths or generated caches are committed.

## Reporting issues

Include the command you ran, the scene TOML (or its name), the Python and NumPy versions, and
the relevant part of `summary.json`. Do not include secrets or private data; the tool has no
such inputs.
