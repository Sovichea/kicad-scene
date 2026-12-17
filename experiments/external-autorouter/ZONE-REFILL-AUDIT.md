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
