# Headless native CAD backend experiment

This is an isolated feasibility probe, not a production integration. The
upstream Python worker is pinned to `efb5ad6bfc19a165d156dc3615525d3f474d4acd`
from [KiCAD MCP Server](https://github.com/mixelpixx/KiCAD-MCP-Server).
No upstream code is vendored. Its MIT license applies to upstream code.
The experiment does not launch Node, an MCP server or a CAD GUI.

## Reproduce

Use a KiCad 10 installation that exposes `pcbnew` to the matching Python
interpreter. Install KiCad Scene and the upstream Python requirements in an
isolated environment (system site packages may be needed for `pcbnew`).
Check out the pinned revision of the upstream repository. Then run:

```sh
python -m pytest -q experiments/headless-kicad-backend/test_probe.py
python experiments/headless-kicad-backend/probe.py \
  --upstream /path/to/KiCAD-MCP-Server \
  --worker-python /path/to/python \
  --output /path/to/new-output-directory
```

Use `--prepare-only` without upstream for local synthetic fixture preparation.
This does not test actual backend interoperability. The protocol test uses an
echo process solely to test request correlation, timeouts and environment
filtering. The CI workflow installs the actual upstream dependencies and runs
the full probe on the integration branch, pull requests to `main`, and
`main` after merge.

## Acceptance and evidence

- Generate a two-child hierarchy from synthetic approved-intent fixtures,
  using actual Python SchematicPlan geometry, explicit wires, a T-junction,
  fields, hierarchical terminals and intentional no-connects. Do not use
  upstream batch net-label wiring or enable pin snapping.
- Compare reviewed geometry against native readback, independent Scene pin
  partitions and native KiCad XML netlist; require successful native ERC and
  three native plots. Compare embedded symbol pin and drawing primitives.
- Move and rotate one footprint on a synthetic PCB and verify native pad
  positions, shapes, nets, poses, outline and unrelated copper against the
  reviewed Python BoardPlan target. Native DRC execution is captured, not a
  clean-board claim: this is a deliberately incomplete routing fixture.
- Worker errors, partial batch failures, malformed/missing replies, and
  geometric or connectivity mismatches are failures. Never replay an
  uncertain write. The report contains explicit per-domain qualification.

Only synthetic fixtures in a new output directory are sent to the worker.
Its environment omits desktop display variables, user HOME and credentials;
this is process hygiene, not a security sandbox. Do not run against real
project data. Report files, native files and worker logs are CI artifacts.
No production authoring API or milestone policy is changed by this probe.

## First real worker run and follow-up

Run [48760025528](https://github.com/Sovichea/kicad-scene/actions/runs/48760025528)
confirmed all upstream operations, native and Scene pin partitions, three plots,
and PCB placement/copper parity. The raw schematic was not qualified: the
worker hardcodes hierarchical label size/justification, and native ERC reported
six missing fixture library warnings (no electrical errors). The follow-up
installs the fixture's project and footprint library rather than suppressing ERC.
It preserves raw worker output and results, then tests an explicitly separate
hybrid candidate with only hierarchical label effects replaced by reviewed
effects. Any unexpected geometry, ambiguous label identity, worker failure,
remaining ERC violation or connectivity mismatch still fails. A successful
hybrid run is reported as `passed_with_adapter`, never as raw backend parity.
The scope remains the synthetic fixture, not production qualification.


## Reusable Python adapter increment

The experiment now exercises the package's `headless_backend.HeadlessBackend`
and `headless_compose.sheet_commands` rather than a fixture-specific worker
transport. Use `manifest(source)` to capture the expected source baseline
before reviewing the operation. Execute against a **new, separate output
directory**, with relative project paths and a caller-supplied independent
readback verifier. The worker checks its pinned clean upstream checkout,
stages the source, executes sequential correlated commands, stops at the
first failed or uncertain operation and never replays a write. Source and
candidate hashes are checked before and after verification. Neither failed nor
qualified candidates replace the source automatically. Reports and raw files
are retained. Only trusted source trees and operation records are supported;
process isolation and path checks are not a security sandbox.

The raw hierarchy remains separately qualified or rejected; the label
formatting adapter operates on a different candidate, with separate readback
and a source manifest. The compiler maps reviewed SchematicPlan geometry
without choosing placement or routing. It explicitly rejects unsupported
mirrors, multi-unit/body variants, power symbols, annotations, arbitrary
field formatting and other unqualified inputs rather than silently
approximating them. The supplied library and project configuration must match
the reviewed definitions.

The branch CI also checks the real worker stops after an invalid PCB move,
without sending the next valid mutation or save. Additional exploratory
capabilities (back-side placement and a connected symbol move) have separate
qualification flags. Their failure is not a qualification of those operations
and does not erase the original proven capability results. The overall gate
still requires the hierarchy and front-side PCB transaction to pass.

The worker remains an opt-in backend with explicitly supported operations;
no Node process is needed for the probe. The Python routing and milestone
changes in the integration branch are independent of worker availability.
Existing default installation does not silently install the upstream worker.

## Local discovery (no network)

Configure an already installed, clean pinned checkout and its matching KiCad 10 interpreter with `KICAD_SCENE_HEADLESS_UPSTREAM` and `KICAD_SCENE_HEADLESS_PYTHON`. Run `kicad-scene capabilities --probe-headless --format json` or `setup --yes --offline --check-headless`. Ordinary discovery does not launch a CAD worker. Explicit probing verifies the checkout and imports pcbnew in the configured interpreter. This reports binding availability, not operation qualification. `configured_backend()` resolves the same configuration for the public Python transaction API. Offline installation of the pinned worker/dependencies remains an administrator-managed prerequisite; setup does not download it silently.


## Integration and qualification boundary

Software regression and board-level acceptance are distinct. The headless
qualification workflow checks the full Python suite, skill structure, installed
wheel, fanout and milestone guards, and the pinned native worker fixture.
A successful worker fixture with a formatting adapter is not raw native parity
or proof of arbitrary real-project support. Preserve fail-closed behavior for
unsupported inputs and continue to require independent verification.

The framework can be integrated without promoting an incomplete project.
A project remains blocked at its applicable engineering gate until its exact
approved placement and constraints, simultaneous fanout, critical routing,
actual filled copper, complete connectivity, electrical checks, native
verification and reproducibility requirements are satisfied. A private board
diagnostic, partial route, bounded search timeout, or CI success is not a
substitute for that evidence. In particular, trial power polygons must be
co-designed with adjacent escapes and verified on actual filled copper; an
outline, track-only search or nominal netclass width is not proof of power
routing feasibility. Unsupported polygon authoring or electrical verification
must remain explicitly pending rather than being silently approximated.

Before integrating, review the exact branch revision and its CI; disclose any
outstanding representative real-board qualification. If integration proceeds
before that qualification is complete, treat it as a software-only integration
decision, not a manufacturing release or a waiver of M3–M6 acceptance.
Private design files and diagnostic artifacts are not part of the public
repository.
