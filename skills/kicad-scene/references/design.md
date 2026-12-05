# New schematic and PCB design

Prerequisites: documented engineering requirements, verified component
datasheets and package drawings, compatible source checkout with Node, trusted
catalog, Python tool and intended fabrication profile. Discover with
`kicad-scene capabilities --repo /path/to/kicad-scene --format json`.
The Python wheel alone does not supply the JavaScript authoring APIs.

1. Establish electrical intent: power tree, interfaces, exact MPNs, pin map,
   required connections and no-connects. Load schematic and relevant specialists.
2. Retrieve actual symbols and footprints (see [components](components.md)).
   Use the checkout's `packages/authoring/README.md` and `schematic.mjs` API.
   Compose recognizable blocks and short orthogonal local wires, inspect
   rendered sheets and validate serialized connectivity. Do not substitute
   a similarly named footprint without verifying the pin map and land pattern.
3. Run `kicad-scene erc project.kicad_sch --strict` and
   `kicad-scene netlist project.kicad_sch --strict -o netlist.json`.
   Resolve findings before layout.
4. Select appropriate manufacturing profile and stackup; confirm layers,
   weights and process. Complete the
   [manual mechanical placement gate](../../kicad-layout/references/placement/mechanical.md).
   Obtain manually specified, approved connector and mounting-hole poses,
   physical mating/access datums and mounting pattern. Present a dimensioned
   proposal if approval is needed. Freeze approved anchors, record
   mechanical keepouts and do not invent missing positions.
5. Place engineering-critical clusters around the anchors and authorize
   only bounded flexible-part optimization. Plan loops, decoupling,
   reference planes and protected regions. Use the checkout's
   `packages/authoring/pcb.mjs` Board API to compose a pcb-geometry/1 board.
   Retain complete selected native footprint definitions and hashes.
6. Resolve effective constraints, verify schematic-to-PCB parity and
   mechanical anchor poses, then route with explicit intent (see
   [routing](routing.md)). Preserve the anchors in every candidate and
   use the same profile for final DRC.
7. Follow [delivery](delivery.md), including final serialized-board checks.

For a reproducible example, from the compatible checkout run:
```sh
node demo/buck-converter/generate.mjs https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ outputs/buck
kicad-scene erc outputs/buck/buck.kicad_sch --strict
kicad-scene parity outputs/buck/buck.kicad_sch --board outputs/buck/board.json --strict
```
The demo is a reference for the API and workflow, not a substitute for the
user's circuit design. The example explicitly authors geometry; it does not
prove arbitrary automatic placement or routing.
