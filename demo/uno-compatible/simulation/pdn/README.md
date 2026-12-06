# Uno-compatible DC PDN demonstration

This directory records the project-level PDN intent for the existing routed
100 x 78 mm Uno-compatible geometry. It is a DC distribution study, not a
redesign and not an electrical or manufacturing qualification.

## Source geometry

The analysis uses the routed source produced from the existing Uno-compatible
work:

```text
outputs/final-export-uno-compatible/routed.json
```

That source is a diagnostic routing candidate with known opens. Export it to a
native project before analysis:

```sh
python -m kicad_scene export-native \
  outputs/final-export-uno-compatible/routed.json \
  -o outputs/pdn-uno/board.kicad_pcb \
  --project outputs/pdn-uno/board.kicad_pro \
  --format json
```

The export command can return a nonzero status because the routed source still
has standalone DRC findings. The generated native board is the geometry used
by the PDN solver. Known opens include the +5 V branch at U2 pin 4, USBVCC,
USB_SCK, USB_XTAL1/2 and U_DM. The intent therefore uses U2 pin 32, the other
ATmega16U2 +5 V supply pin. The PDN solver reports disconnected terminals
instead of silently bridging them.

The official Arduino UNO Rev3e 68.58 x 53.34 mm candidate in
`source/layout-source/` is a separate diagnostic candidate and is not the
geometry analyzed here.

## Scenarios

The intent is [intent.json](intent.json). Both scenarios use the NCP1117 5 V
regulator output and the LP2985 3.3 V regulator output as ideal DC sources.
The upstream USB/external-DC selection and regulator input paths are outside
this copper-only model.

| Scenario | 5 V source | 5 V headers | 3.3 V header |
| --- | --- | --- | --- |
| `usb-powered` | 4.75 V worst case | J8 100 mA, J2 50 mA | J8 50 mA |
| `dc-powered` | 5.0 V | J8 300 mA, J2 150 mA | J8 100 mA |

Both scenarios also include the ATmega328P, ATmega16U2, power LED, LP2985
input, and LMV358 comparator loads. All currents are marked `provisional` in
the intent with their engineering source.

## Reproduce

```sh
python -m kicad_scene pdn validate outputs/pdn-uno
python -m kicad_scene pdn solve outputs/pdn-uno --force
python -m kicad_scene pdn status outputs/pdn-uno --format json
python -m kicad_scene viewer outputs/pdn-uno
```

The viewer opens `outputs/pdn-uno/board.review.html` and exposes the PDN stage
with scenario, quantity, copper layer and net controls.

## Results from the demonstration

The solver used actual filled copper, a 0.35 mm base mesh, a 0.25 mm
convergence mesh, four coverage samples per cell, 25 C, and the recorded
stackup copper thicknesses.

| Scenario | Worst load | Coarse drop | Fine drop | Delta | Total loss | Status |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `usb-powered` | `header3v3` | 9.794 mV | 9.052 mV | 0.742 mV | 0.794 mW | qualified |
| `dc-powered` | `header3v3` | 19.447 mV | 17.978 mV | 1.469 mV | 3.726 mW | qualified |

Both scenarios passed the defined provisional budgets and the 2 mV mesh
convergence criterion. Current conservation residuals were below 3e-7 A and
power-balance residuals below 1e-9 W. Two mesh nodes of isolated copper
(0.219 mm2) were excluded from voltage maps.

## Limitations

- All load currents are provisional engineering budgets, not measured
  operating currents.
- The model is DC conduction only. It does not include AC impedance, startup,
  transient response, regulator dynamics, capacitor ESR/ESL, thermal coupling,
  EMI or hardware measurements.
- The routed source has known opens. The solver reports disconnected terminals
  and isolated copper; it does not repair the board.
- Features narrower than the mesh resolution are approximated by sub-cell
  coverage. The minimum 0.15 mm track width is below half of the 0.35 mm base
  cell and is reported as a limitation.
- The upstream USB/external-DC selection and regulator input paths are outside
  the copper-only model. The scenario names describe the intended source
  context, not a verified input-path analysis.
- A qualified solver result means the defined DC model met its convergence and
  budget checks. It is not an electrical qualification, a DRC waiver or a
  manufacturing release.
