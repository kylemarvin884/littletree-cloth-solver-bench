"""Scene TOML parsing and validation tests."""

from __future__ import annotations

import tomllib

import pytest

from clothbench.scene import (
    SceneError,
    builtin_names,
    load_builtin,
    load_scene_file,
    load_scene_text,
    parse_scene,
    resolve_scene,
)

VALID = """
name = "unit"
grid = [4, 5]
spacing = 0.04
vertex_mass = 0.02
gravity = [0.0, -9.81, 0.0]
dt = 0.01
frames = 7
damping = 0.05

[stiffness]
structural = 500.0
shear = 150.0
bending = 40.0

[pins]
vertices = [[0, 0], [0, 4]]
"""


def _data():
    return tomllib.loads(VALID)


def test_valid_scene_parses():
    scene = load_scene_text(VALID, source="valid")
    assert scene.name == "unit"
    assert (scene.rows, scene.cols) == (4, 5)
    assert scene.pins == ((0, 0), (0, 4))
    assert scene.stiffness == {"structural": 500.0, "shear": 150.0, "bending": 40.0}
    assert scene.frames == 7
    assert scene.source == "valid"
    assert "4x5" in scene.describe()


def test_scene_dict_round_trips_required_metadata():
    scene = load_scene_text(VALID)
    data = scene.to_dict()
    assert data["grid"] == [4, 5]
    assert data["pins"] == [[0, 0], [0, 4]]
    assert data["stiffness"]["bending"] == 40.0
    assert data["source"] == "<string>"


def test_builtin_scenes_are_available_and_valid():
    names = builtin_names()
    assert names == ("drape", "flag", "hanging")
    for name in names:
        scene = load_builtin(name)
        assert scene.name == name
        assert scene.n_vertices >= 100


def test_missing_required_key_is_rejected():
    data = _data()
    del data["dt"]
    with pytest.raises(SceneError, match="missing required key"):
        parse_scene(data)


def test_unknown_keys_are_rejected():
    data = _data()
    data["gravity_scale"] = 2.0
    with pytest.raises(SceneError, match="unknown top-level key"):
        parse_scene(data)

    data = _data()
    data["stiffness"]["damping"] = 1.0
    with pytest.raises(SceneError, match="unknown stiffness key"):
        parse_scene(data)

    data = _data()
    data["pins"]["edges"] = []
    with pytest.raises(SceneError, match="unknown pins key"):
        parse_scene(data)


@pytest.mark.parametrize(
    "name",
    ["", " spaced", "-leading", "a/b", "<script>", "x" * 70],
)
def test_invalid_names_are_rejected(name):
    data = _data()
    data["name"] = name
    with pytest.raises(SceneError):
        parse_scene(data)


@pytest.mark.parametrize(
    "grid,message",
    [
        ([1, 5], "grid\\[0\\]"),
        ([5], "grid must be a list"),
        ([4, 4, 4], "grid must be a list"),
        ([4, 65], "grid\\[1\\]"),
    ],
)
def test_invalid_grid_is_rejected(grid, message):
    data = _data()
    data["grid"] = grid
    with pytest.raises(SceneError, match=message):
        parse_scene(data)


@pytest.mark.parametrize(
    "key,value",
    [
        ("spacing", 0.0),
        ("spacing", -0.1),
        ("vertex_mass", 0.0),
        ("dt", 0.0),
        ("dt", 0.5),
        ("damping", -0.1),
        ("frames", 0),
        ("frames", 1.5),
        ("gravity", [0.0, -9.81]),
    ],
)
def test_invalid_scalar_values_are_rejected(key, value):
    data = _data()
    data[key] = value
    with pytest.raises(SceneError):
        parse_scene(data)


def test_missing_stiffness_key_is_rejected():
    data = _data()
    del data["stiffness"]["bending"]
    with pytest.raises(SceneError, match="missing stiffness key"):
        parse_scene(data)


def test_negative_stiffness_is_rejected():
    data = _data()
    data["stiffness"]["structural"] = -1.0
    with pytest.raises(SceneError):
        parse_scene(data)


def test_pin_out_of_range_and_duplicates_are_rejected():
    data = _data()
    data["pins"]["vertices"] = [[0, 0], [4, 0]]
    with pytest.raises(SceneError, match="outside"):
        parse_scene(data)

    data = _data()
    data["pins"]["vertices"] = [[0, 0], [0, 0]]
    with pytest.raises(SceneError, match="duplicate pin"):
        parse_scene(data)

    data = _data()
    data["pins"]["vertices"] = [[0, 0, 1]]
    with pytest.raises(SceneError, match="\\[row, col\\]"):
        parse_scene(data)


def test_empty_pin_list_is_allowed():
    data = _data()
    data["pins"]["vertices"] = []
    scene = parse_scene(data)
    assert scene.pins == ()


def test_invalid_toml_syntax_is_reported():
    with pytest.raises(SceneError, match="invalid TOML"):
        load_scene_text("name = ")


def test_missing_scene_file_is_reported(tmp_path):
    with pytest.raises(SceneError, match="not found"):
        load_scene_file(tmp_path / "absent.toml")


def test_non_utf8_scene_file_is_reported(tmp_path):
    path = tmp_path / "binary.toml"
    path.write_bytes(b"\xff\xfe\x00\x00not utf-8")
    with pytest.raises(SceneError, match="not valid UTF-8"):
        load_scene_file(path)


def test_scene_loading_from_and_resolution(tmp_path, make_scene):
    make_scene(name="on-disk", frames=5)
    path = tmp_path / "scene.toml"
    path.write_text(
        """
name = "on-disk"
grid = [6, 6]
spacing = 0.04
vertex_mass = 0.02
gravity = [0.0, -9.81, 0.0]
dt = 0.01
frames = 5
damping = 0.05
[stiffness]
structural = 500.0
shear = 150.0
bending = 40.0
[pins]
vertices = [[0, 0], [0, 5]]
""",
        encoding="utf-8",
    )
    loaded = load_scene_file(path)
    assert loaded.name == "on-disk" and loaded.frames == 5
    assert resolve_scene(str(path)).name == "on-disk"
    assert resolve_scene("hanging").name == "hanging"
    with pytest.raises(SceneError, match="mutually exclusive"):
        resolve_scene("hanging", str(path))
    with pytest.raises(SceneError, match="unknown built-in"):
        resolve_scene("no-such-scene")


def test_scene_name_is_stable_across_parses():
    first = load_scene_text(VALID)
    second = load_scene_text(VALID)
    assert first == second
    assert first.to_dict() == second.to_dict()
