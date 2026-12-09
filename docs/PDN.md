# Project-level DC PDN analysis

KiCad Scene provides a reproducible DC power-distribution analysis for native
PCB projects. The native board and its filled copper remain authoritative.
Simulation intent, solver execution and viewer rendering are separate
artifacts.

## Project layout

```text
my-project/
  board.kicad_pro
  board.kicad_pcb
  simulation/
    pdn/
      intent.json
      results/
        usb-powered/
          summary.json
          dc.json
        dc-powered/
          summary.json
          dc.json
  review/
    index.html
```

The intent is an engineering source. Result files are generated and carry
fingerprints for the exact board, fill, stackup and intent used by the solver.
The viewer is available before any PDN result exists for intermediate review.
For complete PCB delivery, the final routed and filled board must have
qualified, current PDN results and the full review HTML must embed them.

## Intent

The schema is `kicad-scene-pdn-intent/1`. A scenario contains one or more
rails. Each rail names a supply net and a ground net, physical source
terminals and physical load terminals. Terminals use stable `ref` and `pin`
identities, or an explicit `pad` id when a duplicate pin number must be
selected. Every source and load requires provenance. Loads require a current
and a voltage-drop budget.

```json
{
  "schema": "kicad-scene-pdn-intent/1",
  "temperature_c": 25.0,
  "material": {
    "copper_conductivity_s_per_m": 58000000.0,
    "temperature_coefficient_per_c": 0.00393,
    "plating_thickness_mm": 0.025
  },
  "mesh": {
    "cell_mm": 0.35,
    "samples_per_cell": 4,
    "convergence_cell_mm": 0.25,
    "convergence_tolerance_mv": 2.0
  },
  "scenarios": [
    {
      "id": "usb-powered",
      "rails": [
        {
          "id": "+5V",
          "net": "+5V",
          "ground_net": "GND",
          "nominal_v": 5.0,
          "max_drop_mv": 250.0,
          "sources": [
            {
              "id": "reg5",
              "ref": "U3",
              "pin": "2",
              "ground_ref": "U3",
              "ground_pin": "1",
              "voltage_v": 4.75,
              "provenance": "regulator output, worst case",
              "status": "provisional"
            }
          ],
          "loads": [
            {
              "id": "mcu5",
              "ref": "U1",
              "pin": "7",
              "ground_ref": "U1",
              "ground_pin": "8",
              "current_a": 0.02,
              "max_drop_mv": 50.0,
              "provenance": "MCU supply budget",
              "status": "provisional"
            }
          ]
        }
      ]
    }
  ]
}
```

`status` is one of `verified`, `provisional` or `estimated`. The result records
the status and provenance so a provisional current is never presented as a
measured requirement. `stackup.copper_thickness_mm` and
`stackup.layer_z_mm` may override a board without a usable native stackup.
Missing copper thickness, terminals, nets, currents or budgets are validation
errors, not silent defaults.

## Commands

```sh
kicad-scene pdn validate path/to/project
kicad-scene pdn solve path/to/project --force
kicad-scene pdn solve path/to/project --scenario usb-powered --force
kicad-scene pdn status path/to/project --format json
kicad-scene viewer path/to/project
```

`pdn solve` writes `simulation/pdn/results/<scenario>/summary.json` and
`dc.json`. `pdn status` reports existing results and whether they match the
current board, fill, stackup and intent. `viewer` generates or refreshes the
single-file review when needed and opens the project-local review page.

## Geometry and solver

The DC solver uses a structured thin-sheet finite-volume mesh over the actual
filled copper. It unions same-net pads, tracks, filled zones and via annuli per
layer, so overlapping copper is not counted twice. A high-resolution coverage
mask preserves sub-cell copper and narrow features approximately. Adjacent
cells are connected by `G = sigma * t * min(coverage_a, coverage_b)`.

Plated vias and through-hole pads connect layers through barrel resistances
derived from drill diameter, plating thickness and the stackup-derived
distance between copper layers. Supply and return networks are solved
together. Sources are fixed-voltage nodes; loads are current sinks at the
supply terminal and current sources at the return terminal. The resulting
sparse system is solved per connected component, so isolated copper is
reported and excluded rather than displayed as a valid voltage.

Current density is derived from the solved edge currents and local copper
cross-section, not from a raw potential gradient. The result also lists
current-density hotspots per net and layer so the viewer can mark significant
constrictions on the selected layer.

The solver checks current conservation, power balance, solver residual, mesh
convergence, terminal connectivity and numerical stability. A result that
does not meet its convergence tolerance is marked `unqualified`; it is not
presented as passing evidence.

## Result and freshness

`summary.json` records the scenario, acceptance state, solver name and version,
mesh, convergence evidence, terminal results, source currents, via currents,
power loss, assumptions and limitations. `dc.json` stores the structured mesh
metadata and base64 float32 arrays for net id, coverage, voltage, voltage
drop, current density and power density.

The summary records:

- `geometry_fingerprint`: native PCB file hash
- `fill_fingerprint`: filled-copper geometry hash
- `stackup_fingerprint`: stackup, material and layer-position hash
- `intent_fingerprint`: normalized simulation-intent hash

The viewer marks a result outdated when any fingerprint differs, when the
solver failed, or when convergence was not achieved. Outdated results remain
available for inspection but are never rendered as valid heatmaps.

## Viewer

The PDN view uses neutral board geometry, no per-net rainbow pad colors, and
one sequential heatmap scale for the selected quantity. The routing view uses
consistent copper-layer colors rather than unrelated colors per net. The
heatmap is clipped to actual selected-net copper, with unsolved copper gray.
Mesh pixels represent actual solved cells, not interpolated field detail.
The stored result currently contains the base mesh; the finer convergence
solve does not automatically replace it. Select mesh sizes based on actual
trace, neck, pad and via dimensions as well as run time. Converged terminal
voltage drop does not establish convergence of local current density; refine
and check local quantities separately where they are needed. Do not imply
higher numerical resolution by smoothing or resampling the image.

The project viewer PDN stage contains a large interactive board viewport and
four controls: scenario, quantity, copper layer and supply net. The supported
quantities are voltage drop, current density and resistive power density.
Sources and loads are marked on the board, and only markers for the selected
net are shown. A color scale, selected-location readout, worst-load summary,
total loss, convergence state and result status are provided. Solver details,
terminal tables, via currents, assumptions and limitations are available on
demand. The HTML is self-contained and works offline.

## Limits

This is a DC conduction model. It does not replace AC impedance, startup or
transient analysis, regulator dynamics, thermal coupling, EMI or hardware
measurement. Mesh results depend on cell size and sub-cell coverage; narrow
features below the mesh resolution are approximate and are reported as a
limitation. The Uno demonstration uses provisional current budgets and the
routed 100 x 78 mm Uno-compatible geometry. It does not establish electrical
qualification or manufacturing release.
