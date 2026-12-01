# EMC, shielding, protection, isolation and manufacturability

See [foundation](foundation.md), [signals](signals.md), [sources](sources.md) E1-E3, M1-M3. EMC is a system property; the PCB alone is not certification evidence.

## EMI/EMC engineering

Identify aggressor, victim and coupling path: common impedance, electric field, magnetic field, conducted or radiated common mode. Fix source loops and reference discontinuities before adding shielding. Consider edge rate, cable/enclosure currents and switching spectrum, not only clock/fundamental frequency. Slow edges or damping only when timing/thermal/function permit.

- Continuous reference planes and appropriately bonded copper confine fields and provide return paths. Avoid floating copper islands and long slots; verify fills and plane connections.
- Ground stitching connects same-reference copper and reduces inductive paths; use where current needs cross-layer paths. Via fence and edge stitching are geometry-dependent field containment structures; define relevant frequency, guided wavelength, dielectric, aperture, pitch and intended attenuation. Do not surround every net or place fence into antenna/clearance/creepage keepouts. A fence does not guarantee isolation.
- Shield cans require continuous low-impedance bonding appropriate to frequency, controlled seams/apertures, mechanical height/access and thermal consequences. Evaluate feedthrough/filter paths and return currents. Shielding an antenna can suppress wanted radiation. Low-frequency magnetic coupling requires loop/orientation/material considerations, not just grounded copper.
- Cable shields and chassis are separate architectural decisions. Where appropriate, provide low-inductance perimeter or 360-degree shield bonding at entry; avoid long pigtails at RF. Direct, capacitive, hybrid or isolated bonds depend on safety, common-mode, frequency and system requirements. Do not blindly short chassis to signal ground or create safety barrier bridges. Preserve intended protective earth and isolation.
- Filtering: put entry protection/filter at connector boundary, maintain dirty/clean separation so fields do not bypass filter, and provide short appropriate shunt return. Verify component impedance, voltage/current rating, parasitics, differential balance and filter stability.

## ESD, surge and external exposure

Identify accessible connectors, buttons, metal and cable transients, applicable standards and test levels. Place TVS/protection at entry before sensitive circuit where topology allows, route incoming transient past protection pad with minimal stub, short low-inductance discharge path to designed reference/chassis. Do not route discharge through sensitive logic returns. Keep protected and unprotected conductors separated; avoid bypass coupling.

Choose TVS for standoff, clamp, pulse current, dynamic resistance, capacitance, leakage and interface loading. Consider series impedance, common-mode and surge energy separately; ESD rating is not surge rating. Validate path and component models; device qualification does not establish system IEC compliance. Model with documented waveform and fixture if meaningful, then verify with appropriate system testing.

## Isolation and high voltage

Derive clearance, creepage, insulation class, transient/working voltage, altitude, pollution degree, material CTI and applicable product standard with qualified review. Clearance is through air; creepage is along insulating surface; solder mask or coating is not automatically accepted insulation. Account for slots, board edges, hardware, enclosure, component package and all copper layers per applicable requirements. Use native rules and explicit keepouts; keep conductive shields, vias, test pads and mounting hardware out of required barriers. Do not apply generic millimeter rules or assert safety from a simple distance check. If safety basis is missing, stop short of release approval.

## Fabrication, assembly and test

- Obtain exact fab/assembly limits: trace/space, annular ring, finished drill, aspect ratio, copper edge, mask slivers, paste, registration, copper thickness, impedance, via fill/cap, microvia/backdrill process, board outline/cutouts. Distinguish minimum process limits from preferred yield margins.
- Validate package land pattern, pin-one/orientation, pad numbering and stencil per manufacturer and assembler. Confirm connector mating side, mechanical envelope, mounting hardware and access. Check courtyards, component height, hand/reflow/wave process and panel constraints; inspect actual 3D model where relevant.
- Ensure test points and debug access support actual verification without compromising sensitive/fast nets. Avoid large stubs or unsafe exposure. Include appropriate reference/test ground and programming access.
- Refill zones, inspect solderability of exposed pads/via-in-pad and copper balance. Export and review Gerber/drill (including plated/nonplated), assembly/BOM/position, STEP and fabrication notes as required. Check layer mapping, drill counts, outline, polarity and revision; verify outputs with independent viewer when available. Do not order fabrication without authorization.

## Final engineering checklist

Record status separately for requirements, schematic/netlist and pin parity, native ERC, DRC (including unconnected items), PCB-schematic parity, filled-plane/return review, geometric regressions, SI/timing, PDN/current/thermal, RF/antenna, EMC/protection, isolation, mechanical/assembly, test and export verification. A check may be pass, fail, not applicable with reason, or pending/unsupported. No hidden waivers. Approximations and limitations stay visible. Only claim what was verified; testing and qualified review remain necessary for safety/compliance and actual product operation.
