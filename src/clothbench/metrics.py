"""Per-frame metrics, CSV writers and the deterministic JSON summary."""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from . import __version__
from .mesh import Mesh
from .scene import Scene

METRICS_FILENAME = "metrics.csv"
TIMING_FILENAME = "timing.csv"
SUMMARY_FILENAME = "summary.json"
REPORT_FILENAME = "report.html"

METRIC_COLUMNS = (
    "scene",
    "frame",
    "solver",
    "start_mode",
    "converged",
    "iterations",
    "matvecs",
    "rel_residual",
    "dense_available",
    "dense_max_abs_error",
    "pin_drift",
    "kinetic_energy",
    "elastic_energy",
    "potential_energy",
    "total_energy",
)

TIMING_COLUMNS = ("scene", "frame", "solver", "start_mode", "solve_ms")


@dataclass(frozen=True)
class FrameMetric:
    """Deterministic measurements for one solver on one frame."""

    frame: int
    converged: bool
    iterations: int
    matvecs: int
    rel_residual: float
    dense_max_abs_error: float | None
    pin_drift: float
    kinetic_energy: float
    elastic_energy: float
    potential_energy: float
    total_energy: float

    @property
    def dense_available(self) -> bool:
        return self.dense_max_abs_error is not None


@dataclass
class VariantResult:
    """One solver/start-mode combination over a whole run."""

    solver: str
    start_mode: str
    policy: str
    frames: list[FrameMetric]
    residual_history: tuple[float, ...]
    final_positions: np.ndarray
    solve_times_ms: list[float] = field(repr=False)

    @property
    def label(self) -> str:
        return f"{self.solver} ({self.start_mode})"

    @property
    def converged(self) -> bool:
        return all(metric.converged for metric in self.frames)


@dataclass
class BenchmarkResult:
    """Full benchmark output for one scene and one run configuration."""

    scene: Scene
    mesh: Mesh
    frames: int
    tolerance: float
    max_iterations: int
    omega: float
    policy: str
    policy_iterations: int
    dense_limit: int
    dense_reference: bool
    variants: list[VariantResult]


def _fmt_float(value: float | None) -> str:
    if value is None:
        return ""
    number = float(value)
    if not math.isfinite(number):
        return ""
    return format(number, ".12g")


def _fmt_bool(value: bool) -> str:
    return "true" if value else "false"


def write_metrics_csv(result: BenchmarkResult, path: str | Path) -> None:
    """Write the deterministic per-frame metrics table (LF endings, no clock data)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(METRIC_COLUMNS)
        for variant in result.variants:
            for metric in variant.frames:
                writer.writerow(
                    (
                        result.scene.name,
                        metric.frame,
                        variant.solver,
                        variant.start_mode,
                        _fmt_bool(metric.converged),
                        metric.iterations,
                        metric.matvecs,
                        _fmt_float(metric.rel_residual),
                        _fmt_bool(metric.dense_available),
                        _fmt_float(metric.dense_max_abs_error),
                        _fmt_float(metric.pin_drift),
                        _fmt_float(metric.kinetic_energy),
                        _fmt_float(metric.elastic_energy),
                        _fmt_float(metric.potential_energy),
                        _fmt_float(metric.total_energy),
                    )
                )


def write_timing_csv(result: BenchmarkResult, path: str | Path) -> None:
    """Write wall-clock solve times. This file is intentionally not reproducible."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(TIMING_COLUMNS)
        for variant in result.variants:
            for metric, solve_ms in zip(variant.frames, variant.solve_times_ms):
                writer.writerow(
                    (
                        result.scene.name,
                        metric.frame,
                        variant.solver,
                        variant.start_mode,
                        format(float(solve_ms), ".6f"),
                    )
                )


def _finite(value: float | None) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    return _finite(float(np.percentile(np.asarray(values, dtype=np.float64), q)))


def _stats(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"mean": None, "median": None, "p95": None, "max": None, "total": None}
    return {
        "mean": _finite(float(np.mean(values))),
        "median": _finite(float(np.median(values))),
        "p95": _percentile(values, 95.0),
        "max": _finite(max(values)),
        "total": _finite(float(sum(values))),
    }


def build_summary(result: BenchmarkResult) -> dict[str, Any]:
    """Aggregate per-solver statistics.

    Iteration statistics cover every frame; ``iterations_mean_converged``
    covers converged frames only, so non-converged frames cannot flatter the
    average. Timing entries are wall-clock observations from this run.
    """
    solvers: dict[str, Any] = {}
    for variant in result.variants:
        frames = variant.frames
        iterations = [float(metric.iterations) for metric in frames]
        converged_iterations = [float(metric.iterations) for metric in frames if metric.converged]
        rel_residuals = [metric.rel_residual for metric in frames]
        dense_errors = [
            metric.dense_max_abs_error
            for metric in frames
            if metric.dense_max_abs_error is not None
        ]
        energies = [metric.total_energy for metric in frames]
        iteration_stats = _stats(iterations)
        key = f"{variant.solver}:{variant.start_mode}"
        solvers[key] = {
            "solver": variant.solver,
            "start_mode": variant.start_mode,
            "policy": variant.policy,
            "converged": variant.converged,
            "frames_total": len(frames),
            "frames_converged": sum(1 for metric in frames if metric.converged),
            "iterations": {
                "mean": iteration_stats["mean"],
                "median": iteration_stats["median"],
                "p95": iteration_stats["p95"],
                "max": iteration_stats["max"],
                "total": iteration_stats["total"],
                "mean_converged": _stats(converged_iterations)["mean"] if converged_iterations else None,
            },
            "matvecs_total": int(sum(metric.matvecs for metric in frames)),
            "rel_residual_max": _finite(max(rel_residuals)) if rel_residuals else None,
            "rel_residual_final": _finite(frames[-1].rel_residual) if frames else None,
            "dense_frames": len(dense_errors),
            "dense_max_abs_error": _finite(max(dense_errors)) if dense_errors else None,
            "pin_drift_max": _finite(max(metric.pin_drift for metric in frames)) if frames else None,
            "energy_final": _finite(energies[-1]) if energies else None,
            "energy_min": _finite(min(energies)) if energies else None,
            "energy_max": _finite(max(energies)) if energies else None,
            "timing": {
                key2 + "_ms": value
                for key2, value in _stats([float(t) for t in variant.solve_times_ms]).items()
            },
        }

    return {
        "schema_version": 1,
        "tool": {"name": "clothbench", "version": __version__},
        "scene": result.scene.to_dict(),
        "run": {
            "frames": result.frames,
            "tolerance": float(result.tolerance),
            "max_iterations": int(result.max_iterations),
            "omega": float(result.omega),
            "policy": result.policy,
            "policy_iterations": int(result.policy_iterations),
            "dense_reference": bool(result.dense_reference),
            "dense_limit_dofs": int(result.dense_limit),
            "start_modes": sorted({variant.start_mode for variant in result.variants}),
        },
        "solvers": solvers,
        "notes": [
            "metrics.csv is deterministic: no timestamps and LF line endings.",
            "timing statistics are wall-clock measurements from this machine and are not comparable across machines.",
            "timing statistics cover only the solver call; right-hand-side assembly and the dense reference are excluded.",
            "iteration statistics include every frame; iterations.mean_converged covers converged frames only.",
            "the dense reference is solved only when free DOFs <= dense_limit_dofs.",
            "GS/SOR iterations are five-colour sweeps; matvecs_total normalises the work per iteration.",
        ],
    }


def write_summary_json(summary: dict[str, Any], path: str | Path) -> None:
    """Write the JSON summary with deterministic key order and no NaN/Infinity."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n"
    target.write_text(text, encoding="utf-8", newline="\n")
