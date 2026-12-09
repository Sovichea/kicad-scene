# Project review viewer

The viewer is a project-local review artifact, not another PCB database.
It is one self-contained HTML entry point generated from the authoritative
project artifacts and the available renders and verification reports.

## Launch

From the project directory:

```sh
kicad-scene viewer
```

From another directory:

```sh
kicad-scene viewer path/to/project
kicad-scene viewer path/to/project/board.kicad_pro
```

For a headless agent:

```sh
kicad-scene viewer path/to/project --no-open --format json
```

The command returns the resolved HTML path and file URI. If a native project
has no review, or if the PCB, intent, PDN result or render artifact is newer
than the review, the exporter regenerates it before opening. Use
`--no-refresh` to open the existing file unchanged. The command uses the
operating system's default browser only when opening is requested. It does not
modify the design, start a server, install software, or claim a browser
rendered the page. A failed browser launch returns the path and a nonzero exit
status.

## Generate a single-file review

```sh
kicad-scene viewer path/to/project --export
kicad-scene viewer path/to/project --export --force
kicad-scene viewer path/to/project --export --no-open --format json
```

The exporter writes `<stem>.review.html` beside the `.kicad_pro`. Schematic,
PCB, placement, routing and PDN views are drawn by kicad-scene from the native
project. Native 3D preview images are embedded when present. For complete delivery,
`generate delivery` requires actual top/bottom 3D images and current qualified
PDN heatmaps in the HTML; intermediate reviews can show pending stages. Native
KiCad 2D plot images are not used in the review; open the native project in
KiCad for eeschema, pcbnew, layer plots and manufacturing views. Each
schematic page opens at a readable zoom; use the zoom controls, Fit for the
whole sheet, and drag to pan. The review also includes the component inventory
and verification reports found beside the project. SVG and image data is
inlined, so the result works offline without a server. A missing stage is
shown as pending, not fabricated.
Use `--quick` for the compact kicad-scene routing drawing and to skip empty
PDN SVG generation; the demo lifecycle uses it for the default preview.

An optional `review.json` in the project directory can provide the display
title, subtitle and specification rows:

```json
{
  "title": "Controller review",
  "subtitle": "Rev A candidate",
  "specification": [
    {"requirement": "Controller", "design": "ATmega328P-PU"}
  ]
}
```

## PDN results

The PDN stage automatically discovers `simulation/pdn/intent.json` and
`simulation/pdn/results/<scenario>/summary.json`. Valid results become an
interactive heatmap with scenario, quantity, layer and net controls. Outdated,
failed or nonconverged results are identified and are not rendered as current
heatmaps. See [PDN analysis](PDN.md) for the intent and result schemas.

## Artifact convention

A project directory may contain `review/index.html` even before native KiCad
files exist. For a native `board.kicad_pro`, prefer `board.review.html` or
`review/board/index.html`; the shared `review/index.html` fallback is allowed
only when there is at most one native project in the directory. If multiple
projects are present, specify the native project file explicitly. An existing
preview at a different location can be opened using `--html`, resolved
relative to the project directory.

Generated reviews are self-contained. Preserve a single stable entry point as
the design evolves. Missing stages must be visible as pending rather than
represented by fabricated artifacts.

The exporter is a review launcher, not a verification engine. It displays
artifacts that exist and marks absent evidence as pending. It does not
establish electrical performance, manufacturing acceptance or milestone
approval.
