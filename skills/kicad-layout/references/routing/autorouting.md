# Autorouting

## Engineering practice
Pre-route/lock critical structures and specify real constraints; audit imported routes and refill. Establish intentional power polygons before ordinary GPIO routing; reserve actual conducting regions plus clearance on affected layers against unrelated tracks and via spans. Independently compare native filled copper before and after import. Route around the reservations first, and negotiate a local polygon change only for a demonstrated bottleneck, then recheck the affected current path. See [power copper policy](power-polygons.md). During engineering design route one branch or atomic group with `route --checkpoint`; inspect actual copper and remaining ratsnest, revise a poor candidate from its parent, then accept and choose the next connection. Whole-board routing is a separately authorized batch operation, not a substitute for this feedback loop.

## Inspection and acceptance
Compare baseline, native checks, return paths and SI/PI. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Router success is not an engineering review. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [S](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [P](https://www.analog.com/en/resources/app-notes/an-136.html)
