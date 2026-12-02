# P05 differential-transition evidence

Evidence class: **four-port full-wave simulation with geometry extracted from the native KiCad board**.

| variant | Sdd21 coarse | Sdd21 fine | Sdd11 coarse | Scd21 coarse | group delay |
| --- | ---: | ---: | ---: | ---: | ---: |
| symmetric | -2.072 dB | -13.551 dB | -5.203 dB | -146.454 dB | 125.39 ps |
| asymmetric | -2.369 dB | -13.840 dB | -4.520 dB | -50.942 dB | 122.46 ps |

Mode-conversion penalty: **95.512 dB**.
Propagation-delay imbalance: **-2.929 ps**.

## Mesh convergence

| variant | Sdd11 delta | Sdd21 delta | Scd21 delta |
| --- | ---: | ---: | ---: |
| symmetric | 4.700 dB | 11.479 dB | 0.621 dB |
| asymmetric | 5.016 dB | 11.471 dB | 8.448 dB |

The convergence criterion is 1.0 dB. Passed: **False**.
The solver reached the maximum timesteps before the -30 dB end criterion.

**MODEL BLOCKED:** The four-port model now uses the actual conductors, but mesh refinement from 400 to 320 um changes Sdd21 by about 11.5 dB and the solver reached the maximum timesteps before the end criterion. The result is not converged.

The earlier unused-primitive warning is gone; the metal sheets are now used by the FDTD engine. The committed S-parameters are provisional and are not a validated mixed-mode result. Solver caches are removed.
