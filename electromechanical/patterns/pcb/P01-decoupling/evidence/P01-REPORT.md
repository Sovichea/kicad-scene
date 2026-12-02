# P01 local versus remote decoupling evidence

Evidence class: **simulation_with_extracted_parameters**.

| variant | C1 trace (mm) | C1 loop L (nH) | |Z| at 10 MHz (ohm) | 30 ns droop, bulk (mV) | 30 ns droop, no bulk (mV) |
| --- | ---: | ---: | ---: | ---: | ---: |
| local | 20.206 | 5.005 | 0.0838 | 91.84 | 173.14 |
| remote | 27.980 | 8.204 | 0.1095 | 102.14 | 214.15 |

Remote placement penalty with bulk C2: **10.31 mV** (1.11x local droop).
With C2 removed to isolate C1: **41.01 mV** additional droop.

Capacitor ESR/ESL are assumed and identical in both variants.  The comparison isolates the actual routed C1 branch geometry and is not a measurement of a physical coupon.

## Reproduce

```powershell
& "C:/Program Files/KiCad/10.0/bin/python.exe" generate.py
python evidence.py
```
