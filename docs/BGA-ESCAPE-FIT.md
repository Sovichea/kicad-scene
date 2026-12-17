# Local BGA escape-fit preflight

Run the read-only geometry screen before executing an explicitly planned BGA
escape. Inspect the actual footprint on the current PCB, not a package drawing,
typical pitch, or router default. The tool takes one reference and explicitly
proposed dimensions and sites.

    kicad-scene escape-fit board.kicad_pcb --spec escape.json

Also available as
`kicad_scene.routing.escape_fit.diagnose(native_path, spec_dict)`. Use the
native PCB or KiCad project; convert unsupported legacy files in a scratch
copy and preserve their actual settings before using them. Position and size
inputs are millimetres in native board coordinates. This is a diagnostic,
not an autorouter, fabricator qualification, or fanout witness.

## Input example

    {
      "schema": "pcb-escape-fit/1",
      "ref": "U2",
      "track_checks": [
        {
          "id": "A26 launch",
          "pad": "A26",
          "layer": "F.Cu",
          "points": [[74.799999, 89.9], [75.049999, 90.15]],
          "width_mm": 0.082
        }
      ],
      "via_checks": [
        {
          "id": "A26 site",
          "pad": "A26",
          "at": [75.049999, 90.15],
          "types": [
            {"id":"laser","type":"micro","span":["F.Cu","In1.Cu"],"diameter_mm":0.254,"drill_mm":0.100},
            {"id":"through","type":"through","span":["F.Cu","B.Cu"],"diameter_mm":0.300,"drill_mm":0.150}
          ]
        }
      ]
    }

The unique pad number selects the real net and effective local class. A
track check is one finite straight centerline; it does not search adjacent
paths. Supply the intended width, not an automatically narrowed trial. The
tool records the supplied width, the class nominal, and applicable hard
width limits independently. `clearance_mm` optionally raises the clearance
floor for a track or via check; it cannot reduce resolved native values.
Check each section and site of a proposed launch independently.

List only genuinely allowed candidate via technologies from the project and
fabrication stackup. Valid types are `micro`, `blind`, `buried`, and
`through`; spans must be ordered native copper layers and structurally
consistent with the selected technology. Optional `layer_diameters_mm` inside
a type supplies an explicit land diameter on individual layers of its span.
All other layers use the unchanged supplied diameter. A smaller native rule
or alternate type is not silently selected or applied. A track can leave its
own pad; a via overlapping pad copper is rejected, including same-net pads.
There is no thermal-pad via-in-pad exception in this interstitial screen.

## Reading the result

- `does-not-fit`: known local violation. Compare requested and maximum
  dimensions, shortage, limiting layer and pad(s). A maximum is for this
  site/centerline, not a proposed new design width or a global upper bound.
- `local-fit`: positive calculated local clearance margin after applying the
  known local clearance bounds; it does not imply a viable route or minimum
  manufacturing margin. A via check aggregates to this state if at least one
  of its explicitly allowed options fits locally. Other failed options remain
  visible and are never applied.
- `tight-fit`: a zero or numerically negligible geometry margin, not accepted
  as a usable result. Choose a different site or another explicitly allowed
  candidate and check again; do not rely on exact mathematical contact.
- `unsupported`: a positive conclusion cannot be drawn from the available
  evidence, for example an unsupported relevant pad shape, missing pad field
  on the requested layers, or unresolved conditional bounds that could
  invalidate the proposed geometry. An invalid option or ambiguous input
  is an error, not an inferred replacement.

For a straight or radial test at a known site the diameter/width budget is
twice the minimum of (centerline/site to foreign land copper distance minus
the pair's required clearance). The actual centerline or fixed site and
transformed pad geometry matter. Cu layers are checked only within the
declared via span. Applicable native board outlines, edge clearance and hard
track/via keepouts are screened too. This does **not** evaluate other
components, existing or planned track/via copper, plane antipads or
discontinuities, solder mask or drill-spacing legality, board-level channel
capacity, simultaneous launches, destination connectivity, impedance,
reference integrity, or fabrication qualification. Use the launch in an
explicit simultaneous fanout plan, then inspect the actual candidate and
its return paths in native KiCad.

## Pinned real-board replay

- [Antmicro OSM-L](https://github.com/antmicro/osm-l-bmc-som/tree/241e7d299ee2facb4149a8df5f21f0102b09e6a9),
  Apache-2.0. Use the placed-only 10-layer copy with its original project,
  schematic, keepouts and rule files, not the source copper. With 0.50 mm
  pitch and 0.254 mm lands, the A26 site is limited by A25 on F.Cu. The
  0.254/0.100 mm F.Cu→In1 microvia has 0.09955 mm nearest local copper gap
  against 0.082 mm clearance; the 0.300/0.150 mm through-via option at the
  same site has only 0.07655 mm gap (maximum diameter 0.28911 mm,
  diameter shortage 0.01089 mm). A separate native KiCad DRC comparison of
  the three-SPI launch reproduced that distinction; it was not a full route.
- [OrangeCrab r0.2.1](https://github.com/orangecrab-fpga/orangecrab-hardware/tree/c511d569fe2af39467041f888bc231020f40c6ac/hardware/orangecrab_r0.2.1),
  CERN OHL v1.2. Upgrade a scratch copy of the placed-only PCB with
  KiCad 10 and mechanically carry forward its original embedded net-class
  definitions/assignments; upgrading the PCB file alone does not create a
  modern class project file. The 0.50 mm pitch / 0.230 mm land example for
  U3.A2 RAM_A14 uses the native 0.121 mm DDR3 control class nominal, and
  0.0889 mm clearance. The example lane at X=165.35→165.55, Y=97.900001,
  F.Cu between U3.A3/A4 only permits 0.0922 mm. The tool reports the
  0.0288 mm shortage and does not change its scope or width.

The standard regression suite requires neither fixture nor native KiCad.
Set `KICAD_SCENE_ANTMICRO_ESCAPE_BOARD` and
`KICAD_SCENE_ORANGECRAB_ESCAPE_BOARD` to the prepared files to replay both
actual boards in `tests/test_escape_fit.py`.
