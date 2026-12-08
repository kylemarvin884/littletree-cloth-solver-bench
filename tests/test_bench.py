"""End-to-end benchmark orchestration, CSV and JSON tests."""

from __future__ import annotations

import json
import time
from dataclasses import replace

import pytest

import clothbench.stepper as stepper
from clothbench.bench import ConfigError, RunConfig, run_benchmark
from clothbench.operators import FreeSystem
from clothbench.metrics import (
    METRICS_FILENAME,
    SUMMARY_FILENAME,
    TIMING_FILENAME,
    build_summary,
    write_metrics_csv,
    write_summary_json,
    write_timing_csv,
)


def test_metrics_csv_is_deterministic_and_lf_terminated(make_scene, tmp_path):
    scene = make_scene()
    config = RunConfig(frames=3, solvers=("jacobi", "cg"), dense_limit=0)
    payloads = []
    for name in ("first.csv", "second.csv"):
        result = run_benchmark(scene, config)
        path = tmp_path / name
        write_metrics_csv(result, path)
        payloads.append(path.read_bytes())
    assert payloads[0] == payloads[1]
    assert b"\r\n" not in payloads[0]
    lines = payloads[0].decode("utf-8").rstrip("\n").split("\n")
    assert lines[0].startswith("scene,frame,solver,start_mode,converged")
    assert len(lines) == 1 + 2 * 3  # header + two solvers x three frames


def test_metrics_csv_without_dense_reference_has_blank_errors(make_scene, tmp_path):
    result = run_benchmark(
        make_scene(), RunConfig(frames=2, solvers=("cg",), dense_limit=0)
    )
    path = tmp_path / METRICS_FILENAME
    write_metrics_csv(result, path)
    header, first = path.read_text(encoding="utf-8").splitlines()[:2]
    columns = header.split(",")
    values = first.split(",")
    dense_available = values[columns.index("dense_available")]
    dense_error = values[columns.index("dense_max_abs_error")]
    assert dense_available == "false"
    assert dense_error == ""


def test_dense_reference_error_is_small_and_reported(make_scene, tmp_path):
    result = run_benchmark(
        make_scene(rows=8, cols=8, pins=((0, 0), (0, 7))),
        RunConfig(frames=2, solvers=("cg",), tolerance=1e-10, dense_limit=1000),
    )
    assert result.dense_reference
    errors = [metric.dense_max_abs_error for metric in result.variants[0].frames]
    assert all(error is not None and error <= 1e-8 for error in errors)
    path = tmp_path / METRICS_FILENAME
    write_metrics_csv(result, path)
    assert "true" in path.read_text(encoding="utf-8")


def test_summary_json_is_strict_and_marks_non_convergence(make_scene, tmp_path):
    result = run_benchmark(
        make_scene(),
        RunConfig(frames=2, solvers=("jacobi",), tolerance=1e-30, max_iterations=1, dense_limit=0),
    )
    summary = build_summary(result)
    path = tmp_path / SUMMARY_FILENAME
    write_summary_json(summary, path)
    text = path.read_text(encoding="utf-8")
    assert "NaN" not in text and "Infinity" not in text
    parsed = json.loads(text)
    solver = parsed["solvers"]["jacobi:cold"]
    assert solver["converged"] is False
    assert solver["frames_converged"] == 0
    assert solver["frames_total"] == 2
    assert solver["iterations"]["mean"] == 1.0
    assert solver["iterations"]["mean_converged"] is None
    assert parsed["run"]["policy"] == "residual"
    assert parsed["run"]["policy_iterations"] == 100
    assert "timing" in solver
    assert parsed["scene"]["name"] == "test"


def test_summary_reports_all_converged_solvers(make_scene):
    result = run_benchmark(
        make_scene(), RunConfig(frames=2, solvers=("cg",), tolerance=1e-8, dense_limit=0)
    )
    summary = build_summary(result)
    solver = summary["solvers"]["cg:cold"]
    assert solver["converged"] is True
    assert solver["frames_converged"] == 2
    assert solver["iterations"]["mean_converged"] == solver["iterations"]["mean"]
    assert solver["matvecs_total"] >= solver["iterations"]["total"]
    assert solver["pin_drift_max"] == 0.0


def test_timing_csv_has_one_row_per_frame(make_scene, tmp_path):
    result = run_benchmark(
        make_scene(), RunConfig(frames=4, solvers=("cg", "jacobi"), dense_limit=0)
    )
    path = tmp_path / TIMING_FILENAME
    write_timing_csv(result, path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "scene,frame,solver,start_mode,solve_ms"
    assert len(lines) == 1 + 4 * 2
    assert all(float(line.split(",")[-1]) >= 0.0 for line in lines[1:])


def test_solve_timing_excludes_rhs_and_dense_reference(make_scene, monkeypatch):
    calls = {"rhs": 0, "dense": 0}
    original_rhs = stepper.build_rhs
    original_dense = FreeSystem.dense_solve

    def slow_rhs(cloth, x, v):
        calls["rhs"] += 1
        time.sleep(0.25)
        return original_rhs(cloth, x, v)

    def slow_dense(self, b):
        calls["dense"] += 1
        time.sleep(0.25)
        return original_dense(self, b)

    monkeypatch.setattr(stepper, "build_rhs", slow_rhs)
    monkeypatch.setattr(FreeSystem, "dense_solve", slow_dense)

    result = run_benchmark(
        make_scene(), RunConfig(frames=1, solvers=("cg",), dense_limit=10_000)
    )
    assert calls == {"rhs": 1, "dense": 1}
    assert result.variants[0].frames[0].dense_max_abs_error is not None
    # Both diagnostics sleep 0.25 s each; the timed region must exclude them.
    assert result.variants[0].solve_times_ms[0] < 100.0


def test_both_start_modes_create_distinct_variants(make_scene):
    result = run_benchmark(
        make_scene(),
        RunConfig(frames=2, solvers=("cg",), start_modes=("cold", "warm"), dense_limit=0),
    )
    labels = [variant.label for variant in result.variants]
    assert labels == ["cg (cold)", "cg (warm)"]
    assert [variant.start_mode for variant in result.variants] == ["cold", "warm"]


def test_fixed_policy_runs_the_requested_iterations(make_scene):
    result = run_benchmark(
        make_scene(),
        RunConfig(
            frames=2,
            solvers=("cg",),
            policy="fixed",
            policy_iterations=5,
            dense_limit=0,
        ),
    )
    iterations = [metric.iterations for metric in result.variants[0].frames]
    assert iterations == [5, 5]
    assert not any(metric.converged for metric in result.variants[0].frames)
    assert result.policy_iterations == 5


def test_config_validation():
    for kwargs in (
        {"frames": 0},
        {"frames": 1, "tolerance": 0.0},
        {"frames": 1, "omega": 2.0},
        {"frames": 1, "solvers": ()},
        {"frames": 1, "solvers": ("nope",)},
        {"frames": 1, "start_modes": ("sideways",)},
        {"frames": 1, "policy": "learned"},
        {"frames": 1, "policy_iterations": 0},
        {"frames": 1, "dense_limit": -1},
        {"frames": 1, "max_iterations": 0},
    ):
        with pytest.raises(ConfigError):
            RunConfig(**kwargs)


def test_result_scene_is_preserved(make_scene):
    scene = replace(make_scene(), name="renamed")
    result = run_benchmark(scene, RunConfig(frames=1, solvers=("cg",), dense_limit=0))
    assert result.scene == scene
    assert result.mesh.n_vertices == scene.rows * scene.cols
