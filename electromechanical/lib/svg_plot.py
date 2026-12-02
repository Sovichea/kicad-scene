"""Tiny dependency-free SVG plots for committed evidence."""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape


def _scale(value: float, lo: float, hi: float, a: float, b: float) -> float:
    if hi == lo:
        return (a + b) / 2
    return a + (value - lo) / (hi - lo) * (b - a)


def line_plot(path: Path, series: list[tuple[str, list[tuple[float, float]], str]],
              title: str, x_label: str, y_label: str, width: int = 720, height: int = 420,
              x_log: bool = False, y_log: bool = False) -> None:
    """Write one SVG line plot.  Series are (label, points, colour)."""
    import math

    margin_left, margin_right, margin_top, margin_bottom = 82, 26, 48, 62
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom
    all_x = [x for _, points, _ in series for x, _ in points if x > 0 or not x_log]
    all_y = [y for _, points, _ in series for _, y in points if y > 0 or not y_log]
    if not all_x or not all_y:
        raise ValueError("empty plot")
    x_lo, x_hi = min(all_x), max(all_x)
    y_lo, y_hi = min(all_y), max(all_y)
    if x_log:
        x_lo, x_hi = math.log10(x_lo), math.log10(x_hi)
    if y_log:
        y_lo, y_hi = math.log10(y_lo), math.log10(y_hi)
    if y_hi == y_lo:
        y_hi = y_lo + 1
    pad = (y_hi - y_lo) * 0.08
    y_lo -= pad
    y_hi += pad

    def px(x: float) -> float:
        return _scale(math.log10(x) if x_log else x, x_lo, x_hi, margin_left, margin_left + plot_w)

    def py(y: float) -> float:
        return _scale(math.log10(y) if y_log else y, y_lo, y_hi, margin_top + plot_h, margin_top)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{margin_left}" y="28" font-family="sans-serif" font-size="17" font-weight="bold">{escape(title)}</text>',
        f'<rect x="{margin_left}" y="{margin_top}" width="{plot_w}" height="{plot_h}" fill="#fafafa" stroke="#888"/>',
    ]
    for index in range(6):
        frac = index / 5
        x = margin_left + frac * plot_w
        y = margin_top + plot_h - frac * plot_h
        out.append(f'<line x1="{x:.1f}" y1="{margin_top}" x2="{x:.1f}" y2="{margin_top + plot_h}" stroke="#e2e2e2"/>')
        out.append(f'<line x1="{margin_left}" y1="{y:.1f}" x2="{margin_left + plot_w}" y2="{y:.1f}" stroke="#e2e2e2"/>')
        xv = x_lo + frac * (x_hi - x_lo)
        yv = y_lo + frac * (y_hi - y_lo)
        xtext = f"{10 ** xv:.3g}" if x_log else f"{xv:.4g}"
        ytext = f"{10 ** yv:.3g}" if y_log else f"{yv:.4g}"
        out.append(f'<text x="{x:.1f}" y="{margin_top + plot_h + 20}" text-anchor="middle" font-family="sans-serif" font-size="10" fill="#444">{xtext}</text>')
        out.append(f'<text x="{margin_left - 8}" y="{y + 4:.1f}" text-anchor="end" font-family="sans-serif" font-size="10" fill="#444">{ytext}</text>')
    out.append(f'<text x="{margin_left + plot_w / 2:.1f}" y="{height - 18}" text-anchor="middle" font-family="sans-serif" font-size="12">{escape(x_label)}</text>')
    out.append(f'<text x="18" y="{margin_top + plot_h / 2:.1f}" transform="rotate(-90 18 {margin_top + plot_h / 2:.1f})" text-anchor="middle" font-family="sans-serif" font-size="12">{escape(y_label)}</text>')
    for label, points, colour in series:
        path_data = []
        for x, y in points:
            if x_log and x <= 0:
                continue
            if y_log and y <= 0:
                continue
            path_data.append(f'{px(x):.2f},{py(y):.2f}')
        if path_data:
            out.append(f'<polyline fill="none" stroke="{colour}" stroke-width="2" points="{" ".join(path_data)}"/>')
    legend_y = margin_top + 14
    for label, _, colour in series:
        out.append(f'<line x1="{margin_left + plot_w - 170}" y1="{legend_y}" x2="{margin_left + plot_w - 145}" y2="{legend_y}" stroke="{colour}" stroke-width="3"/>')
        out.append(f'<text x="{margin_left + plot_w - 138}" y="{legend_y + 4}" font-family="sans-serif" font-size="11">{escape(label)}</text>')
        legend_y += 18
    out.append("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
