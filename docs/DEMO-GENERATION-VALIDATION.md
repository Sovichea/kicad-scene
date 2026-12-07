# Demo generation validation

Date: 2026-12-07. Environment: Windows, Python 3.12, KiCad 10.0.8 and
CairoSVG 2.9.1.

The four standalone demo projects were generated with the shared entry point:

```sh
python demo/buck-converter/generate.py all
python demo/sensor-filter/generate.py all
python demo/uno-compatible/generate.py all
python demo/compact-radio/generate.py all
```

All four completed the `project`, `render`, `pdn` and `preview` stages. Each
generated a native project, KiCad schematic and 3D renders, a solved PDN
intent, verification evidence and a self-contained review HTML under its
ignored `build/` directory. Historical `export/` gallery artifacts were not
republished.

| Demo / scenario | Worst load drop (mV) | Coarse/fine delta (mV) |
| --- | ---: | ---: |
| Buck | 10.083 | 0.175 |
| Sensor filter | 0.008 | 0.000 |
| Compact radio | 3.933 | 0.090 |
| Uno DC | 34.585 | 0.219 |
| Uno USB | 14.246 | 0.069 |

The convergence threshold is 2 mV. This is a DC resistive PDN analysis, not
transient, thermal or frequency-domain validation. The new PDN intents use
provisional example loads described in each `simulation/pdn/intent.json`.

The sensor and buck builds passed the shared builder's standalone ERC,
parity, geometry audit, fabrication DRC, fill and serialized native
parity/DRC checks. The compact radio builder reported ERC, parity, fill and
verification clean on its generated native project. The Uno replay passed
strict standalone parity and DRC, including the reconstructed placement,
mounting holes, explicit net aliases and filled zones. KiCad 10 produced all
schematic plots and 3D renders. Native KiCad ERC/DRC and manufacturing release
were not run by this workflow, and a clean result is not electrical,
mechanical, thermal, RF or fabrication approval.

`pytest -q` reports 429 passed with 12 subtests, including the new PDN
default-material freshness, common net scale and exact float32 readout
regression. The Uno headless preview was inspected at overview scale; it shows
the copper-clipped heatmap, scenario and layer controls, and the provisional
qualification status without JavaScript errors. The other three review pages
were generated but not individually screenshot-reviewed in this run.
