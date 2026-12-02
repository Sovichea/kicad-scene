# P11 Kelvin-sensing evidence

Evidence class: **simulation with geometry-extracted copper resistance and an assumed shunt TCR**.

| variant | extra copper error at 20 C | error at 45 C | predicted copper error |
| --- | ---: | ---: | ---: |
| kelvin | 0.0000% | 0.1250% | 0.0000% |
| shared | 72.9280% | 80.2182% | 72.9280% |

The Kelvin variant uses the shunt's dedicated sense pads. The shared variant taps the force traces, so the measured voltage includes the copper drop between the tap and the shunt. The shunt TCR is assumed, not measured. This is not a calibrated current-sense accuracy claim.

## Native connectivity

| variant | R1.2 tracks | R1.3 tracks | J2.1 tracks | J2.2 tracks | checks |
| --- | ---: | ---: | ---: | ---: | --- |
| kelvin | 1 | 1 | 1 | 1 | pass |
| shared | 0 | 0 | 1 | 1 | pass |

Connectivity uses actual track endpoints within 0.05 mm of the pad centre. Net names alone are not accepted as proof of connection. The shared variant intentionally leaves the shunt sense pads floating and taps the force traces at J2.
