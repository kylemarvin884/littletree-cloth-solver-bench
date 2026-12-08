"""TOML scene configuration and validation.

A scene file is a flat TOML document::

    name = "hanging"
    grid = [12, 12]
    spacing = 0.04
    vertex_mass = 0.02
    gravity = [0.0, -9.81, 0.0]
    dt = 0.01
    frames = 120
    damping = 0.02

    [stiffness]
    structural = 500.0
    shear = 150.0
    bending = 40.0

    [pins]
    vertices = [[0, 0], [0, 11]]

All keys are required; unknown keys are rejected so typos cannot be ignored.
"""

from __future__ import annotations

import math
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_TOP_KEYS = {
    "name",
    "grid",
    "spacing",
    "vertex_mass",
    "gravity",
    "dt",
    "frames",
    "damping",
    "stiffness",
    "pins",
}
_STIFFNESS_KEYS = {"structural", "shear", "bending"}
_PIN_KEYS = {"vertices"}

MAX_VERTICES = 4096


class SceneError(ValueError):
    """Raised when a scene file or TOML document is invalid."""


@dataclass(frozen=True)
class Scene:
    """A validated, immutable cloth scene description."""

    name: str
    rows: int
    cols: int
    spacing: float
    vertex_mass: float
    gravity: tuple[float, float, float]
    dt: float
    frames: int
    damping: float
    k_structural: float
    k_shear: float
    k_bending: float
    pins: tuple[tuple[int, int], ...]
    source: str = "<memory>"

    @property
    def n_vertices(self) -> int:
        return self.rows * self.cols

    @property
    def stiffness(self) -> dict[str, float]:
        return {
            "structural": self.k_structural,
            "shear": self.k_shear,
            "bending": self.k_bending,
        }

    def to_dict(self) -> dict[str, Any]:
        """Stable JSON-friendly description used in summaries and reports."""
        return {
            "name": self.name,
            "grid": [self.rows, self.cols],
            "spacing": self.spacing,
            "vertex_mass": self.vertex_mass,
            "gravity": list(self.gravity),
            "dt": self.dt,
            "frames": self.frames,
            "damping": self.damping,
            "stiffness": self.stiffness,
            "pins": [[r, c] for r, c in self.pins],
            "source": self.source,
        }

    def describe(self) -> str:
        return (
            f"{self.name}: {self.rows}x{self.cols} grid, {len(self.pins)} pin(s), "
            f"dt={self.dt:g}, damping={self.damping:g}"
        )


def _fail(source: str, message: str) -> SceneError:
    return SceneError(f"{source}: {message}")


def _number(
    value: Any,
    *,
    source: str,
    key: str,
    minimum: float,
    maximum: float,
    strict_minimum: bool = False,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _fail(source, f"{key} must be a number, got {type(value).__name__}")
    result = float(value)
    if not math.isfinite(result):
        raise _fail(source, f"{key} must be finite, got {value!r}")
    too_small = result <= minimum if strict_minimum else result < minimum
    if too_small or result > maximum:
        opener = ">" if strict_minimum else ">="
        raise _fail(source, f"{key} must be {opener} {minimum:g} and <= {maximum:g}, got {result:g}")
    return result


def _integer(value: Any, *, source: str, key: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _fail(source, f"{key} must be an integer, got {type(value).__name__}")
    if value < minimum or value > maximum:
        raise _fail(source, f"{key} must be in [{minimum}, {maximum}], got {value}")
    return int(value)


def _vector3(value: Any, *, source: str, key: str) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise _fail(source, f"{key} must be a list of three numbers")
    return tuple(  # type: ignore[return-value]
        _number(item, source=source, key=f"{key}[{index}]", minimum=-1e6, maximum=1e6)
        for index, item in enumerate(value)
    )


def parse_scene(data: Mapping[str, Any], *, source: str = "<memory>") -> Scene:
    """Validate a parsed TOML mapping and return a :class:`Scene`."""
    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise _fail(source, f"unknown top-level key(s): {', '.join(sorted(unknown))}")
    missing = _TOP_KEYS - set(data)
    if missing:
        raise _fail(source, f"missing required key(s): {', '.join(sorted(missing))}")

    name = data["name"]
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise _fail(source, "name must match [A-Za-z0-9][A-Za-z0-9_.-]{0,63}")

    grid = data["grid"]
    if not isinstance(grid, (list, tuple)) or len(grid) != 2:
        raise _fail(source, "grid must be a list [rows, cols]")
    rows = _integer(grid[0], source=source, key="grid[0]", minimum=2, maximum=64)
    cols = _integer(grid[1], source=source, key="grid[1]", minimum=2, maximum=64)
    if rows * cols > MAX_VERTICES:
        raise _fail(source, f"grid has {rows * cols} vertices, limit is {MAX_VERTICES}")

    spacing = _number(
        data["spacing"], source=source, key="spacing", minimum=0.0, maximum=1.0, strict_minimum=True
    )
    vertex_mass = _number(
        data["vertex_mass"],
        source=source,
        key="vertex_mass",
        minimum=0.0,
        maximum=1e3,
        strict_minimum=True,
    )
    dt = _number(data["dt"], source=source, key="dt", minimum=0.0, maximum=0.1, strict_minimum=True)
    frames = _integer(data["frames"], source=source, key="frames", minimum=1, maximum=100_000)
    damping = _number(data["damping"], source=source, key="damping", minimum=0.0, maximum=100.0)
    gravity = _vector3(data["gravity"], source=source, key="gravity")

    stiffness = data["stiffness"]
    if not isinstance(stiffness, Mapping):
        raise _fail(source, "stiffness must be a table with structural/shear/bending")
    unknown_stiffness = set(stiffness) - _STIFFNESS_KEYS
    if unknown_stiffness:
        raise _fail(
            source, f"unknown stiffness key(s): {', '.join(sorted(unknown_stiffness))}"
        )
    missing_stiffness = _STIFFNESS_KEYS - set(stiffness)
    if missing_stiffness:
        raise _fail(
            source, f"missing stiffness key(s): {', '.join(sorted(missing_stiffness))}"
        )
    k_values = {
        key: _number(stiffness[key], source=source, key=f"stiffness.{key}", minimum=0.0, maximum=1e7)
        for key in _STIFFNESS_KEYS
    }

    pins_table = data["pins"]
    if not isinstance(pins_table, Mapping):
        raise _fail(source, "pins must be a table with a vertices list")
    unknown_pins = set(pins_table) - _PIN_KEYS
    if unknown_pins:
        raise _fail(source, f"unknown pins key(s): {', '.join(sorted(unknown_pins))}")
    if "vertices" not in pins_table:
        raise _fail(source, "pins.vertices is required (may be an empty list)")
    raw_pins = pins_table["vertices"]
    if not isinstance(raw_pins, (list, tuple)):
        raise _fail(source, "pins.vertices must be a list of [row, col] pairs")
    pins: list[tuple[int, int]] = []
    for index, pair in enumerate(raw_pins):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise _fail(source, f"pins.vertices[{index}] must be a [row, col] pair")
        row = _integer(pair[0], source=source, key=f"pins.vertices[{index}][0]", minimum=0, maximum=64)
        col = _integer(pair[1], source=source, key=f"pins.vertices[{index}][1]", minimum=0, maximum=64)
        if row >= rows or col >= cols:
            raise _fail(
                source,
                f"pin ({row}, {col}) is outside the {rows}x{cols} grid",
            )
        if (row, col) in pins:
            raise _fail(source, f"duplicate pin ({row}, {col})")
        pins.append((row, col))

    return Scene(
        name=name,
        rows=rows,
        cols=cols,
        spacing=spacing,
        vertex_mass=vertex_mass,
        gravity=gravity,
        dt=dt,
        frames=frames,
        damping=damping,
        k_structural=k_values["structural"],
        k_shear=k_values["shear"],
        k_bending=k_values["bending"],
        pins=tuple(pins),
        source=source,
    )


def load_scene_text(text: str, *, source: str = "<string>") -> Scene:
    """Parse and validate TOML scene text."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise _fail(source, f"invalid TOML: {exc}") from exc
    return parse_scene(data, source=source)


def load_scene_file(path: str | Path) -> Scene:
    """Load and validate a scene from a TOML file."""
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise _fail(str(p), "scene file not found") from exc
    except UnicodeError as exc:
        raise _fail(str(p), f"scene file is not valid UTF-8: {exc}") from exc
    except OSError as exc:
        raise _fail(str(p), f"cannot read scene file: {exc}") from exc
    return load_scene_text(text, source=str(p))


def _scene_dir():
    return resources.files("clothbench").joinpath("scenes")


def builtin_names() -> tuple[str, ...]:
    """Names of the scenes shipped with the package, sorted."""
    return tuple(sorted(entry.name[: -len(".toml")] for entry in _scene_dir().iterdir() if entry.name.endswith(".toml")))


def load_builtin(name: str) -> Scene:
    """Load a bundled scene by name."""
    if name not in builtin_names():
        available = ", ".join(builtin_names())
        raise SceneError(f"unknown built-in scene {name!r}; available: {available}")
    text = _scene_dir().joinpath(f"{name}.toml").read_text(encoding="utf-8")
    return load_scene_text(text, source=f"builtin:{name}")


def resolve_scene(name_or_path: str | None, scene_file: str | None = None) -> Scene:
    """Resolve the CLI's ``--scene``/``--scene-file`` pair.

    ``--scene-file`` wins. ``--scene`` may be a built-in name or a path to an
    existing TOML file.
    """
    if scene_file:
        if name_or_path:
            raise SceneError("--scene and --scene-file are mutually exclusive")
        return load_scene_file(scene_file)
    name = name_or_path or "hanging"
    candidate = Path(name)
    if candidate.is_file():
        return load_scene_file(candidate)
    return load_builtin(name)
