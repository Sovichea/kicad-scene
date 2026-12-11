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
the full probe on `experiment/headless-kicad-backend` only.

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
