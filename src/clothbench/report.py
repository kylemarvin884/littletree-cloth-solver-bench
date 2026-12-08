"""Self-contained HTML report with inline CSS and inline SVG.

The report deliberately contains no timestamps, no wall-clock numbers, no
JavaScript and no external resources, so its bytes are reproducible for a given
run configuration and it can be opened offline (or served from GitHub Pages).
"""

from __future__ import annotations

import html
import math

from . import __version__
from .metrics import BenchmarkResult, VariantResult

_PALETTE = {
    "jacobi": "#D55E00",
    "gs": "#E69F00",
    "sor": "#009E73",
    "cg": "#0072B2",
    "pcg": "#CC79A7",
}
_FALLBACK_COLOR = "#334155"
_SOLVER_DASH = {
    "jacobi": "6 3",
    "gs": "2 3",
    "sor": "9 3 2 3",
    "cg": None,
    "pcg": "1 3",
}
_WARM_DASH = "4 2"


def _esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def _fmt(value: float | None, digits: int = 4) -> str:
    if value is None:
        return "—"
    number = float(value)
    if not math.isfinite(number):
        return "n/a"
    if number == 0.0:
        return "0"
    if abs(number) >= 1e5 or abs(number) < 1e-4:
        return f"{number:.{max(digits - 1, 2)}e}"
    return f"{number:.{digits}g}"


def _fmt_tick(value: float) -> str:
    if value == 0.0:
        return "0"
    if abs(value) >= 1e4 or abs(value) < 1e-3:
        return f"{value:.0e}"
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.4g}"


def _nice_ticks(low: float, high: float, target: int = 5) -> list[float]:
    if not math.isfinite(low) or not math.isfinite(high):
        return []
    if high <= low:
        high = low + 1.0
    span = high - low
    raw = span / max(target, 1)
    magnitude = 10.0 ** math.floor(math.log10(raw))
    step = magnitude
    for multiplier in (1.0, 2.0, 2.5, 5.0, 10.0):
        candidate = multiplier * magnitude
        if span / candidate <= target:
            step = candidate
            break
    start = math.ceil(low / step - 1e-9) * step
    ticks: list[float] = []
    value = start
    while value <= high + step * 1e-9 and len(ticks) < 64:
        ticks.append(0.0 if abs(value) < step * 1e-12 else value)
        value += step
    return ticks


def _color(variant: VariantResult) -> str:
    return _PALETTE.get(variant.solver, _FALLBACK_COLOR)


def _dash(variant: VariantResult) -> str | None:
    if variant.start_mode == "warm":
        return _WARM_DASH
    return _SOLVER_DASH.get(variant.solver)


Series = tuple[str, str, str | None, list[tuple[float, float]]]


def _legend_html(series: list[Series]) -> str:
    items = []
    for label, color, dash, _points in series:
        dash_attr = f' stroke-dasharray="{_esc(dash)}"' if dash else ""
        key = (
            f'<svg width="22" height="10" viewBox="0 0 22 10" aria-hidden="true" focusable="false">'
            f'<line x1="1" y1="5" x2="21" y2="5" stroke="{_esc(color)}" stroke-width="2.5"{dash_attr}/>'
            "</svg>"
        )
        items.append(f'<li>{key}<span>{_esc(label)}</span></li>')
    return '<ul class="legend">' + "".join(items) + "</ul>"


def _chart(
    *,
    chart_id: str,
    title: str,
    desc: str,
    x_label: str,
    y_label: str,
    series: list[Series],
    y_log: bool = False,
    reference: float | None = None,
    reference_label: str = "",
    width: int = 760,
    height: int = 340,
) -> str:
    points = [point for item in series for point in item[3] if math.isfinite(point[1])]
    if not points:
        return ""
    left, right, top, bottom = 74, 18, 18, 52
    plot_w = width - left - right
    plot_h = height - top - bottom

    xs = [point[0] for point in points]
    x_low, x_high = min(xs), max(xs)
    if x_high <= x_low:
        x_high = x_low + 1.0
    x_ticks = _nice_ticks(x_low, x_high, 5)
    if x_ticks:
        x_low = min(x_low, x_ticks[0])
        x_high = max(x_high, x_ticks[-1])

    y_ticks: list[tuple[float, str]] = []
    if y_log:
        exponents = [math.floor(math.log10(max(point[1], 1e-16))) for point in points]
        e_low, e_high = min(exponents), max(exponents)
        if e_high == e_low:
            e_high = e_low + 1
        span = e_high - e_low
        stride = max(1, math.ceil(span / 6))
        y_low, y_high = float(e_low), float(e_high)
        y_ticks = [(float(exp), f"1e{exp}") for exp in range(e_low, e_high + 1, stride)]
    else:
        ys = [point[1] for point in points]
        y_low, y_high = min(ys), max(ys)
        if y_high <= y_low:
            pad = abs(y_low) * 0.05 or 1.0
            y_low -= pad
            y_high += pad
        linear_ticks = _nice_ticks(y_low, y_high, 5)
        if linear_ticks:
            y_low = min(y_low, linear_ticks[0])
            y_high = max(y_high, linear_ticks[-1])
        y_ticks = [(value, _fmt_tick(value)) for value in linear_ticks]

    def sx(value: float) -> float:
        return left + (value - x_low) / (x_high - x_low) * plot_w

    def sy_transformed(value: float) -> float:
        return top + (1.0 - (value - y_low) / (y_high - y_low)) * plot_h

    def sy(value: float) -> float:
        return sy_transformed(math.log10(max(value, 1e-16)) if y_log else value)

    out = [
        (
            f'<svg class="chart" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'role="img" aria-labelledby="{chart_id}-title {chart_id}-desc" '
            f'xmlns="http://www.w3.org/2000/svg">'
        ),
        f'<title id="{chart_id}-title">{_esc(title)}</title>',
        f'<desc id="{chart_id}-desc">{_esc(desc)}</desc>',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>',
    ]

    for value, label in y_ticks:
        y = sy_transformed(value)
        out.append(
            f'<line x1="{left}" y1="{y:.2f}" x2="{left + plot_w}" y2="{y:.2f}" '
            'stroke="#e2e8f0" stroke-width="1"/>'
        )
        out.append(
            f'<text x="{left - 8}" y="{y + 4:.2f}" text-anchor="end" font-size="12" '
            f'fill="#475569">{_esc(label)}</text>'
        )
    for value in x_ticks:
        x = sx(value)
        out.append(
            f'<line x1="{x:.2f}" y1="{top}" x2="{x:.2f}" y2="{top + plot_h}" '
            'stroke="#f1f5f9" stroke-width="1"/>'
        )
        out.append(
            f'<text x="{x:.2f}" y="{top + plot_h + 20}" text-anchor="middle" font-size="12" '
            f'fill="#475569">{_esc(_fmt_tick(value))}</text>'
        )

    out.append(
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="#94a3b8" stroke-width="1"/>'
    )
    out.append(
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" '
        'stroke="#94a3b8" stroke-width="1"/>'
    )
    out.append(
        f'<text x="{left + plot_w / 2:.2f}" y="{height - 12}" text-anchor="middle" font-size="13" '
        f'fill="#334155">{_esc(x_label)}</text>'
    )
    out.append(
        f'<text transform="translate(18 {top + plot_h / 2:.2f}) rotate(-90)" text-anchor="middle" '
        f'font-size="13" fill="#334155">{_esc(y_label)}</text>'
    )

    if reference is not None and math.isfinite(reference):
        ref_value = math.log10(max(reference, 1e-16)) if y_log else reference
        if y_low <= ref_value <= y_high:
            y = sy_transformed(ref_value)
            out.append(
                f'<line x1="{left}" y1="{y:.2f}" x2="{left + plot_w}" y2="{y:.2f}" '
                'stroke="#64748b" stroke-width="1.2" stroke-dasharray="5 4"/>'
            )
            label = reference_label or _fmt(reference)
            out.append(
                f'<text x="{left + plot_w - 4}" y="{y - 5:.2f}" text-anchor="end" font-size="11" '
                f'fill="#475569">{_esc(label)}</text>'
            )

    for label, color, dash, item_points in series:
        visible = [point for point in item_points if math.isfinite(point[1])]
        if not visible:
            continue
        coords = " ".join(f"{sx(x):.2f},{sy(y):.2f}" for x, y in visible)
        dash_attr = f' stroke-dasharray="{_esc(dash)}"' if dash else ""
        if len(visible) == 1:
            x, y = visible[0]
            out.append(
                f'<circle cx="{sx(x):.2f}" cy="{sy(y):.2f}" r="3" fill="{_esc(color)}" '
                f'stroke="none"><title>{_esc(label)}</title></circle>'
            )
        else:
            out.append(
                f'<polyline fill="none" stroke="{_esc(color)}" stroke-width="2.2" '
                f'stroke-linejoin="round" stroke-linecap="round"{dash_attr} points="{coords}">'
                f"<title>{_esc(label)}</title></polyline>"
            )

    out.append("</svg>")
    return "".join(out)


def _mean(values: list[float]) -> float:
    return float(sum(values) / len(values)) if values else 0.0


def _convergence_series(result: BenchmarkResult) -> list[Series]:
    series: list[Series] = []
    for variant in result.variants:
        points = [
            (float(index), value)
            for index, value in enumerate(variant.residual_history)
            if math.isfinite(value)
        ]
        series.append((variant.label, _color(variant), _dash(variant), points))
    return series


def _iteration_series(result: BenchmarkResult) -> list[Series]:
    series: list[Series] = []
    for variant in result.variants:
        points = [(float(metric.frame), float(metric.iterations)) for metric in variant.frames]
        series.append((variant.label, _color(variant), _dash(variant), points))
    return series


def _energy_series(result: BenchmarkResult) -> list[Series]:
    series: list[Series] = []
    for variant in result.variants:
        points = [(float(metric.frame), metric.total_energy) for metric in variant.frames]
        series.append((variant.label, _color(variant), _dash(variant), points))
    return series


def _mesh_chart(result: BenchmarkResult) -> str:
    variants = result.variants
    if not variants:
        return ""
    cols = min(3, len(variants))
    rows = math.ceil(len(variants) / cols)
    panel_w, panel_h, gap, margin = 240, 214, 10, 6
    width = margin * 2 + cols * panel_w + (cols - 1) * gap
    height = margin * 2 + rows * panel_h + (rows - 1) * gap

    rest = result.mesh.positions
    xs = [rest[:, 0].min(), rest[:, 0].max()]
    ys = [rest[:, 1].min(), rest[:, 1].max()]
    for variant in variants:
        xs.extend([variant.final_positions[:, 0].min(), variant.final_positions[:, 0].max()])
        ys.extend([variant.final_positions[:, 1].min(), variant.final_positions[:, 1].max()])
    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)
    span = max(x_max - x_min, y_max - y_min, 1e-9)
    pad = span * 0.06
    x_min -= pad
    x_max += pad
    y_min -= pad
    y_max += pad

    label_h = 22
    inner_w = panel_w - 16
    inner_h = panel_h - label_h - 10
    scale = min(inner_w / (x_max - x_min), inner_h / (y_max - y_min))
    drawn_w = (x_max - x_min) * scale
    drawn_h = (y_max - y_min) * scale

    mesh = result.mesh
    structural = mesh.spring_kind == 0
    shear = mesh.spring_kind == 1

    out = [
        (
            f'<svg class="chart" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            'role="img" aria-labelledby="mesh-title mesh-desc" '
            'xmlns="http://www.w3.org/2000/svg">'
        ),
        '<title id="mesh-title">Final-frame cloth meshes</title>',
        (
            '<desc id="mesh-desc">One panel per solver showing the cloth deformed by its own '
            "trajectory after the final frame. Panels share one geometric scale.</desc>"
        ),
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>',
    ]

    for index, variant in enumerate(variants):
        col = index % cols
        row = index // cols
        panel_x = margin + col * (panel_w + gap)
        panel_y = margin + row * (panel_h + gap)
        origin_x = panel_x + 8 + (inner_w - drawn_w) / 2
        origin_y = panel_y + label_h + (inner_h - drawn_h) / 2

        def px(world_x: float, origin_x: float = origin_x) -> float:
            return origin_x + (world_x - x_min) * scale

        def py(world_y: float, origin_y: float = origin_y) -> float:
            return origin_y + (y_max - world_y) * scale

        positions = variant.final_positions
        out.append(
            f'<rect x="{panel_x}" y="{panel_y}" width="{panel_w}" height="{panel_h}" rx="6" '
            'fill="#ffffff" stroke="#e2e8f0"/>'
        )
        iterations = [metric.iterations for metric in variant.frames]
        out.append(
            f'<text x="{panel_x + 10}" y="{panel_y + 15}" font-size="12" fill="#0f172a">'
            f"{_esc(variant.label)}</text>"
        )
        out.append(
            f'<text x="{panel_w + panel_x - 10}" y="{panel_y + 15}" text-anchor="end" '
            f'font-size="11" fill="#475569">mean {_mean(iterations):.1f} it</text>'
        )

        for mask, color, stroke_width in (
            (shear, "#cbd5e1", 0.6),
            (structural, "#334155", 0.8),
        ):
            segments = []
            for spring in range(mesh.n_springs):
                if not mask[spring]:
                    continue
                a = mesh.springs_i[spring]
                b = mesh.springs_j[spring]
                segments.append(
                    f"M{px(positions[a, 0]):.2f},{py(positions[a, 1]):.2f} "
                    f"L{px(positions[b, 0]):.2f},{py(positions[b, 1]):.2f}"
                )
            out.append(
                f'<path d="{" ".join(segments)}" fill="none" stroke="{color}" '
                f'stroke-width="{stroke_width}" stroke-linecap="round"/>'
            )

        pins = mesh.pin_mask
        for vertex in range(mesh.n_vertices):
            if not pins[vertex]:
                continue
            out.append(
                f'<circle cx="{px(positions[vertex, 0]):.2f}" cy="{py(positions[vertex, 1]):.2f}" '
                'r="2.2" fill="#b91c1c"/>'
            )

    out.append("</svg>")
    return "".join(out)


def _config_rows(result: BenchmarkResult) -> list[tuple[str, str]]:
    scene = result.scene
    rows = [
        ("Scene", f"{scene.name} ({scene.source})"),
        ("Grid", f"{scene.rows} × {scene.cols} vertices ({scene.n_vertices} total)"),
        ("Rest spacing", f"{scene.spacing:g}"),
        ("Vertex mass", f"{scene.vertex_mass:g}"),
        ("Gravity", "(" + ", ".join(f"{g:g}" for g in scene.gravity) + ")"),
        ("Time step", f"{scene.dt:g}"),
        ("Frames", str(result.frames)),
        ("Damping β", f"{scene.damping:g}"),
        (
            "Stiffness (structural / shear / bending)",
            f"{scene.k_structural:g} / {scene.k_shear:g} / {scene.k_bending:g}",
        ),
        ("Pins", ", ".join(f"({r}, {c})" for r, c in scene.pins) if scene.pins else "none"),
        ("Tolerance", f"{result.tolerance:g}"),
        ("Iteration cap", str(result.max_iterations)),
        (
            "Policy",
            result.policy
            if result.policy != "fixed"
            else f"fixed ({result.policy_iterations} iterations)",
        ),
        ("SOR ω", f"{result.omega:g}"),
        ("Start mode(s)", ", ".join(sorted({v.start_mode for v in result.variants}))),
        (
            "Dense reference",
            f"enabled (free DOFs ≤ {result.dense_limit})"
            if result.dense_reference
            else "disabled"
            + (f" (limit {result.dense_limit})" if result.dense_limit else ""),
        ),
    ]
    return rows


def _summary_table(result: BenchmarkResult) -> str:
    header = (
        "<thead><tr>"
        '<th scope="col">Solver</th>'
        '<th scope="col" class="num">Converged</th>'
        '<th scope="col" class="num">Iterations mean</th>'
        '<th scope="col" class="num">Iterations max</th>'
        '<th scope="col" class="num">Matvecs total</th>'
        '<th scope="col" class="num">Max rel. residual</th>'
        '<th scope="col" class="num">Max dense error</th>'
        '<th scope="col" class="num">Pin drift</th>'
        '<th scope="col" class="num">Final energy</th>'
        "</tr></thead>"
    )
    rows = []
    for variant in result.variants:
        frames = variant.frames
        converged = sum(1 for metric in frames if metric.converged)
        total = len(frames)
        state = f"{converged}/{total}"
        state_class = "ok" if converged == total else "warn"
        iterations = [float(metric.iterations) for metric in frames]
        dense = [
            metric.dense_max_abs_error
            for metric in frames
            if metric.dense_max_abs_error is not None
        ]
        max_rel = max((metric.rel_residual for metric in frames), default=0.0)
        drift = max((metric.pin_drift for metric in frames), default=0.0)
        final_energy = frames[-1].total_energy if frames else 0.0
        matvecs = sum(metric.matvecs for metric in frames)
        rows.append(
            "<tr>"
            f'<th scope="row">{_esc(variant.label)}</th>'
            f'<td class="num {state_class}">{state}</td>'
            f'<td class="num">{_fmt(_mean(iterations), 5)}</td>'
            f'<td class="num">{max(iterations) if iterations else 0:.0f}</td>'
            f'<td class="num">{matvecs:,}</td>'
            f'<td class="num">{_fmt(max_rel, 3)}</td>'
            f'<td class="num">{_fmt(max(dense), 3) if dense else "—"}</td>'
            f'<td class="num">{_fmt(drift, 3)}</td>'
            f'<td class="num">{_fmt(final_energy, 6)}</td>'
            "</tr>"
        )
    return (
        '<div class="scroll"><table>'
        "<caption>Per-solver results over the whole run. Converged counts frames whose "
        "final relative residual met the tolerance.</caption>"
        + header
        + "<tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _config_table(result: BenchmarkResult) -> str:
    rows = "".join(
        f'<dt>{_esc(key)}</dt><dd>{_esc(value)}</dd>' for key, value in _config_rows(result)
    )
    return f"<dl>{rows}</dl>"


_CSS = """
:root{color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:#f8fafc;color:#0f172a;font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.skip{position:absolute;left:-9999px}
.skip:focus{left:12px;top:12px;background:#fff;padding:.5rem .75rem;border-radius:6px;z-index:10;color:#0f172a}
header,main,footer{max-width:1140px;margin:0 auto;padding:0 20px}
header{padding-top:40px}
h1{font-size:clamp(1.6rem,3vw,2.1rem);margin:0 0 .35rem;letter-spacing:-.01em}
h2{font-size:1.2rem;margin:0 0 .6rem}
h3{font-size:1rem;margin:1rem 0 .3rem}
p{margin:.4rem 0}
.lede{color:#334155;max-width:78ch}
.badges{display:flex;flex-wrap:wrap;gap:.5rem;margin:.85rem 0 0;padding:0;list-style:none;font-size:.85rem}
.badges li{background:#e2e8f0;color:#1e293b;border-radius:999px;padding:.15rem .7rem}
section{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:18px 20px 20px;margin:18px 0}
.scroll{overflow-x:auto;margin:6px -4px;padding:0 4px}
table{border-collapse:collapse;width:100%;font-size:.9rem}
caption{text-align:left;padding:.4rem 0;color:#475569;font-size:.85rem}
th,td{padding:.42rem .6rem;border-bottom:1px solid #e2e8f0;text-align:left;vertical-align:top}
thead th{background:#f1f5f9;font-weight:600;white-space:nowrap}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.warn{color:#b91c1c;font-weight:600}
.ok{color:#047857}
figure{margin:8px 0 0;padding:0}
figure svg{display:block;width:100%;height:auto}
figcaption{font-size:.85rem;color:#475569;margin-top:6px}
.legend{display:flex;flex-wrap:wrap;gap:.4rem 1.2rem;list-style:none;padding:0;margin:.5rem 0 0;font-size:.85rem;color:#334155}
.legend li{display:flex;align-items:center;gap:.45rem}
.legend svg{flex:none}
dl{display:grid;grid-template-columns:max-content 1fr;gap:.3rem 1.1rem;margin:.4rem 0;font-size:.9rem}
dt{color:#475569}
dd{margin:0}
ul.notes{margin:.4rem 0;padding-left:1.2rem;color:#334155;font-size:.92rem}
ul.notes li{margin:.3rem 0}
footer{padding:24px 20px 40px;color:#64748b;font-size:.85rem}
@media (max-width:640px){header,main,footer{padding:0 12px}section{padding:14px 12px}table{font-size:.82rem}dl{grid-template-columns:1fr}dt{margin-top:.4rem}}
"""


def render_report(result: BenchmarkResult) -> str:
    """Render the complete standalone report as one HTML string."""
    scene = result.scene
    convergence = _convergence_series(result)
    iterations = _iteration_series(result)
    energy = _energy_series(result)
    mesh_svg = _mesh_chart(result)

    convergence_svg = _chart(
        chart_id="convergence",
        title="Relative residual convergence on the final frame",
        desc="Residual history of every solver on the last simulated frame, "
        "plotted as relative residual against iteration number.",
        x_label="iteration",
        y_label="relative residual",
        series=convergence,
        y_log=True,
        reference=result.tolerance,
        reference_label=f"tol = {result.tolerance:g}",
    )
    iteration_svg = _chart(
        chart_id="iterations",
        title="Iterations per frame",
        desc="Number of iterations each solver needed on every simulated frame.",
        x_label="frame",
        y_label="iterations",
        series=iterations,
    )
    energy_svg = _chart(
        chart_id="energy",
        title="Total mechanical energy per frame",
        desc="Kinetic plus elastic plus gravitational potential energy after each frame.",
        x_label="frame",
        y_label="total mechanical energy",
        series=energy,
    )

    charts = [
        (
            "convergence",
            "Convergence on the final frame",
            convergence_svg,
            convergence,
            (
                "Every series starts from its own initial guess. The dashed line marks the "
                "configured tolerance."
            ),
        ),
        (
            "iterations-per-frame",
            "Iterations per frame",
            iteration_svg,
            iterations,
            (
                "A frame counts iterations until the relative residual meets the tolerance or "
                "the budget is exhausted."
            ),
        ),
        (
            "energy",
            "Mechanical energy",
            energy_svg,
            energy,
            (
                "Energy is kinetic + elastic + gravitational potential, evaluated after each "
                "implicit step. Under implicit Euler with damping the curve should not climb."
            ),
        ),
    ]

    figures = []
    for chart_id, heading, svg, series, caption in charts:
        figures.append(
            f'<section aria-labelledby="{chart_id}-heading">'
            f'<h2 id="{chart_id}-heading">{_esc(heading)}</h2>'
            + _legend_html(series)
            + f"<figure>{svg}<figcaption>{_esc(caption)}</figcaption></figure>"
            + "</section>"
        )

    mesh_section = (
        '<section aria-labelledby="mesh-heading"><h2 id="mesh-heading">Final-frame meshes</h2>'
        "<p>Each panel shows the cloth after the last frame of that solver's own "
        "trajectory. Solid lines are structural springs, faint lines are shear springs; "
        "red dots are pinned vertices. All panels share one geometric scale.</p>"
        f"<figure>{mesh_svg}<figcaption>Bending springs are omitted from the drawing for "
        "legibility; they are part of every simulation.</figcaption></figure></section>"
    )

    summary_section = (
        '<section aria-labelledby="summary-heading"><h2 id="summary-heading">Results</h2>'
        + _summary_table(result)
        + "</section>"
        + '<section aria-labelledby="configuration-heading">'
        + '<h2 id="configuration-heading">Configuration</h2>'
        + _config_table(result)
        + "</section>"
    )

    notes = (
        '<section aria-labelledby="notes-heading"><h2 id="notes-heading">Definitions and caveats</h2>'
        "<ul class=\"notes\">"
        "<li>The frame system is <code>A = M/dt² + (1 + β/dt) K</code> restricted to free "
        "vertices, with the weighted spring Laplacian <code>(K x)ᵢ = Σⱼ kᵢⱼ (xᵢ − xⱼ)</code> "
        "and a diagonal mass matrix. Pinned rows and columns are removed (Dirichlet "
        "conditions), which keeps <code>A</code> symmetric positive definite.</li>"
        "<li>The right-hand side is <code>A xₙ + M vₙ/dt + f_spring + M g</code>. The reported "
        "relative residual is <code>‖b − A x‖₂ / ‖b‖₂</code>; Jacobi and GS/SOR recompute it "
        "after each update while CG/PCG report the recurrence residual (cross-checked "
        "against a fresh recomputation in the tests).</li>"
        "<li>The dense error column is the maximum absolute difference between the iterative "
        "solution and a dense Cholesky-direct reference solve on the same system "
        "(cross-checked against <code>numpy.linalg.solve</code> by <code>clothbench "
        "validate</code>). It is computed only when the free system has at most the "
        "configured number of degrees of freedom.</li>"
        "<li>Cold start uses the current positions as the initial guess; warm start "
        "extrapolates <code>2xₙ − xₙ₋₁</code>.</li>"
        "<li>Jacobi and CG/PCG perform one matrix-vector product per iteration. GS and SOR "
        "perform one five-colour sweep per reported iteration (five partial updates, one per "
        "colour, plus residual refreshes), so compare <em>matvecs</em> as well as iteration "
        "counts.</li>"
        "<li>Wall-clock timings are machine-specific and are written to "
        "<code>timing.csv</code> plus <code>summary.json</code>; this report intentionally "
        "omits them and contains no timestamps.</li>"
        "<li>This is a baseline harness, not a reproduction of any learned optimizer paper. "
        "No model is trained and no external service is contacted.</li>"
        "</ul></section>"
    )

    style_block = "<style>" + _CSS + "</style>"
    head = (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<meta name="generator" content="clothbench {_esc(__version__)}">\n'
        f"<title>Cloth Solver Bench — {_esc(scene.name)}</title>\n"
        '<meta name="description" content="Deterministic benchmark of Jacobi, Gauss-Seidel, '
        'SOR, CG and Jacobi-PCG on an implicit mass-spring cloth.">\n'
        + style_block
        + "\n</head>\n<body>\n"
    )

    header = (
        '<a class="skip" href="#main">Skip to content</a>\n<header>\n'
        f"<h1>Cloth Solver Bench — {_esc(scene.name)}</h1>\n"
        '<p class="lede">One mass-spring cloth, one implicit Euler step per frame, five '
        "classic iterative solvers measured with the same tolerance, initial guesses and "
        "matrix-free operator. The table and charts below come from a single deterministic "
        "run.</p>\n"
        '<ul class="badges">'
        f"<li>{scene.rows} × {scene.cols} grid</li>"
        f"<li>{result.frames} frames</li>"
        f"<li>tol = {result.tolerance:g}</li>"
        f"<li>policy: {_esc(result.policy)}</li>"
        f"<li>clothbench {_esc(__version__)}</li>"
        "</ul>\n</header>\n<main id=\"main\">\n"
    )

    footer = (
        "\n</main>\n<footer>\n"
        f"<p>Generated by clothbench {_esc(__version__)} (MIT). Self-contained: inline CSS "
        "and SVG, no JavaScript, no external fonts, no trackers, no network access.</p>\n"
        "</footer>\n</body>\n</html>\n"
    )

    body = summary_section + "".join(figures) + mesh_section + notes
    return head + header + body + footer
