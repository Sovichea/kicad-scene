# Compact radio schematic review

**M2 · AWAITING_HUMAN_APPROVAL**

Candidate source revision `e880619012b4837325330c311c63245f261b49a6`.
The [candidate manifest](../M2-REVIEW.json) records the seven schematic
digests, project and library digests, and tool and catalog identities.
The [native KiCad plot](native-schematic.pdf) contains all seven complete
A4 pages, including their frames and title blocks.

## G2a · Functional blocks

All six child pages passed checks for topology, direct wiring, junctions,
power and ground scope, upright adjacent fields, and clearance around pins,
symbols, fields and wires. The native KiCad plots were opened at page and
circuit-block scale after the corrections.

| Page | Result | Observations and spacing decisions |
| --- | --- | --- |
| 2 · GPIO and debug | PASS | U1A shows physical numbers and PA01/SWCLK, PA02/SWDIO and PA03/SWO. Header pins align with the MCU, reset leaves via the hierarchical port, and the short power and ground loops clear the signal rows and 11 unused GPIO marks. The grounds on the upper header pins loop outside the signal rows to keep all connector wires direct. |
| 3 · Clock and reset | PASS | U1B shows PD01/LFXTAL_I and PD00/LFXTAL_O with numbers 55 and 56. The 39 MHz and 32.768 kHz branches terminate at their own pins. C26/C27 have legible fields and actual DNP marks. The pull-up and capacitor share a T junction with the MCU and reset port. Width accommodates the crystal fields and separated return rails. |
| 4 · MCU supply | PASS | U1C numbers remain visible beside dedicated bypass groups. Filtered RFVDD and PAVDD branches are distinct, bottom ground pins join one return, and VREGSW has an explicit no-connect. Spacing accommodates capacitor values and keeps adjacent +3V3 and GND symbols distinguishable. |
| 5 · RF matching | PASS | Moved the complete circuit right 34 grid steps (43.18 mm) to clear the A4 border. U1D and balun names and numbers are readable. Matched differential branches, their bridge, balun bias and ground, antenna shunts, and the receive path are individually traceable. Longer runs span the ladder and follow the receive branch under the TX network without crossings. |
| 6 · SPI flash | PASS | U1E shows numbered PC00/MOSI, PC01/MISO, PC02/SCLK and PC03/CS# roles. Reproduced an overlap between RESET/SIO3 and GND in the stock flash drawing. The local derivative extends the bottom body and moves ground pin 4 down 5.08 mm, clearing both labels while retaining pin identities, types and footprint. Longer direct SPI spans clear the CS pull-up and leave room for the two lower straps. |
| 7 · USB supply | PASS | VBUS runs left to right through the enabled LDO. Both capacitor pairs use aligned rails and explicit GND. The connector shield and return are visibly joined, and D+, D−, ID and regulator NC have separate marks. Parallel capacitor spacing allows values beside the bodies. |

The source references for the assigned pin roles are the EFR32FG25 Rev 1.2
Clock Out QFN56 pin table and alternate-function table, and the BRD4270B
serial flash mapping. The SPI functions are firmware assignments.
[EFR32FG25 datasheet](https://www.silabs.com/documents/public/data-sheets/efr32fg25-datasheet.pdf)
[BRD4270B UG536, section 5.4](https://www.silabs.com/documents/public/user-guides/ug536-brd4270b-user-guide.pdf#page=22)

## G2b · Complete schematic

| Check | Result | Evidence |
| --- | --- | --- |
| Paper, hierarchy and interfaces | PASS | Page 1 groups six named sheet instances in two rows. RESET is explicitly wired between GPIO and clock. The shared +5V, +3V3 and GND names resolve globally. Page sizes, hierarchy labels, title blocks and drawing bounds were reviewed together. |
| Native plots at page and block scale | PASS | All seven pages inspected. The RF border crowding and flash overlap found on first reproduction are corrected. Each child page now carries the M2 revision label. |
| Strict standalone ERC | PASS | Exit 0, zero findings and zero unsupported constructs. The full JSON report is in the local output. |
| Native load, libraries and ERC | PASS | KiCad 10.0.8 loaded all seven sheets and returned zero errors and warnings with the generated native tables. The first run reported six missing Compact footprint links. Project-local caches resolve 15 exact footprints and seven symbol libraries. All 56 pin inventories match numbered copper pads. [Native ERC report](native-erc.json) |
| Independent serialized connectivity | PASS | The Python checker compares KiCad XML with M1 intent. All 56 parts, 206 physical pins, 188 connected pins, 47 partitions and 18 explicit no-connects agree. It also checks shared net names, assigned MCU names, MPNs, footprints, and C26/C27 native DNP flags. [Parity report](native-netlist-parity.json) |
| Reproduction and review package | PASS | Two clean generator runs produced byte-identical outputs. The reviewed native plot and reports are attached to this record. |

## Reproduce locally

Use the local directory containing the package pinned in the manifest. The
symbol and footprint source for Compact is under [library/](../library/).
From the repository root, with KiCad 10.0.8 on PATH, run:

```sh
npm --prefix packages/renderer install --no-package-lock
npm --prefix packages/renderer run build
python -m kicad_scene library build --symbols demo/compact-radio/library/symbols --footprints demo/compact-radio/library/footprints --output outputs/compact-m2-library --source-version compact-radio-local
node demo/compact-radio/generate-schematic.mjs <pinned-catalog-directory> outputs/compact-m2-library/api/v1 outputs/compact-m2-reviewed
python -m kicad_scene erc outputs/compact-m2-reviewed/radio.kicad_sch --strict --format json > outputs/compact-m2-reviewed/standalone-erc.json
kicad-cli sch erc --format json --exit-code-violations -o outputs/compact-m2-reviewed/native-erc.json outputs/compact-m2-reviewed/radio.kicad_sch
kicad-cli sch export netlist --format kicadxml -o outputs/compact-m2-reviewed/native-netlist.xml outputs/compact-m2-reviewed/radio.kicad_sch
python demo/compact-radio/check-schematic-netlist.py outputs/compact-m2-reviewed
kicad-cli sch export pdf -o outputs/compact-m2-reviewed/pages.pdf outputs/compact-m2-reviewed/radio.kicad_sch
kicad-cli sch export svg -o outputs/compact-m2-reviewed/native-svg outputs/compact-m2-reviewed/radio.kicad_sch
```

## Electrical and hardware qualification

This review verifies the schematic against the requested M1 inventory.
The [M1 electrical review](../M1-ELECTRICAL-REVIEW.md) still records its
qualification limits and lacks formal M1 acceptance. Before hardware
release, confirm effective capacitance across bias, tolerance and
temperature, and validate supply margin and rail ordering under RF and
startup loads. Validate oscillator startup, load and drive, RF matching
and launch on the selected stackup, regulator thermal behavior, land
patterns and assembly, firmware configuration, EMC and regulatory
performance. Mechanical anchors are a separate approval for placement.
