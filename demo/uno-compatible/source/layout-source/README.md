# Uno Rev3e routed copper replay

This is the octilinear, shaped-power-polygon revision. All 20 ATmega328P expansion GPIO nets use 0.25 mm tracks. The committed placement record reconstructs the native parent with the demo catalog; `../build-routed-preview.py` verifies the recorded outline and part poses, binds the rebuilt parent digest, replays the copper, fills the zones and renders the preview. This is exact geometry replay, not autonomous routing. The editable project stays under ignored `outputs/`.

Native review reported no opens, no electrical violations and no schematic-parity findings; six previously accepted mechanical findings remain. Standalone DRC passes. Power regions are bounded corridor-derived polygons; current-density, impedance and thermal qualification are incomplete. Legacy generator integration and assembly qualification remain incomplete. No hardware release.
