# Native zone clearance feedback, experimental

This diagnostic complements the paired echo control, not the default importer.
It derives temporary search obstacles for an append-only reroute without
editing a native PCB, stored zone fills, or project rules.

1. From a single local Freerouting install, run echo and unguarded route
   searches on the same frozen exported design. Strict-pair import only the
   additions allowed by the selected target net set. Keep the source frozen.
2. Materialize those additions into a disposable PCB. Run local trusted KiCad
   DRC with the frozen and disposable PCBs and identical rules, settings and
   library state. The stored-fill check is essential when existing copper must
   remain fixed; a refill-only check can conceal intersections with original
   stored fills. Do not pass in an unverified third-party DRC report.
3. Supply both projections and their DRC JSON to `derive_guards`. It looks
   up new clearance errors by UUID, matches a newly added straight route to
   one same-layer foreign protected fill, and clips actual frozen fill near
   the flagged route. It uses the reported clearance plus a quantization
   allowance. It ignores unsupported finding types. It never writes the guards
   to the native board. It gives up on an excessive geometry budget.
4. Rebuild the search projection from the original board plus these guards,
   rerun the paired echo, and materialize only validated new tracks/vias
   onto another disposable original. DRC with stored fills and a separate
   refill check, parity, copper preservation, open-net scoring and visual
   review decide the outcome. Do not treat a projected result as acceptance.

Measured on a frozen public Raspberry Pi RP2040 Minimal PCB with six removed
GPIO connections and a zero-via search, using Freerouting 2.6.0 and KiCad
10.0.8. The unguarded pass restored all six but introduced two errors against
the frozen +3V3 top fill. The feedback pass derived 71 search polygons from
these two errors and restored all six with 24 straight segments, zero new vias,
zero new native findings and zero parity issues. Both stored-fill and separate
refill checks passed. 34 original footprint-library warnings were unchanged.
The earlier manually drawn guard was not used in this replay.

The clearance description parser is intentionally narrow (English, mm).
Ambiguous UUIDs, nonmatching layers, arcs, unsupported findings, missing stored
fills and other cases do not become guards. Refilling can alter protected
copper and is not a substitute for the stored-fill acceptance check. This
experiment establishes one board result, not autonomous program-wide routing.
Pico VGA needs further native projection work, including partial keepouts.
