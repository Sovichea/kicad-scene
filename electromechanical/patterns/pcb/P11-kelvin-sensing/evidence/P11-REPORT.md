# P11 Kelvin-sensing evidence

Evidence class: **simulation with geometry-extracted copper resistance and an assumed shunt TCR**.

| variant | extra copper error at 20 C | error at 45 C | predicted copper error |
| --- | ---: | ---: | ---: |
| kelvin | 0.0000% | 0.1250% | 0.0000% |
| shared | 72.9280% | 80.2182% | 72.9280% |

The Kelvin variant uses the shunt's dedicated sense pads. The shared variant taps the force traces, so the measured voltage includes the copper drop between the tap and the shunt. The shunt TCR is assumed, not measured. This is not a calibrated current-sense accuracy claim.

The shared variant has two expected ERC warnings for the intentionally unconnected shunt sense pads. The dedicated Kelvin pad and force-tap geometry has not yet been verified from native connectivity, so the evidence gate is partial.
