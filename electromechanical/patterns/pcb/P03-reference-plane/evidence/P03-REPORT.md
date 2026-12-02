# P03 reference-plane evidence

Evidence class: **full-wave simulation with geometry extracted from the native KiCad board**.

| variant | S21 at 5 GHz | S11 at 5 GHz | minimum |S21| |
| --- | ---: | ---: | ---: |
| continuous | 0.9595 | 0.0166 | 0.9529 |
| slot | 0.8377 | 0.4106 | 0.7744 |

Slot penalty at 5 GHz: **-1.18 dB**.
Mesh convergence (coarse to fine) at 5 GHz: delta |S21| = 0.0382.

The model uses a PEC metal approximation, FR4 epsilon_r 4.4, loss tangent 0.02, and the actual filled copper zones from the two native boards.  Solver caches are removed.

The 0.0382 delta shows that the slot mesh is not converged. This result is provisional; the evidence gate is partial until mesh and boundary sensitivity are resolved.
