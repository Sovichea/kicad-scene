# Zone copper review after a layer transition

An additive route may keep every old track, via and zone outline but
still cut or reshape existing filled copper. Native DRC and net parity
do not by themselves show how much plane copper changed or whether
the shape still suits the return current.

1. Keep the approved native PCB and project rules unchanged. Select the repair
   net, permitted layer transitions, and whether any planes may be refilled.
   An immutable-fill run must not silently switch to a refillable-plane run.
2. For a refill trial, copy the baseline and additive candidate to separate
   directories with identical schematic, project and rule files. Run the
   same KiCad CLI, configuration and DRC options on each, including
   `pcb drc --refill-zones --save-board --schematic-parity` on the **copies**.
   Confirm no new DRC findings, no new opens on any net, and the intended
   missing connections are closed. Verify the hashes of sidecar inputs.
3. Audit the matched saved PCBs with the read-only experiment:

   ```sh
   python experiments/external-autorouter/zone_refill_audit.py \
     baseline/board.kicad_pcb candidate/board.kicad_pcb \
     --net /GPIO19 --refill-layer B.Cu --refill-layer In1.Cu --refill-layer In2.Cu
   ```

   Without explicit refill layers, any meaningful filled-copper change
   requires review. On opted-in layers, its support is limited to the
   added track/via copper plus a documented envelope (0.25 mm by
   default, not a clearance rule). Changed polygon counts, or
   nonlocal deltas, require review even when DRC is unchanged.
   The JSON provides per-zone/per-layer added, removed and outside-envelope
   areas. Exit 0 passes only this geometry screen, 1 requires review,
   and 2 reports incompatible or altered native objects.
4. Review return paths, current bottlenecks and the spill region before
   promoting a candidate. A stable component count cannot guarantee
   ground return, sufficient copper width, or power integrity.
   Selecting a larger envelope to conceal a surprising delta is not a fix.

On the public Pico VGA test, a separate assisted route repaired GPIO19
with 39.83 mm and one new via. KiCad reported no new DRC or parity
findings and five other test opens remained. With the 0.25 mm envelope,
the saved refill still flagged 0.1713 mm² of bottom +3V3 fill change
outside the route envelope, out of 21.1570 mm² changed. Both inner
GND layers changed by 0.7915 mm² each, localized to the new via.
The candidate remains a routing experiment pending plane review.
The default Freerouting policy and fixed-fill gates remain unchanged.

## Optional gate for intentionally routed power polygons

On a signal-bearing layer, plan the source-to-load copper and its
clearance before ordinary signal routing. Use a shaped polygon where
the available width varies; a wide uniform track is suitable where
the space and electrical requirements allow it. Do not count incidental
same-net leftover pour as a designed supply path. A deliberately
allocated power plane with minimal signal routing is a separate design
choice and needs its own feed, load and return checks.

For an authored polygon-only trunk, supplement the refill audit with
an explicitly chosen zone ID, layer, two interior XY witnesses and an
engineering-declared minimum width, all in millimetres. This opt-in
gate checks whether a path admits a disk of that width throughout the
native fill of the selected zone alone. It does not credit other
same-net zones. Exit 1 rejects a candidate below the declared width;
exit 2 means the baseline or inputs cannot support the check.

```
python experiments/external-autorouter/power_path_guard.py baseline.kicad_pcb candidate.kicad_pcb \
  --zone-id <uuid> --net +3V3 --layer B.Cu \
  --source 3.5 9 --load 20.5 9 --width-mm 2.5
```

On a synthetic 24 × 14 mm native coupon, two GPIO routes both closed
the signal and introduced no KiCad DRC errors. The via inside the
power path cut a 3.00 mm witness section to 2.30 mm and failed the
2.50 mm test intent. The via outside it left the full polygon intact
and passed. These widths are fixture values, not ampacity guidance.

Keep native connectivity and DRC, the separate additive-route audit,
and engineering checks for pad contact, via banks, thermal spokes,
return paths, voltage drop and current density. This check is not a
router, a measurement of current, or power qualification.

Reproduce the synthetic coupon with
`python experiments/external-autorouter/native_power_path_smoke.py --kicad-cli /path/to/kicad-cli`.
It generates fresh disposable boards, refills them, checks native DRC
and opens, then requires the negative and positive guard results.

### Route with a reservation before the refill gate

The Freerouting adapter accepts `reserve_power_regions` in verified batch
intent. An end-to-end synthetic test runs the normal
`route --prepare --preserve-fill` and `route --intent` commands, materializes
only the returned GPIO tracks/via into a copy, then refills it in KiCad:

```sh
python experiments/external-autorouter/native_power_reservation_smoke.py \
  --kicad-cli /path/to/kicad-cli --freerouting /path/to/freerouting
```

The scoped fixture uses a real two-layer transition. Freerouting 2.6.0
closed the sole GPIO open with five tracks and one via; KiCad 10.0.8
reported no new DRC findings and the refill preserved the exact +3.3 V
polygon. This does not change protected-layer through-via policy or
establish full-board routing or power qualification.
