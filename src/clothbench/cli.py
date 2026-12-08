"""Command line interface: ``run``, ``scenes`` and ``validate``."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path, PureWindowsPath

import numpy as np

from . import __version__
from .bench import ConfigError, RunConfig, run_benchmark
from .mesh import expected_spring_counts
from .metrics import (
    METRICS_FILENAME,
    REPORT_FILENAME,
    SUMMARY_FILENAME,
    TIMING_FILENAME,
    build_summary,
    write_metrics_csv,
    write_summary_json,
    write_timing_csv,
)
from .operators import SystemError
from .policy import PolicyError, policy_names
from .report import render_report
from .scene import (
    SceneError,
    builtin_names,
    load_builtin,
    load_scene_text,
    resolve_scene,
)
from .solvers import DEFAULT_SOLVERS, SOLVERS, SolveOptions, SolverError, get_solver
from .stepper import build_cloth, build_rhs, initial_state


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clothbench",
        description="Benchmark iterative solvers on an implicit mass-spring cloth.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run = subparsers.add_parser(
        "run", help="run all solvers and write metrics.csv, timing.csv, summary.json and report.html"
    )
    run.add_argument("--scene", default=None, metavar="NAME|PATH", help="built-in scene name or TOML path (default: hanging)")
    run.add_argument("--scene-file", default=None, metavar="PATH", help="explicit TOML scene file")
    run.add_argument("--frames", type=int, default=None, help="override the scene's frame count")
    run.add_argument("--out", default="out", metavar="DIR", help="output directory (default: out)")
    run.add_argument(
        "--solvers",
        default=",".join(DEFAULT_SOLVERS),
        help="comma-separated solver names: " + ", ".join(SOLVERS),
    )
    run.add_argument("--tol", type=float, default=1e-6, help="relative residual tolerance (default: 1e-6)")
    run.add_argument("--max-iter", type=int, default=None, help="iteration cap (default: 4 x vertices)")
    run.add_argument("--omega", type=float, default=1.5, help="SOR relaxation factor in (0, 2) (default: 1.5)")
    run.add_argument(
        "--start-mode",
        choices=("cold", "warm", "both"),
        default="cold",
        help="initial guess: current positions (cold), extrapolation (warm), or both",
    )
    run.add_argument("--policy", choices=policy_names(), default="residual", help="iteration budget policy")
    run.add_argument(
        "--policy-iterations",
        type=int,
        default=100,
        help="iteration count for --policy fixed (default: 100)",
    )
    run.add_argument(
        "--dense-limit",
        type=int,
        default=700,
        help="compute the dense reference only when free DOFs <= this limit; 0 disables (default: 700)",
    )
    run.add_argument("--report-name", default=REPORT_FILENAME, help="report file name (default: report.html)")
    run.set_defaults(handler=cmd_run)

    scenes = subparsers.add_parser("scenes", help="list the bundled scene configurations")
    scenes.add_argument("--json", action="store_true", help="print machine-readable JSON")
    scenes.set_defaults(handler=cmd_scenes)

    validate = subparsers.add_parser(
        "validate", help="run numerical and determinism self-checks"
    )
    validate.set_defaults(handler=cmd_validate)

    return parser


def _parse_solvers(spec: str) -> tuple[str, ...]:
    names = tuple(part.strip() for part in spec.split(",") if part.strip())
    if not names:
        raise ConfigError("--solvers must name at least one solver")
    return names


def _start_modes(value: str) -> tuple[str, ...]:
    return ("cold", "warm") if value == "both" else (value,)


def _report_path(out_dir: Path, name: str) -> Path:
    """Resolve ``--report-name`` as a plain file directly inside ``--out``."""
    if (
        not name
        or name in (".", "..")
        or "/" in name
        or "\\" in name
        or Path(name).is_absolute()
        or PureWindowsPath(name).drive
    ):
        raise ConfigError(
            f"--report-name must be a plain file name inside --out, got {name!r}"
        )
    return out_dir / name


def _summary_line(result) -> str:
    rows = [
        f"{'solver':<22} {'frames':>5}  converged    iters mean/max   max rel res   dense max err"
    ]
    for variant in result.variants:
        frames = variant.frames
        converged = sum(1 for metric in frames if metric.converged)
        iterations = [float(metric.iterations) for metric in frames]
        mean_iterations = sum(iterations) / len(iterations) if iterations else 0.0
        max_iterations = max(iterations) if iterations else 0.0
        max_rel = max((metric.rel_residual for metric in frames), default=0.0)
        dense = [
            metric.dense_max_abs_error
            for metric in frames
            if metric.dense_max_abs_error is not None
        ]
        dense_text = f"{max(dense):.3e}" if dense else "—"
        label = f"{variant.solver} ({variant.start_mode})"
        rows.append(
            f"{label:<22} {len(frames):>5}  {converged:>3}/{len(frames):<3}  "
            f"{mean_iterations:>7.1f}/{max_iterations:<7.0f}  {max_rel:>12.3e}  {dense_text:>13}"
        )
    return "\n".join(rows)


def cmd_run(args: argparse.Namespace) -> int:
    scene = resolve_scene(args.scene, args.scene_file)
    frames = scene.frames if args.frames is None else args.frames
    config = RunConfig(
        frames=frames,
        solvers=_parse_solvers(args.solvers),
        tolerance=args.tol,
        max_iterations=args.max_iter,
        omega=args.omega,
        start_modes=_start_modes(args.start_mode),
        policy=args.policy,
        policy_iterations=args.policy_iterations,
        dense_limit=args.dense_limit,
    )
    print(f"scene: {scene.describe()}")
    print(
        f"run: {frames} frames, tol={config.tolerance:g}, "
        f"policy={config.policy}, start={','.join(config.start_modes)}, "
        f"solvers={','.join(config.solvers)}"
    )

    result = run_benchmark(scene, config)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    metrics_path = out_dir / METRICS_FILENAME
    timing_path = out_dir / TIMING_FILENAME
    summary_path = out_dir / SUMMARY_FILENAME
    report_path = _report_path(out_dir, args.report_name)

    write_metrics_csv(result, metrics_path)
    write_timing_csv(result, timing_path)
    write_summary_json(build_summary(result), summary_path)
    report_path.write_text(render_report(result), encoding="utf-8", newline="\n")

    print()
    print(_summary_line(result))
    print()
    for path in (metrics_path, timing_path, summary_path, report_path):
        print(f"wrote {path}")

    for variant in result.variants:
        if not variant.converged:
            print(
                f"warning: {variant.label} did not meet tol={config.tolerance:g} on every frame; "
                "it is marked converged=false in summary.json",
                file=sys.stderr,
            )
    return 0


def cmd_scenes(args: argparse.Namespace) -> int:
    scenes = [load_builtin(name) for name in builtin_names()]
    if args.json:
        print(json.dumps([scene.to_dict() for scene in scenes], indent=2, sort_keys=True))
        return 0
    header = (
        f"{'name':<10} {'grid':>8} {'dt':>6} {'frames':>6} {'damping':>8} "
        f"{'struct':>7} {'shear':>7} {'bend':>7} {'pins':>5}"
    )
    print(header)
    print("-" * len(header))
    for scene in scenes:
        print(
            f"{scene.name:<10} {scene.rows:>3}x{scene.cols:<4} {scene.dt:>6g} {scene.frames:>6} "
            f"{scene.damping:>8g} {scene.k_structural:>7g} {scene.k_shear:>7g} "
            f"{scene.k_bending:>7g} {len(scene.pins):>5}"
        )
    return 0


_VALIDATION_SCENE = """
name = "validate-10x10"
grid = [10, 10]
spacing = 0.04
vertex_mass = 0.02
gravity = [0.0, -9.81, 0.0]
dt = 0.01
frames = 1
damping = 0.05

[stiffness]
structural = 500.0
shear = 150.0
bending = 40.0

[pins]
vertices = [[0, 0], [0, 9]]
"""


def _check_builtin_scenes() -> str:
    names = builtin_names()
    if len(names) < 3:
        raise AssertionError(f"expected at least 3 built-in scenes, found {len(names)}")
    for name in names:
        scene = load_builtin(name)
        cloth = build_cloth(scene)
        counts = cloth.mesh.spring_counts()
        expected = expected_spring_counts(scene.rows, scene.cols)
        if counts != expected:
            raise AssertionError(f"{name}: spring counts {counts} != {expected}")
    return f"{len(names)} scenes: {', '.join(names)}"


def _check_operator() -> str:
    scene = load_scene_text(_VALIDATION_SCENE, source="validation")
    cloth = build_cloth(scene)
    system = cloth.system
    n = system.n_free * 3
    vector = np.sin(np.arange(n, dtype=np.float64) * 0.37).reshape(system.n_free, 3)
    other = np.cos(np.arange(n, dtype=np.float64) * 0.11).reshape(system.n_free, 3)
    applied = system.apply(vector)
    dense = system.dense_matrix()
    dense_applied = (dense @ vector.reshape(-1)).reshape(system.n_free, 3)
    diff = float(np.max(np.abs(applied - dense_applied)))
    scale = max(float(np.max(np.abs(dense_applied))), 1e-300)
    if diff > 1e-10 * scale:
        raise AssertionError(f"matvec and dense matrix differ by {diff:.3e}")
    if not system.check_symmetric():
        raise AssertionError("assembled matrix is not symmetric")
    try:
        np.linalg.cholesky(dense)
    except np.linalg.LinAlgError as exc:
        raise AssertionError(f"assembled matrix is not positive definite: {exc}") from exc
    lhs = float(np.sum(vector * system.apply(other)))
    rhs = float(np.sum(other * applied))
    if abs(lhs - rhs) > 1e-10 * max(abs(lhs), abs(rhs), 1e-300):
        raise AssertionError("operator is not symmetric in the vector inner product")
    return f"{system.n_free} free vertices, {system.n_dof} DOFs, SPD and symmetric"


def _check_cg_vs_dense() -> str:
    scene = load_scene_text(_VALIDATION_SCENE, source="validation")
    cloth = build_cloth(scene)
    x, v = initial_state(cloth)
    rhs = build_rhs(cloth, x, v)
    options = SolveOptions(tolerance=1e-12, max_iterations=3000)
    result = get_solver("cg").solve(cloth.system, rhs, x[cloth.system.free_vertices].copy(), options)
    reference = np.linalg.solve(cloth.system.dense_matrix(), rhs.reshape(-1)).reshape(
        cloth.system.n_free, 3
    )
    error = float(np.max(np.abs(result.solution - reference)))
    if not result.converged:
        raise AssertionError(f"CG did not converge (rel residual {result.rel_residual:.3e})")
    if error > 1e-8:
        raise AssertionError(f"CG differs from the dense solution by {error:.3e} > 1e-8")
    return f"max |CG - dense| = {error:.3e} on a 10x10 grid"


def _check_pins() -> str:
    scene = load_scene_text(_VALIDATION_SCENE, source="validation")
    config = RunConfig(frames=3, solvers=("cg",), tolerance=1e-8, dense_limit=0)
    result = run_benchmark(scene, config)
    drift = max(metric.pin_drift for metric in result.variants[0].frames)
    if drift > 1e-12:
        raise AssertionError(f"pinned vertices moved by {drift:.3e} > 1e-12")
    return f"max pin drift after 3 frames = {drift:.1e}"


def _check_determinism() -> str:
    text = """
name = "determinism"
grid = [6, 6]
spacing = 0.04
vertex_mass = 0.02
gravity = [0.0, -9.81, 0.0]
dt = 0.01
frames = 3
damping = 0.05

[stiffness]
structural = 500.0
shear = 150.0
bending = 40.0

[pins]
vertices = [[0, 0], [0, 5]]
"""
    scene = load_scene_text(text, source="determinism")
    config = RunConfig(frames=3, solvers=("jacobi", "cg"), dense_limit=0)
    payloads = []
    with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
        for directory in (first, second):
            result = run_benchmark(scene, config)
            path = Path(directory) / METRICS_FILENAME
            write_metrics_csv(result, path)
            payloads.append(path.read_bytes())
    if payloads[0] != payloads[1]:
        raise AssertionError("metrics.csv differs between two identical runs")
    return f"metrics.csv byte-identical ({len(payloads[0])} bytes)"


def cmd_validate(args: argparse.Namespace) -> int:
    del args
    checks = (
        ("bundled scenes load and match expected topology", _check_builtin_scenes),
        ("operator is symmetric and SPD", _check_operator),
        ("CG matches the dense direct solve", _check_cg_vs_dense),
        ("pinned vertices do not drift", _check_pins),
        ("metrics.csv is deterministic", _check_determinism),
    )
    print("clothbench validate")
    failures = 0
    for name, check in checks:
        try:
            detail = check()
        except Exception as exc:  # noqa: BLE001 - a validation report must list every failure
            failures += 1
            print(f"FAIL  {name}: {exc}")
        else:
            print(f"PASS  {name} — {detail}")
    print()
    if failures:
        print(f"{failures} check(s) failed", file=sys.stderr)
        return 1
    print(f"all {len(checks)} checks passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except (SceneError, SolverError, PolicyError, ConfigError, SystemError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
