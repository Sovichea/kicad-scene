# RF, fast digital, differential, timing and vias

Use [foundation](foundation.md) and [sources](sources.md) S1-S6, A2, E1. Exact interface and device guides take precedence. Do not assume every digital signal is slow because its repetition frequency is low.

## Single-ended high-speed digital

- Classify by driver rise/fall time, interconnect delay, load, topology and allowable reflections. Compare flight time to edge time; use transmission-line analysis when the ratio is material. Account for package, connector and via delays. Derive target impedance from driver/receiver/interface.
- Place source-series termination near the driving pin; place end termination at the specified load/end, accounting for actual topology and branches. Avoid long stubs, long test-point branches and inappropriate termination at every node.
- Route over continuous reference; minimize layer transitions when practical, and provide return path at transitions. Control coupling using stackup, spacing, parallel exposure and aggressor edge rate. Keep sensitive clocks away from switching and asynchronous aggressors.
- Simulate with appropriate driver/receiver models (IBIS/SPICE if licensed/available), line geometry and load/termination; inspect overshoot, undershoot, settling, timing and noise margins. Do not claim compliance from length or DRC.

## Differential pairs

- Derive differential impedance, allowed intra-pair skew, inter-pair/lane timing, common-mode limits and loss budget from interface specification and device guide. A differential pair is not universally 100 ohms; USB, Ethernet, LVDS and other links differ.
- Match electrical delay including package, via and layer propagation. Maintain consistent pair width/gap and reference. Keep breakouts symmetrical where feasible; minimize asymmetrical neckdowns, component pads, stubs, AC coupling cap transitions and via arrangements.
- Pair vias should have comparable barrel/stub/antipad geometry and a designed common-mode return path. Return vias close to transitions should be arranged to avoid introducing asymmetry. Same number of vias does not imply equal delay or good impedance.
- Tune only to the actual budget; avoid close-coupled accordion turns that reduce effective delay and increase self-coupling. Separate pairs/aggressors based on crosstalk requirement. Preserve polarity, lane mapping and protocol-specific swap permissions.
- Check actual impedance and delay; model discontinuities with coupled-line or EM analysis as needed. Evaluate differential insertion/return loss and mode conversion (Sdd21, Sdd11, Scd21 with defined port convention), eye/skew where appropriate. Do not treat physical length match as proof of signal quality.

## DDR and parallel buses

Follow exact memory/controller layout guide. Identify byte lanes, DQ/DQS, address/command/control, clocks, reference rails, topology and termination (point-to-point, fly-by, etc.). Place memory for escape and routing groups, not arbitrary visual symmetry. Apply setup/hold and timing budgets including package and per-layer delay; length-match only within relevant groups to specified references. Keep reference continuity and PDN requirements; reserve space for tuning without dense coupling. Check controller training assumptions, timing corners and topology with appropriate tools. Do not generalize DDR generation-specific rules.

## CAN, RS-485, Ethernet and external links

Maintain cable impedance and return/common-mode architecture through connector and transceiver. CAN/RS-485 usually have line-end termination matched to cable, not at every node; document end/intermediate status, biasing, stub length derived from edge time and topology. Preserve short balanced routes, appropriate common-mode choke/TVS if justified, transceiver supply bypass and connector protection. Check isolation and chassis relationship; avoid blindly joining grounds across galvanic isolation. Ethernet magnetics, center taps and chassis/PHY isolation follow the PHY/magnetics guide. Validate external cable conditions, reflections, common-mode limits and protection separately.

## RF feed lines and matching

- Use exact RF device/package/band reference layout and matching topology. The impedance at an IC pin may not be 50 ohms; the matched feed often is. Do not copy matching values between different stackups, packages, bands or antenna environments.
- Establish stackup and calculate microstrip, stripline or grounded coplanar waveguide width/gap. Include solder mask, dielectric loss and nearby ground geometry. Keep consistent reference; minimize discontinuities, unnecessary transitions, sharp geometry changes and unintended stubs.
- Place matching elements in the required topology close to pins, with short shunt ground connections and appropriately located vias. Preserve balance and symmetry for differential RF where required. RF bypass and bias choke placement follows device guide. Keep high dv/dt and digital signals away; separate TX/RX/LNA/oscillator regions according to isolation needs.
- Via fences are part of a defined EM structure; choose spacing, distance from line, diameter, layer bonding and pitch based on wavelength in the structure, required isolation and fabrication. A fraction of guided wavelength can be a preliminary upper bound, not a universal fence design. Grounded coplanar copper changes impedance; include it in calculations.
- Evaluate S-parameters over band and relevant harmonics with ports/reference planes documented. Check matching sensitivity to component tolerance and geometry. VNA tuning on representative hardware may be required. A matched line simulation does not prove antenna efficiency.

## Antennas and GNSS

Distinguish feed, matching, radiating element and counterpoise. Follow exact antenna/module keepout on all required layers and enclosure clearance; board edge, ground size, housing, battery, cables, nearby metal and user proximity affect performance. Do not blanket pour ground or place stitching in radiation keepout. Preserve specified reference/counterpoise elsewhere. Provide tuning/test access when appropriate without unintended stubs. GNSS front end: avoid switching/digital/clock interference, verify antenna bias/protection/filter and LNA requirements, and assess desense. Assess antenna match, efficiency/pattern and enclosure effects with EM/measurement; do not infer from feed impedance alone.

## Clock and crystal

Follow oscillator/clock datasheet for loading, placement, guard/keepout, return and test restrictions. Place crystal and load capacitors close to oscillator pins with small loops and suitable ground; minimize stray capacitance, leakage, coupled clocks and switching nodes. Avoid routing unrelated signals through oscillator region. For clocks use topology, impedance/termination and jitter budgets. Do not probe high-impedance oscillator nodes with ordinary test fixtures without evaluating loading.

## Via design and usage

Assign a purpose: signal transition, return, plane stitching, fence/shield bond, fanout, power or thermal. Record span, drill, plating, pad, antipad, aspect ratio and manufacturing type. Through vias may leave electrically unused stubs; evaluate resonance and insertion loss before choosing blind/buried vias or backdrill. Avoid unsupported stacked microvias and unapproved aspect ratios. Use filled/capped via-in-pad when assembly requires it; do not assume tenting prevents solder wicking. Check via field plane perforation and DFM. Size current and thermal via arrays with plating/current distribution and board thermal model; equal current sharing is an assumption, not guaranteed.

At fast transitions use a nearby same-reference connection where appropriate and verify current path after fill. When references differ, design the transfer path; never add stitching across an isolation barrier. No universal maximum via count or fixed return-via spacing.

## Review questions

For each critical net: actual source/load topology? intended impedance and tolerance? adjacent reference at every segment? layer transitions and unused stubs? return path? coupling exposure? timing and discontinuity budget? test/ESD component loading? relevant calculation/model and independent validation? Record unknowns rather than assert a pass.
