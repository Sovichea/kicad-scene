# Uno Rev3e routed copper replay

This is the octilinear, shaped-power-polygon revision. All 20 ATmega328P expansion GPIO nets use 0.25 mm tracks. Replay requires the exact native placement parent whose SHA-256 is in routed-copper.json. Run replay.py with parent project directory, routed-copper.json and a new output directory, then refill zones using KiCad 10.0.8. This is exact geometry replay, not autonomous routing.

Native DRC: no opens, no electrical violations, no schematic-parity findings; six previously accepted mechanical findings remain. Standalone DRC passes. Power regions are bounded corridor-derived polygons; current-density, impedance and thermal qualification are incomplete. Legacy generator integration and assembly qualification remain incomplete. No hardware release.
