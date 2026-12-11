# Manufacturer-led schematic composition

Start from established designs at two scales: the product's board outline and
interfaces (G0), then the exact component manufacturer's functional circuits
(M1/M2). The latter is required even if a similar complete board was found.
This is not a new human gate. Do not search for an arbitrary circuit solely
because the exact component has no stock KiCad symbol.

## Research and preserve the design

For each major device/subsystem, obtain the manufacturer's actual schematic,
application note, evaluation-board BOM and PCB/layout files or drawings. Inspect
the specific pages/figures, not just search excerpts. Confirm exact orderable
part, package, silicon revision, operating mode, frequency/power option, supply
configuration, stackup and applicable errata. A related family is not proof of
compatibility. Record unavailable or unsuitable references and alternatives.

- **Symbol:** reuse an exact, verified catalog symbol when suitable. For a custom
  symbol, use the manufacturer's functional units, pin groups, sides and order
  so surrounding circuitry can be drawn in the same arrangement. Preserve every
  datasheet physical number, electrical type and pin name; include verified
  selected multiplexed functions. A multi-unit symbol still has one physical
  footprint. Do not replace the manufacturer arrangement with rows of arbitrary
  GPIO numbers or label every pin. Adjust text clearance without rearranging
  unrelated functional groups; document necessary exceptions.
- **Schematic:** reproduce the actual topology and visible local arrangement:
  series chains, parallel/shunt branches, feedback, oscillators, decoupling,
  matching networks, power/ground symbols, and connector orientation. Use direct
  wires within functional subsystems rather than separate per-pin labelled stubs. Connect distinct same-sheet subsystems using meaningful local net labels when they improve clarity; preserve verified connectivity, not physical continuity across the whole sheet. Adapt native geometry with permitted
  reuse when available; for a PDF, reconstruct the drawing from the page/figure
  and compare against it before advancing. Place actual catalog definitions at
  reference-relative positions, not a generic grid. Compose one local block and
  inspect the actual render before proceeding to the next. Keep the reference
  arrangement unless requirements justify a change.
- **PCB:** preserve the manufacturer's relative placement, rotations, RF signal
  and return paths, vias, matching/decoupling placement and copper/keepout
  geometry wherever applicable. Adapt noncritical placement to the product's
  outline. At M3/M4 compare actual dimensions, pads, stackup, impedance, current,
  via/ground geometry and fabrication rules. Do not stretch a critical RF layout
  or silently substitute values merely to fit a different outline.
- **Deviations:** record the change, why it is necessary, and how its effects
  will be checked (or what remains pending). Do not copy unrelated reference
  designs, assume permission to redistribute files, or claim a reference is
  electrically qualified for a different device or stackup.

Example: for an EFR32FG25 Wi-SUN development board in an Uno outline, use the
Uno mechanical precedent and the exact FG25 sub-GHz radio board/app note for
symbol units, matching, power and oscillator arrangement. Do not copy an MG21
2.4 GHz matching network into a sub-GHz FG25 design. Other interfaces can have
separate manufacturer references. Confirm operating band and exact package
before choosing a matching network. This is an example of the method, not a
validated FG25 design or an assertion about a particular board revision.

## Targeted native reference extraction

When permitted native KiCad sources are available, inspect the specific sheet
and components, rather than re-reading the full source or inventing positions:

```sh
kicad-scene schematic-reference references/radio.kicad_pro --sheet rf.kicad_sch --ref U1 --ref L1 --ref C1 -o outputs/rf-reference.json
```

This read-only command returns actual embedded symbol pin arrangement (library
coordinates are mm, y-up), placed unit/angle/mirror and pin coordinates (mm,
y-down), plus associated local net wires. It is geometry evidence, not automatic
import, exact-device validation or licensing permission. Use source coordinates
and a consistent transform to adapt a whole block; use `placeFacing`,
`connectFacing`, `autoFields`, `fitBlock` and `readabilityReport` for small
adjustments. If only PDF drawings exist, record and inspect the actual source
page; no automated PDF-to-CAD reconstruction is claimed.

## Record reference applicability

Maintain `docs/schematic-references.json`, Git-tracked, starting at M1 and
completed as native sheets become available. For an existing schematic create a
skeleton with actual native references:

```sh
kicad-scene schematic-audit source/board.kicad_pro --template -o docs/schematic-references.json
```

The template is intentionally incomplete and cannot qualify a design. Split
records into real functional blocks; each ordinary component must be assigned
exactly once per native sheet, including MCU units across sheets. `sheet` is the
path relative to the root schematic's directory. The following illustrates the
schema; replace all example strings/refs with actual project evidence:

```json
{
  "schema": "kicad-scene-schematic-references/1",
  "blocks": [
    {
      "sheet": "rf.kicad_sch",
      "title": "Radio matching and antenna",
      "refs": ["U1", "L1", "C1", "J1"],
      "basis": "manufacturer",
      "sources": [
        {"kind": "manufacturer", "uri": "https://example.com/reference.pdf", "locator": "p. 2, RF schematic and layout figure", "revision": "actual document revision"}
      ],
      "applicability": "Exact device, package, supply, band and output power; differences recorded below.",
      "symbol_arrangement": "Reference functional RF unit, exact pin sides/order, datasheet pin numbers verified.",
      "schematic_arrangement": "Preserve matching series and shunt branches and short direct wires.",
      "pcb_arrangement": "Preserve placement and return geometry; compare exact stackup at M3/M4.",
      "deviations": [
        {"change": "Example connector change", "reason": "Mechanical requirement", "verification": "Check launch geometry and cable clearance; RF verification pending."}
      ]
    }
  ],
  "exceptions": []
}
```

`basis` is `manufacturer`, `native-reference`, `adapted`, or
`no-applicable-reference`. Source kinds: `manufacturer`, `native-reference`,
`other`, `datasheet`, `search`; use actual HTTP(S), `catalog:` IDs or `file:`
locators. For no applicable reference, include actual manufacturer searches
and explain alternatives. For ICs with at least eight pins and U/IC reference
prefixes, the audit requires manufacturer evidence or a documented unsuccessful
search. The same engineering policy applies to other relevant active devices
regardless of pin count. `deviations: []` means no known material deviation.

Each block requires a native descriptive title and useful engineering note.
An entire coherent child sheet can be a single block; when a sheet contains
several distinct blocks, each must have its own fitted native rectangle with
`dash` stroke and `none` fill, enclosing its symbols, title and notes without
including another declared block's components. Leave whitespace between frames.
The native audit rejects missing, shared or incorrectly styled frames. Do not pretend that an arbitrary grid is one circuit.

## Mandatory qualification before M2 approval

Before authoring, inspect and refine independent SVG block plans using exact catalog symbol renderings and actual pin geometry. Implement those plans in the shared JS authoring model, then review its block SVGs and local readability/composition reports, correcting discrepancies before serializing the complete candidate. Do not run full native qualification on each intermediate geometry edit. After serialization, mandatory native KiCad 10 rendering is the visual authority.
Adjust native files directly; do not regenerate from an approximate SVG.
Repeat native plotting and inspection after every adjustment. Once finalized,
reconcile the original compose workflow with native changes (source edits or
the exact-node correction replay API). Generate independently in a separate
directory, never over the inspected native project.

```sh
kicad-scene schematic-render source/board.kicad_pro -o docs/schematic-render
# Open every actual KiCad SVG at readable scale and complete review.json
# observations for every plot. After any edit, generate a fresh plot directory
# and replace docs/schematic-render only with the current reviewed evidence.
# Run your compose script plus its reconciled corrections into outputs/reproduced.
kicad-scene schematic-reproduction source/board.kicad_pro outputs/reproduced/board.kicad_sch --compose-source source/compose.mjs --compose-source source/native-corrections.json -o docs/schematic-reproduction.json
```

Omit the corrections-file argument only if the compose script directly reproduces
the finalized sheets. Include all persistent composition inputs. The reproduction
check compares the exact bytes of every native schematic sheet, and M2 rechecks
the separate reproduced files, source hashes, all plot hashes and completed
per-sheet review observations. It does not independently execute arbitrary
project scripts or authenticate visual inspection claims. If native plotting
or reproduction is unavailable, M2 is blocked. Then run an independent audit
of the authoritative native root/project:

```sh
kicad-scene schematic-audit source/board.kicad_pro --references docs/schematic-references.json -o docs/schematic-audit.json
```

This exits nonzero for blocking findings. Before correcting a saved report, check source freshness with `schematic-audit --check-report`; inspect focused native identities and corrective geometry with `schematic-diagnose`. See [Actionable native schematic diagnostics](SCHEMATIC-DIAGNOSTICS.md). It checks the native electrical graph
**and the physical wire-island graph** separately. It rejects local
passive-connected signal nets split across labelled islands, predominantly
label-only component grids, hidden interconnections between child subsystems,
unjustified long local wires, missing reference coverage and block notes,
geometry/lint conflicts, inward pin escape and wires through symbol bodies,
plus non-clean strict ERC. Global power symbols and actual bus connections
are recognized. Same-sheet labels at genuine interfaces between coherent
functional blocks are normal and often preferable to long wires; they are not
an electrical or drafting defect. They must not substitute for the topology
inside a local circuit. The audit evaluates physical islands within declared functional blocks,
including the local portion of a net that also connects other blocks.
Inter-block labels do not require exceptions. Remove obsolete exceptions
and regenerate the audit report after upgrading. Incomplete or ambiguous
block membership falls back to sheet-level checking and remains a reference
record error. Do not partition arbitrary components to evade local checks. The thresholds are
drawing heuristics, not electrical limits.

Where a named heuristic really has a legitimate exception, record it explicitly
in `exceptions` using the exact `code`, `sheet`, `target` reported, a specific
`reason` and source/evidence locator. For repeated sheet instances, include the
exact `scope` reported. Only `LOCAL_LABEL_ISLAND`, `ROOT_LABEL_ISLAND`,
`ROOT_HIDDEN_INTERFACE`, `ROOT_NO_PORTS` and `LONG_LOCAL_WIRE` can receive narrowly scoped exceptions.
For example, a power-only root child may omit all ports when its actual rails
are global. Fix stale exceptions; there is no wildcard or geometry/ERC waiver.
A reason is not proof; include it in the visual review and explain why a direct
or more compact circuit is worse. Never use exceptions to hide a component grid.

Independently compare the native netlist against the approved M1 pin/net/NC
intent. Open and inspect every exact final sheet and block render. Correct
all blockers and re-run the audit before asking for user approval; a passing
ERC alone is not sufficient. Do not request M2 approval while the audit is
missing, failing or stale. Record actual human approval only after review:

```sh
kicad-scene workflow complete M2 --schematic source/board.kicad_pro --revision CANDIDATE --evidence docs/m2-review.md --approval "actual user wording"
```

This reruns qualification, compares the saved report and binds accepted native
sheet hashes. Later changes to those native sheets invalidate M2 evidence. Older M2 records without native qualification must be reopened and checked before further gates.
Reference records and audit reports remain tracked. If reworking a previously
approved schematic, reopen M2 (or M1 if electrical intent changes). The audit
is not proof that a source was accurately read, that circuits work, that a
layout matches an application note, or that visual acceptance is complete.
Native schematic and board reference fidelity remain engineering obligations;
this is not a universal topology/layout solver or automated PDF extraction.

## Native root organization gate

For a root with child sheets, fill the template's `root_overview` record.
`description` is the exact native overview line and `specifications` is a
nonempty array of exact native specification lines. Both must be visible text
at least 1 mm high. The title block title must also occur as native free text
at least 2 mm high. These are structural checks, not validation of the truth
of specification claims. Keep the standard KiCad worksheet. For A3/A2 set
`paper` to the actual paper and record specific `paper_reason` and
`paper_evidence` identifying the smaller-page comparison.

The independent native audit measures sheet rectangle overlap, alignment
(within 2.54 mm), isolation (nearest gap over 45 mm for three or more sheets),
two-port interface Manhattan distance (over 75 mm), detour (over 1.5 times
Manhattan distance AND over 15 mm excess), bends (over four), and unrelated
interior crossings (over max(1, floor(linked signal nets / 4))). These are
initial drafting thresholds, not electrical rules; they block M2 until
recomposed. No generic exception is available for these checks. Review
`root_quality` and exact native geometry, not the authoring report alone.
Aesthetic quality, appropriateness of the functional partition and truth of
engineering annotations still require independent human/engineering review.
