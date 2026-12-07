# Uno-compatible DC PDN demonstration

This is the DC power-delivery screening record for the reviewed Arduino UNO
Rev3e routed candidate (68.58 x 53.34 mm). It uses the actual filled copper,
explicit ground return, via barrels and the recorded four-layer stackup. It is
not an AC, transient, thermal or hardware measurement.

## Run it

From the repository root, generate the project first, then solve the PDN stage:

```sh
kicad-scene generate project demo/uno-compatible
kicad-scene generate pdn demo/uno-compatible
```

The generator copies [intent.json](intent.json) into the native project under
`build/project/simulation/pdn/` and writes results beside it. The
single-file review, including the PDN heatmaps, is written by:

```sh
kicad-scene generate preview demo/uno-compatible
```

## Results

The intent uses a 0.2 mm base mesh, a 0.14 mm convergence mesh, four coverage
samples per cell, 25 C and provisional load budgets.

| Scenario | Worst load | Coarse drop | Fine drop | Delta | Total loss | Status |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `usb-powered` | `header5-j2` | 12.760 mV | 12.695 mV | 0.065 mV | 2.464 mW | qualified |
| `dc-powered` | `header5-j2` | 31.697 mV | 31.485 mV | 0.212 mV | 15.155 mW | qualified |

Both scenarios passed the 2 mV convergence tolerance and their defined
provisional budgets. Current-conservation residuals were below 3.3e-7 A and
power-balance residuals below 2.9e-9 W. No isolated copper was reported in
these runs.

With the same intent at baseline revision `d5d9633`, the fine-mesh drops
were 14.177 mV and 34.366 mV for USB and DC power respectively. The results
above use the widened power copper. See the
[layout measurements](../../../../skills/kicad-engineering/references/knowledge/uno-linear-usb-layout.md#power-copper-necks).

## Limitations

- All load currents are provisional engineering budgets, not measured hardware
  consumption.
- The model is DC conduction only. It excludes AC impedance, startup, transient
  response, regulator dynamics, capacitor ESR/ESL, thermal coupling, EMI and
  hardware measurements.
- The upstream USB/external-DC selection and regulator input paths are outside
  the copper-only model. The scenario names describe the intended source
  context, not a verified input-path analysis.
- A qualified solver result means the defined DC model met its convergence and
  budget checks. It is not electrical qualification, a DRC waiver or a
  manufacturing release.

See [PDN analysis](../../../../docs/PDN.md) for the schemas, solver and general
limits. See the [demo README](../../README.md) for the routed-copper and native
project provenance.
