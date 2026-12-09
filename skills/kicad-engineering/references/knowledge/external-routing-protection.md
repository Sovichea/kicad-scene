# Protected external routing

Scope: Freerouting 2.6.0 / KiCad 10.0.8 Specctra exchange, STM32H750
six-layer benchmark. [Experiment evidence](../../../../experiments/external-autorouter/EXPERIMENT-B.md).

- Engineering-authored paths can be exported as input-fixed wiring.
  Freerouting SES omits these objects. Do not assume SES alone preserves
  fixed native copper. Audit source-to-exchange geometry and restore the
  original native objects when absent; reject overlapping/duplicate
  restoration. Independently verify connectivity, clearance, layer, width,
  via dimensions, identity and unchanged project rules.
- Preserve no-connect pads as obstacles but omit explicit singleton
  no-connect assignments from routing demand.
- Dangling-track findings can identify overhanging portions of valid
  connections. Trim at actual same-net junctions; never blindly remove
  entire flagged tracks. Verify each transaction and roll back regressions.
- Reserve intentional electrical geometry before general routing, without
  permanently freezing arbitrary general routes. The test preserved all
  67 seed objects and closed every remaining connection.
- Resistance proxies using track centerline length and width are useful
  for relative screening, not DC PDN or thermal qualification.
- Reference poses must be adapted to actual pin mapping and package
  geometry. In the ST comparison, direct memory-center transplantation
  worsened the 38-pair straight pad-distance sum by 26.6%.
- All findings are experimental, not blanket design approval. Native
  DRC closure does not establish timing, EMC, power or fabrication quality.
