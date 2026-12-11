# Actionable native schematic diagnostics

Use the public CLI before inspecting implementation source. Diagnostics never
edit a schematic. Their coordinates come from the native KiCad files, in mm,
with x increasing rightward and y downward. The native KiCad plot, strict ERC,
full audit and reproducible composition remain mandatory for M2 qualification.

## Fast investigation

From the project root (use the same reference-record path as the audit):

```sh
kicad-scene schematic-audit source/board.kicad_pro --check-report docs/schematic-audit.json
kicad-scene schematic-diagnose source/board.kicad_pro --sheet flash.kicad_sch --ref U6 --local
kicad-scene schematic-diagnose source/board.kicad_pro --sheet flash.kicad_sch --ref U6 --pin 1 --code PIN_BACKWARD --local --json
kicad-scene schematic-diagnose source/board.kicad_pro --sheet flash.kicad_sch --ref U6 --local --svg outputs/u6-diagnostic.svg
```

* `--check-report` checks the native root, complete sheet-file inventory and
  SHA-256 digests, project configuration, reference record and auditor runtime
  fingerprint without geometry lint or ERC. Exit 0 means fresh sources, not a
  passing or authenticated audit. Exit 1 means stale; malformed or unreadable
  inputs are errors. Regenerate stale reports before working on their findings.
* `schematic-diagnose` defaults to human-readable text. `--json` prints structured
  JSON; `-o outputs/diagnostic.json` saves it. At least one of `--ref`, `--pin`,
  `--net`, `--code` or `--uuid` is required. Filters intersect; the matching
  finding retains its collision partners, even if they do not match the filter.
  `--sheet` is the native path relative to the root, not the displayed sheet
  title. `--scope` is the exact native hierarchical UUID path. A repeated sheet
  file can have different component references and nets in different instances.
* `--local` requires a sheet or scope. It resolves the hierarchy electrically
  but runs drawing checks only on the selected native files; it omits full
  physical-island topology and ERC. Its qualification status is `not_run`.
  Without `--local`, diagnosis uses the complete native audit. A successful
  diagnostic command means the query ran, not that the design passed.
* `--pin` takes the physical pin number (including alphanumeric numbers), not a
  parsed index. `--uuid` takes a native UUID or the preserved diagnostic item ID.
  `--net` takes the exact resolved name, including any scope prefix.
* `--radius` bounds nearby-object discovery in mm (default 5, maximum 25).
  `--limit` bounds the number of returned findings and selected objects (default
  30, maximum 200). Counts expose truncation. Nearby objects are capped at 100
  per inspection. Narrow the filters if a query is too broad.
* `--svg` is optional and requires one matching native sheet instance with
  geometry. Save it in ignored `outputs/`. It plots the parsed native strokes,
  pin anchors and directions, flagged objects, measured intersection markers
  and relevant frame clearance bands. Red is flagged, green selected, blue pin
  geometry annotation, orange clearance, gray context. Text is explanatory and
  approximate. The drawing is not the native KiCad render or acceptance evidence.

## Reading the report

Existing audit schema `kicad-scene-schematic-audit/1` and keys `code`, `sheet`,
`message`, `items`, `target`, `scope`, `sources`, `config_sha256` and
`references_sha256` are retained. Additional fields are additive:

- `generated_at` is UTC; `auditor` identifies installed version, code/data hash,
  and Shapely/GEOS runtime. M2 compares a fresh complete report against the saved
  report, ignoring only the generation timestamp. Upgrade or source change
  requires regenerating the report.
- `instance_paths` lists native instances. `objects` identifies involved objects
  independently: type, `item_id`, native UUID where available, symbol UUID,
  reference, value, library ID, unit, physical pin number/name, resolved nets,
  geometry bounds and role of visible text. Synthetic IDs are not native pin
  numbers. `native_uuid_kind` distinguishes a real pin UUID from the owning
  symbol or sheet UUID when the subobject has no UUID of its own. An unresolved
  pin identity or missing object ID is exposed rather than guessed.
- `escape` for `PIN_BACKWARD` and `PIN_NO_STRAIGHT_ESCAPE` gives the actual
  connection and body-side points, outward direction/vector, offending wire
  endpoints, the outgoing arms at that connection, and a correction direction.
  A wire that connects at the interior of a segment can have two arms. Do not
  move a wire based on the segment's serialized endpoint order.
- `WIRE_BODY` includes the closed native body polygon, the intersection location,
  extent and length. Other collisions expose their available measured values,
  intersection geometry or lint hints. `geometry_basis` distinguishes parsed
  strokes/occupied interiors from conservative text/symbol bounding boxes.
  `clearance_warnings` are preferred drafting clearances, not additional blockers.
- `guidance` describes a corrective approach. Direction suggestions do not certify
  that a candidate wire route is clear or electrically safe. Inspect the nearby
  objects and keep connectivity unchanged.

Some findings (for example a missing reference record or root title) concern a
sheet or project rather than a specific geometric object; they have no object
UUID. A geometry finding on a repeated native sheet can list all its instances.
The current renderer uses parsed body primitives and conservative text bounds;
when geometry appears suspicious, compare the actual native KiCad plot and
native netlist, then escalate a framework issue with the exact source hash and
minimal reproducer. Do not suppress a legitimate drafting rule or automatically
edit the native file. Use independent subagents where available and record
reusable verified engineering lessons with `memory learn`.

After correction, re-render the native KiCad schematic, reconcile changes into
the composition workflow, independently regenerate and verify reproduction,
then run the complete audit and electrical verification:

```sh
kicad-scene schematic-audit source/board.kicad_pro -o docs/schematic-audit.json
kicad-scene erc source/board.kicad_pro --strict
```

### Horizontal resistor value fit

`TEXT_OWN_BODY` permits readable horizontal rectangular resistor values inside
their own body. The nominal stroke-aware clearance has a 0.15 mm drafting
tolerance, capped at the body outline centerline. Negative reported clearance
means overlap with the drawn outline, not an electrical violation. A rejected
value reports `clearance_mm`, `target_mm`, `minimum_clearance_mm` and
`tolerance_mm`. Do not reduce normal text size or rearrange a circuit merely
to obtain microscopic clearance. Other field, pin, wire and PCB checks are unchanged.
