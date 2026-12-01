# Power integrity, switching power, analog and thermal

See [foundation](foundation.md), [sources](sources.md) P1-P5, A1-A5, M1-M2. Use the exact regulator, converter, amplifier, sensor and package guidance.

## Decoupling and PDN

- Establish per-rail voltage tolerance, transient current, spectrum, regulator behavior and target impedance (initial estimate delta-V/delta-I for applicable load-step budget). Account for DC drop, dynamic tolerance, regulator stability and package/on-die limits.
- Place local bypass capacitors at actual power/return pins; optimize both connections and mounting loop, not distance to body. Put power and return vias near pads and each other where appropriate. Avoid common inductive necks, long stubs, series paths and unnecessary thermal relief impedance. Follow package pin group requirements.
- Select capacitance/ESR/ESL and package using actual DC bias, temperature, tolerance, aging and mounting parasitics. Bulk supplies lower-frequency energy and must meet regulator stability/inrush requirements. Do not blindly parallel different capacitor values: antiresonances may increase impedance.
- Verify PDN DC drop and frequency impedance or transient response with documented load and models; include mounting/plane parasitics where relevant. A short loop is a geometric proxy, not an inductance result. Verify return network and via connection to actual filled copper.

## Switching regulators and power stages

- Draw current paths in each switch state and identify discontinuous high di/dt loops and high dv/dt nodes for the topology (buck, boost, buck-boost, flyback differ). Place input/commutation capacitors, FETs/diodes and relevant returns to minimize the actual hot loop. Integrated pinout and reference layout guide placement.
- Keep switch-node copper compact consistent with current/thermal/device limits; avoid coupling to sense, feedback, clocks, antennas and external cables. Follow device instructions on copper/planes underneath switch node; balance capacitive coupling and thermal spreading.
- Keep gate drive and bootstrap loops compact; use Kelvin source/return where device requires it. Separate quiet analog/control ground from noisy power-return currents through appropriate routing and device-specified connections, not arbitrary split planes.
- Place feedback divider, compensation, sense and reference components near their relevant pins. Route feedback from correct quiet output sense point, avoid switch-node/inductor coupling and shared high-current return; use Kelvin differential sense if specified.
- Plan inductor magnetic coupling and orientation, output capacitor ripple path, input filter damping, protection and thermal dissipation. Avoid routing susceptible nodes beneath inductors unless justified.
- Evaluate overshoot/ringing (L di/dt), ripple, transient response, loss and thermal behavior with device models and parasitics. Estimate conducted noise only with a suitable model and fixture; bench/LISN and emissions tests remain necessary when compliance is required.

## High current and thermal

Determine continuous/peak/RMS current, duty, allowable voltage drop, temperature rise, ambient, airflow, copper thickness, plating, material and connector/contact limits. Use an applicable thermal/current model (e.g. fabricator guidance or IPC-2152 data where accessible), not a universal trace-width table. Resistance estimate R=rho*l/A with temperature and thickness assumptions; check neckdowns, via barrels, thermal relief spokes, fuses, pads, connector ratings and return path. Parallel paths can share unequally. Verify heating and voltage at worst-case operation.

Use exposed thermal pads on the manufacturer-specified net, land pattern and stencil. Follow assembly process for thermal vias, tenting/fill/cap and paste segmentation; avoid solder wicking/voids. Spread heat on connected copper/layers, balance electrical isolation and thermal requirements, assess nearby temperature-sensitive components. Estimate junction temperature using suitable thermal network and boundary conditions; datasheet theta-JA from a standard board is not a universal board model. Confirm on hardware or calibrated thermal model.

## Precision analog and mixed signal

- Partition by current/noise flow; locate analog front end, ADC/DAC, voltage reference and digital interfaces so return currents remain local and do not share sensitive impedance. A solid reference plane with functional placement is often preferable to split grounds; device-specific grounding instructions take precedence.
- Keep sensitive inputs and feedback loops short and away from noisy copper. Place filtering at the node it protects, reference bypass at reference pins, and return to the correct quiet point. Evaluate input source impedance, ADC sampling kickback, settling, reference noise and return path; preserve matching and symmetry where needed.
- Use Kelvin force/sense connections from actual shunt/sense terminals or specified sense points, independent of power copper voltage drop. Route sense pairs together away from switching currents. Analyze errors from shared copper, contacts, bias current, common mode and temperature.
- High-impedance nodes: reduce leakage, contamination, surface moisture and parasitic capacitance. Use guard rings at a suitable low-impedance guard potential, often near input voltage, only where appropriate and stable. Keep guard distinct from ground shielding. Consider both surfaces, vias, solder mask, flux cleaning and dielectric; remove adjacent copper if device requires reduced capacitance. Guard driver stability and leakage must be evaluated.
- Precision DC: account for thermoelectric junctions, temperature gradients, self-heating, input bias and resistor ratio tracking. Keep matched components thermally symmetric and away from hot sources. Use appropriate shielding/filtering rather than blind ground pour.
- High-speed analog: layout is part of feedback network. Minimize summing-node and feedback parasitics; follow device-specified feedback resistances, gain/stability requirements and load isolation. Plane cutouts under sensitive input/feedback nodes may reduce capacitance but must not break unrelated return paths. Keep bypass and termination loops compact; evaluate phase margin, peaking, settling, distortion and noise with realistic models.

## Gate

For each rail and sensitive block document pin-level placement, current/return path, load and parasitics, reference/sense topology, noise and thermal budgets. Use geometric checks for routing and placement; simulations and calculations for electrical quantities. Report temperature, noise and compliance as unverified if there is no appropriate evidence.
