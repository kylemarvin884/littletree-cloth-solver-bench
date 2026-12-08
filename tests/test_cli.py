"""CLI tests for run, scenes and validate."""

from __future__ import annotations

import json

import pytest

from clothbench.cli import main
from clothbench.metrics import (
    METRICS_FILENAME,
    REPORT_FILENAME,
    SUMMARY_FILENAME,
    TIMING_FILENAME,
)


def test_scenes_lists_builtins(capsys):
    assert main(["scenes"]) == 0
    output = capsys.readouterr().out
    for name in ("hanging", "drape", "flag"):
        assert name in output
    assert "grid" in output


def test_scenes_json_is_machine_readable(capsys):
    assert main(["scenes", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert [entry["name"] for entry in payload] == ["drape", "flag", "hanging"]
    assert payload[0]["grid"] == [12, 12]


def test_run_writes_all_outputs_and_is_reproducible(tmp_path, capsys):
    first = tmp_path / "first"
    second = tmp_path / "second"
    for target in (first, second):
        assert (
            main(
                [
                    "run",
                    "--scene",
                    "hanging",
                    "--frames",
                    "2",
                    "--out",
                    str(target),
                    "--solvers",
                    "jacobi,cg",
                    "--dense-limit",
                    "0",
                ]
            )
            == 0
        )
    for name in (METRICS_FILENAME, TIMING_FILENAME, SUMMARY_FILENAME, REPORT_FILENAME):
        assert (first / name).is_file()
        # Determinism must not depend on the platform newline convention.
        assert b"\r\n" not in (first / name).read_bytes()
    assert (first / METRICS_FILENAME).read_bytes() == (second / METRICS_FILENAME).read_bytes()
    out = capsys.readouterr().out
    assert "scene: hanging" in out
    assert "wrote" in out
    assert "cg (cold)" in out
    header = next(line for line in out.splitlines() if line.startswith("solver"))
    assert "frames" in header


def test_run_respects_scene_file_and_report_name(tmp_path):
    scene_path = tmp_path / "custom.toml"
    scene_path.write_text(
        """
name = "custom"
grid = [5, 5]
spacing = 0.03
vertex_mass = 0.02
gravity = [0.0, -9.81, 0.0]
dt = 0.01
frames = 2
damping = 0.1
[stiffness]
structural = 400.0
shear = 100.0
bending = 20.0
[pins]
vertices = [[0, 0], [0, 4]]
""",
        encoding="utf-8",
    )
    out = tmp_path / "nested" / "out"
    assert (
        main(
            [
                "run",
                "--scene-file",
                str(scene_path),
                "--out",
                str(out),
                "--report-name",
                "index.html",
                "--solvers",
                "cg",
                "--dense-limit",
                "0",
            ]
        )
        == 0
    )
    assert (out / "index.html").is_file()
    assert "custom" in (out / SUMMARY_FILENAME).read_text(encoding="utf-8")


def test_invalid_utf8_scene_file_returns_clean_error(tmp_path, capsys):
    scene_path = tmp_path / "binary.toml"
    scene_path.write_bytes(b"\xff\xfe\x00\x00not utf-8")
    out = tmp_path / "out"
    assert main(["run", "--scene-file", str(scene_path), "--out", str(out)]) == 2
    err = capsys.readouterr().err
    assert "error:" in err and "UTF-8" in err
    assert not out.exists()


def test_adaptive_policy_respects_max_iter(tmp_path):
    out = tmp_path / "out"
    assert (
        main(
            [
                "run",
                "--scene",
                "hanging",
                "--frames",
                "2",
                "--solvers",
                "cg",
                "--max-iter",
                "2",
                "--policy",
                "adaptive",
                "--dense-limit",
                "0",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    lines = (out / METRICS_FILENAME).read_text(encoding="utf-8").splitlines()
    columns = lines[0].split(",")
    iterations = {int(line.split(",")[columns.index("iterations")]) for line in lines[1:]}
    assert iterations == {2}
    summary = json.loads((out / SUMMARY_FILENAME).read_text(encoding="utf-8"))
    assert summary["run"]["max_iterations"] == 2


@pytest.mark.parametrize(
    "name", ["../escaped.html", "sub/report.html", "C:/absolute.html", "C:drive.html", ".."]
)
def test_report_name_must_stay_inside_out(tmp_path, capsys, name):
    out = tmp_path / "out"
    assert (
        main(
            [
                "run",
                "--scene",
                "hanging",
                "--frames",
                "1",
                "--solvers",
                "cg",
                "--dense-limit",
                "0",
                "--report-name",
                name,
                "--out",
                str(out),
            ]
        )
        == 2
    )
    assert "report-name" in capsys.readouterr().err
    assert not (tmp_path / "escaped.html").exists()


def test_validate_passes(capsys):
    assert main(["validate"]) == 0
    output = capsys.readouterr().out
    assert "all 5 checks passed" in output


@pytest.mark.parametrize(
    "argv",
    [
        ["run", "--scene", "missing-scene", "--out", "unused"],
        ["run", "--scene-file", "does-not-exist.toml", "--out", "unused"],
        ["run", "--frames", "0", "--out", "unused"],
        ["run", "--tol", "0", "--out", "unused"],
        ["run", "--solvers", "newton", "--out", "unused"],
        ["run", "--scene", "hanging", "--scene-file", "x.toml"],
    ],
)
def test_invalid_invocations_return_2(argv, capsys):
    assert main(argv) == 2
    assert "error:" in capsys.readouterr().err


def test_version_flag_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    assert "clothbench" in capsys.readouterr().out


def test_missing_subcommand_exits_with_usage():
    with pytest.raises(SystemExit) as excinfo:
        main([])
    assert excinfo.value.code == 2
