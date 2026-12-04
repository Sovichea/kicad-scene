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
   weights and process. Plan fixed mechanical anchors, critical loops,
   decoupling, reference planes and protected regions. Use the checkout's
   `packages/authoring/pcb.mjs` Board API to compose a pcb-geometry/1 board.
   Retain complete selected native footprint definitions and hashes.
5. Resolve effective constraints, verify schematic-to-PCB parity, and route
   with explicit intent (see [routing](routing.md)). Use the same profile for
   every candidate and final DRC.
6. Follow [delivery](delivery.md), including final serialized-board checks.

For a reproducible example, from the compatible checkout run:
```sh
node demo/buck-converter/generate.mjs https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ outputs/buck
kicad-scene erc outputs/buck/buck.kicad_sch --strict
kicad-scene parity outputs/buck/buck.kicad_sch --board outputs/buck/board.json --strict
```
The demo is a reference for the API and workflow, not a substitute for the
user's circuit design. The example explicitly authors geometry; it does not
prove arbitrary automatic placement or routing.
