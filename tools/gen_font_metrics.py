"""Generate KiCad stroke-font metrics from the installed KiCad.

Run with KiCad's bundled Python so pcbnew can act as the font oracle:

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/gen_font_metrics.py

The output is checked in as ``src/kicad_scene/data/font_metrics.json``.  Text
advances and ink extents are measured at a 1 mm text size, then stored
relative to the baseline and normalised by size, with the stroke width
removed.  Something wanting a text box expands the stored extents by half
the stroke width it will draw with.  Bold uses its own table because KiCad's
bold stroke is wider and its outlines are slightly different.
"""

from __future__ import annotations

import json
import os
import sys

import pcbnew

SIZE = 1.0
THICKNESS = {"normal": 0.12, "bold": 0.20}
REFERENCE = (10.0, 10.0)
CHARS = [chr(code) for code in range(32, 127)] + list(
    "\u00a0\u00b0\u00b1\u00b5\u00b7\u00d7\u00f7\u2013\u2014\u2018\u2019\u201c\u201d\u2026\u03a9\u03bc\u2192\u2190\u2264\u2265"
)
OUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "src",
    "kicad_scene",
    "data",
    "font_metrics.json",
)


def make_text():
    board = pcbnew.BOARD()
    text = pcbnew.PCB_TEXT(board)
    text.SetLayer(pcbnew.F_SilkS)
    text.SetTextSize(pcbnew.VECTOR2I_MM(SIZE, SIZE))
    text.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    text.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    text.SetPosition(pcbnew.VECTOR2I_MM(*REFERENCE))
    return text


def ink_box(text, value):
    text.SetText(value)
    box = text.GetEffectiveTextShape().BBox()
    origin = pcbnew.ToMM(box.GetOrigin())
    size = pcbnew.ToMM(box.GetSize())
    return (
        origin[0] - REFERENCE[0],
        origin[1] - REFERENCE[1],
        origin[0] - REFERENCE[0] + size[0],
        origin[1] - REFERENCE[1] + size[1],
    )


def right_edge(text, value):
    return ink_box(text, value)[2]


def measure_vjust(text):
    offsets = {}
    for name, value in (
        ("top", pcbnew.GR_TEXT_V_ALIGN_TOP),
        ("center", pcbnew.GR_TEXT_V_ALIGN_CENTER),
        ("bottom", pcbnew.GR_TEXT_V_ALIGN_BOTTOM),
    ):
        text.SetVertJustify(value)
        bottom = ink_box(text, "H")[3]
        offsets[name] = round(bottom - THICKNESS_CURRENT / 2, 5)
    text.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    return offsets


def measure(bold: bool) -> dict:
    global THICKNESS_CURRENT
    THICKNESS_CURRENT = THICKNESS["bold" if bold else "normal"]
    text = make_text()
    text.SetBold(bold)
    text.SetTextThickness(pcbnew.FromMM(THICKNESS_CURRENT))
    justification = measure_vjust(text)
    baseline = justification["center"]
    base_right = right_edge(text, "H")
    glyphs = {}
    unknown = []
    for char in CHARS:
        if char == " ":
            advance = right_edge(text, "H H") - right_edge(text, "HH")
            glyphs[char] = {"adv": round(advance / SIZE, 6)}
            continue
        try:
            advance = right_edge(text, char + "H") - base_right
            x0, y0, x1, y1 = ink_box(text, char)
        except Exception:
            unknown.append(char)
            continue
        if x1 - x0 <= 0:
            unknown.append(char)
            continue
        half = THICKNESS_CURRENT / 2
        glyphs[char] = {
            "adv": round(advance / SIZE, 6),
            "x0": round((x0 + half) / SIZE, 6),
            "x1": round((x1 - half) / SIZE, 6),
            "y0": round((y0 + half - baseline) / SIZE, 6),
            "y1": round((y1 - half - baseline) / SIZE, 6),
        }
    text.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_TOP)
    one = ink_box(text, "A")
    two = ink_box(text, "A\nB")
    return {
        "thickness": THICKNESS_CURRENT,
        "vjust_baseline": justification,
        "line_pitch": round((two[3] - one[3]) / SIZE, 6),
        "glyphs": glyphs,
        "unknown": unknown,
    }


def main():
    normal = measure(False)
    bold = measure(True)
    payload = {
        "version": 2,
        "generator": "kicad_scene.tools.gen_font_metrics",
        "oracle": f"pcbnew {pcbnew.Version()} stroke font",
        "size": SIZE,
        "normal": normal,
        "bold": bold,
        "ascent": 1.0,
        "descent": round(-normal["glyphs"]["g"]["y1"], 6),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1, sort_keys=True)
        handle.write("\n")
    print(
        f"wrote {OUT}: normal {len(normal['glyphs'])} glyphs, "
        f"bold {len(bold['glyphs'])} glyphs, unknown {normal['unknown'] + bold['unknown']}"
    )


if __name__ == "__main__":
    sys.exit(main())
