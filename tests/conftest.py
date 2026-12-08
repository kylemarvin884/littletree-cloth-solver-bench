"""Shared fixtures for the test suite."""

from __future__ import annotations

import pytest

from clothbench.scene import load_scene_text


@pytest.fixture
def make_scene():
    """Build a small valid scene, overriding any field."""

    def _make(**overrides):
        values = {
            "name": "test",
            "rows": 6,
            "cols": 6,
            "spacing": 0.04,
            "vertex_mass": 0.02,
            "gravity": (0.0, -9.81, 0.0),
            "dt": 0.01,
            "frames": 3,
            "damping": 0.05,
            "k_structural": 500.0,
            "k_shear": 150.0,
            "k_bending": 40.0,
            "pins": ((0, 0), (0, 5)),
        }
        values.update(overrides)
        pins = ", ".join(f"[{row}, {col}]" for row, col in values["pins"])
        text = f"""
name = "{values['name']}"
grid = [{values['rows']}, {values['cols']}]
spacing = {values['spacing']!r}
vertex_mass = {values['vertex_mass']!r}
gravity = [{values['gravity'][0]!r}, {values['gravity'][1]!r}, {values['gravity'][2]!r}]
dt = {values['dt']!r}
frames = {values['frames']}
damping = {values['damping']!r}

[stiffness]
structural = {values['k_structural']!r}
shear = {values['k_shear']!r}
bending = {values['k_bending']!r}

[pins]
vertices = [{pins}]
"""
        return load_scene_text(text, source="<test>")

    return _make
