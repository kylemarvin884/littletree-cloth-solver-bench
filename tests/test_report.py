"""Report rendering tests: self-containment, escaping and chart content."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import replace

from clothbench.bench import RunConfig, run_benchmark
from clothbench.report import render_report
from clothbench.scene import load_builtin


def _result():
    return run_benchmark(
        load_builtin("hanging"), RunConfig(frames=3, solvers=("jacobi", "cg"), dense_limit=0)
    )


def test_report_is_one_self_contained_document():
    text = render_report(_result())
    assert text.startswith("<!DOCTYPE html>")
    assert '<html lang="en">' in text
    assert '<meta name="viewport"' in text
    assert text.count('class="chart"') == 4
    assert "<script" not in text.lower()
    assert "<link" not in text.lower()
    assert "<iframe" not in text.lower()
    # Only the SVG namespace may contain a URL.
    urls = re.findall(r"https?://[^\"' >]+", text)
    assert urls and set(urls) == {"http://www.w3.org/2000/svg"}
    assert not re.search(r"20\d\d-\d\d-\d\d[T ]\d\d:\d\d", text)


def test_report_svgs_are_well_formed_xml():
    text = render_report(_result())
    svgs = re.findall(r"<svg\b.*?</svg>", text, re.S)
    assert len(svgs) >= 4
    for svg in svgs:
        root = ET.fromstring(svg)
        assert root.tag.rsplit("}", 1)[-1] == "svg"


def test_report_has_semantic_sections_and_legends():
    text = render_report(_result())
    for heading in (
        "Results",
        "Configuration",
        "Convergence on the final frame",
        "Iterations per frame",
        "Mechanical energy",
        "Final-frame meshes",
        "Definitions and caveats",
    ):
        assert f">{heading}<" in text
    assert text.count('<section aria-labelledby=') >= 7
    assert '<table>' in text and "scope=\"col\"" in text
    assert 'class="legend"' in text
    assert 'class="skip"' in text
    assert text.count("<title") >= 4


def test_report_escapes_scene_names():
    result = _result()
    evil = replace(result.scene, name='<img src=x onerror="alert(1)">&co')
    result.scene = evil
    text = render_report(result)
    assert "<img" not in text
    assert "&lt;img" in text
    assert "alert(1)" not in text or "onerror=&quot;alert(1)&quot;" in text
    assert "&amp;co" in text


def test_report_contains_mesh_panels_for_every_variant():
    text = render_report(_result())
    mesh = text.split('aria-labelledby="mesh-title mesh-desc"', 1)[1].split("</svg>", 1)[0]
    assert mesh.count("<path") >= 2 * 2  # structural + shear per panel
    assert "jacobi (cold)" in mesh
    assert "cg (cold)" in mesh


def test_report_works_without_a_dense_reference():
    text = render_report(_result())
    assert "—" in text
    assert "disabled" in text


def test_report_handles_warm_start_series():
    result = run_benchmark(
        load_builtin("hanging"),
        RunConfig(frames=2, solvers=("cg",), start_modes=("cold", "warm"), dense_limit=0),
    )
    text = render_report(result)
    assert "cg (cold)" in text and "cg (warm)" in text
    assert text.count('class="chart"') == 4
