# External autorouter proof of concept

Status: isolated experiment. Native Specctra exchange and the evaluation harness
are validated on the STM32H750 Revision D1 board. Freerouting and fastroute
execution and comparative layout quality are **not yet measured**. Neither
backend was installed in the test environment and its network could not fetch
release binaries. No production code or main-branch files were changed.

## Current direction: catalog-informed agent-guided routing

A–D3 established protected exchange and localized placement/routing
feasibility. E1–E3 are frozen exploratory electrical-analysis work. F1's
compact-radio batch experiment failed native closure because of fragmented
power fills, unresolved GPIO connections and via-spacing failures. The
original radio and D3 remain unchanged. The initial screening record below
is historical, not the current experiment status.

For F2 follow [the reference-informed routing plan](generalization/ROUTE-PLANNING.md).
Consult actual reference routing geometry before choosing topology, escapes,
layers, corridors, via sites and execution order. The agent owns the
engineering choices and may use existing checkpoint routing or external
engines for planned tasks. Agent instructions may evolve with experimental
findings; do not repeat an unsuccessful method merely to follow old guidance.

## Goal and stop criteria

Decide whether to delegate general-purpose geometric routing to established
offline executables instead of developing another batch autorouter. Keep
electrical intent, placement, critical-route planning, exact geometry editing,
checkpointing and independent verification in kicad-scene.

Use the same six-layer STM32H750 board, placement, pad map, outline, plane
outlines, manufacturing minima and native schematic/rules for each run.
No microvias or added signal layers. Keep the current D1 as the connectivity
and poor-layout-quality reference. One bounded run per engine (plus a
documented repeat if configuration failed) is sufficient for the initial
decision. Do not silently relax rules or polish the entire PCB.

## Dependencies

- Python environment with the current kicad-scene package installed
  (pip install -e .); this experiment reuses its S-expression reader.
- Native KiCad 10.0.8 or compatible version: kicad-cli and a Python interpreter
  exposing pcbnew.ExportSpecctraDSN / ImportSpecctraSES.
- An independently installed, pinned executable of each engine. Use local
  subprocesses, not a hosted routing service. Record versions, binary hashes,
  license, CPU, memory and actual CLI configuration for comparisons.
- Freerouting: https://github.com/freerouting/freerouting/releases
  (v2.6.0 provides native CLI and JAR; current JAR requires Java 25).
- Fastroute: https://github.com/parisxmas/fastroute
  (Rust port, build with cargo build --release -p fastroute or use a pinned
  upstream release). Its speed claims are not our measurements.
- Keep external GPL router implementations separate executables; no bundled
  binaries or copied router source. Review license obligations before any
  distribution or deeper integration.

## Commands

From repository root, after extracting the user's stm32h750-revd1-six-layer.zip
locally, set BOARD to the full final .kicad_pcb path. Set NATIVE to the
Python interpreter (or shell-quoted argv prefix) capable of importing pcbnew.
The source board is not modified. Every output directory must be new.

```bash
P=experiments/external-autorouter
BOARD=/path/to/stm32h750-revd1-six-layer/stm32h750-dev.kicad_pcb
NATIVE=/usr/bin/python3
python "$P/test_benchmark.py" -v

python "$P/benchmark.py" --native-python "$NATIVE" \
  prepare "$BOARD" build/autorouter/prepared --width 0.102

# Use a pinned, locally available Freerouting release (example JAR command).
python "$P/benchmark.py" --native-python "$NATIVE" --timeout 1800 \
  run build/autorouter/prepared build/autorouter/freerouting \
  --signal-layers F.Cu,In3.Cu,B.Cu \
  --router-command 'java -jar /absolute/path/freerouting.jar -de {dsn} -do {ses} --gui.enabled=false --api_server.enabled=false --router.layers.routable=true,false,false,true,false,true'

# Fastroute advertises compatible CLI options; confirm the layer setting
# against the exact installed version's --help before executing.
python "$P/benchmark.py" --native-python "$NATIVE" --timeout 1800 \
  run build/autorouter/prepared build/autorouter/fastroute \
  --signal-layers F.Cu,In3.Cu,B.Cu \
  --router-command '/absolute/path/fastroute -de {dsn} -do {ses} --router.layers.routable=true,false,false,true,false,true'
```

The native CLI prefix is configurable via --kicad-cli before the subcommand.
For the supplied AppImage environment the native Python prefix was
"<AppDir>/sharun python3.11" and CLI prefix "<AppDir>/AppRun kicad-cli".
On a timeout, missing binary or nonzero router exit the harness records
failure.json, router.log and any partial session; it never treats them as
successful. A separately recovered SES can be evaluated with:

```bash
python "$P/benchmark.py" --native-python "$NATIVE" \
  evaluate build/autorouter/prepared build/autorouter/recovered \
  --signal-layers F.Cu,In3.Cu,B.Cu --session /path/to/recovered.ses
```

Inspect prepare.json before launching either engine. Both must consume
the exact same DSN hash. No in-place native project edits. The runner
imports into a separate copy of baseline, refills zones and uses independent
native DRC plus schematic parity when the root schematic is present.
A failed connectivity gate returns exit 2. Result JSON includes lengths
(straight tracks only, arc count separate), widths, layer and via counts,
structural change detection, original native-rule hashes and ignored checks.
Compare result.json files with the original reference_metrics in prepare.json.
Visually review actual board geometry with kicad-scene before drawing a
quality conclusion.

## Verified exchange pitfalls

1. The D1 project default class nominal width is 0.200 mm even though its
   native minimum and most actual tracks are 0.102 mm. Native export uses the
   nominal width. The exchange-only project copy explicitly sets 0.102 mm
   for this controlled density experiment. It does not alter original
   project settings or hard minima.
2. Native KiCad 10.0.8 exports the all-allowed BGA_ESCAPE rule area as six
   obstructing DSN keepouts. Strip only fully permissive, netless rule areas
   with placement disabled in the exchange copy. Preserve their geometry
   in the native baseline and candidate. Do not strip restrictive keepouts.
3. The three GND / +3V3 / GND zone outlines are exported as plane polygons,
   but all six DSN layers are nominally signal. Explicitly disable routing
   on In1.Cu, In2.Cu and In4.Cu in both engines. Post-import verify that
   all tracks use F.Cu, In3.Cu or B.Cu and all vias are conventional
   0.4064/0.2032 mm through vias. Do not skip GND/+3V3 connectivity.
4. DSN exports nominal clearance 102 um and a separate smd_smd clearance
   25.5 um. Native custom rules, minimum neck width, pad clearances, plane
   fill behavior and other constraints are not assumed equivalent.
   Verify the actual imported native geometry. New Freerouting versions
   support some optional native-rule inputs; characterize those separately
   instead of quietly giving one backend a different rule set.
5. Native DSN contains 221 net records, including disconnected/singleton
   pin nets, versus 138 routed electrical nets in D1. Do not score route
   completeness against the raw number of DSN net records.
6. DSN coordinates quantize geometry. A replay of existing D1 wiring
   through SES uses 0.1 um session resolution. Native rule checks, not
   exact byte parity of copper, determine connectivity and geometry acceptance.

## Local measured results (KiCad 10.0.8)

| Metric | D1 baseline routed | Prepared stripped board | SES replay control |
| --- | ---: | ---: | ---: |
| Components | 124 | 124 | 124 |
| Copper layers | 6 | 6 | 6 |
| Plane zone outlines | 3 | 3 | 3 |
| Through vias | 740 | 0 | 740 |
| Track segments | 5328 | 0 | 5328 |
| Straight track length (mm) | 4735.938990 | 0 | 4735.917477 |
| Native unconnected items | 0 | 462 | 0 |
| Other native DRC findings | 0 | 0 | 0 |
| Schematic parity findings | 0 | 0 | 0 |

The stripped baseline includes D1's final plane definitions, which explains
why it has 462 open items rather than the earlier pre-plane placement's 475.
Original versus stripped native nonrouting structural diff: zero.
Replay versus stripped native nonrouting structural diff: zero.
All original project/rule/schematic files unchanged. Three unit tests
passed. Missing executable failure detected. Empty SES negative control
reported 462 unconnected items and exit 2. The subprocess path was also
exercised by copying the control SES (not a routing engine).
Five inherited ignored native checks are preserved and reported.

To reproduce the positive control, export the original D1 board without
stripping via the native worker:

```bash
"$NATIVE" "$P/benchmark.py" _native export "$BOARD" /tmp/d1-routed.dsn
python "$P/replay.py" /tmp/d1-routed.dsn /tmp/d1-control.ses input.dsn
python "$P/benchmark.py" --native-python "$NATIVE" \
  evaluate build/autorouter/prepared build/autorouter/replay \
  --signal-layers F.Cu,In3.Cu,B.Cu --session /tmp/d1-control.ses
```

The replay helper is deliberately limited to KiCad DSN path wires and round
via padstacks at um/10 resolution. It is a test control, not a router.

## Remaining benchmark

Run both actual backends with identical input and recorded time budgets.
Compare zero-open closure, native violations, parity, width and via policy,
runtime, via count, copper length, functional-group route organization and
visual quality. A fixed-width 0.102 mm DSN is a density comparison, not
an electrically qualified design. Neither routing engine nor D1 has
demonstrated impedance, timing, power distribution or fabrication acceptance.
No result yet supports replacing the production optimizer.

If an engine succeeds, follow with a reference-informed placement comparison
and a separate experiment for protected critical-route groups, plane access
and rule translation. Do not expand this PoC into a second production router.
Limitations: flat projects, a single default net class, conventional vias,
no fixed critical-route import yet, basic geometry metrics, no automatic
backend acquisition, and no comprehensive DSN pin-level equivalence audit.
The vendor reference corpus work remains separate.
