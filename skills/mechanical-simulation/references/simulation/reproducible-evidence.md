# Reproducible simulation and test evidence

## Engineering practice

Commit parametric source, geometry fingerprints, solver version, mesh parameters, materials, boundary/contact conditions, scripts, convergence data and numeric metrics; store large caches outside repository. Classify observed geometry, calculation, simulation, coupon measurement and product test separately.

## Inspection and acceptance

Re-run known benchmark and selected patterns, verify result-to-design traceability, report missing solver or physical tests as pending.

Record exact model revision, process, material, operating condition, numerical requirement, tolerance and acceptance method. Use CAD/kernel queries for factual geometry and appropriate independent tests for mechanical/electrical consequences.

## Limits

Never fabricate results or claim model validation from a screenshot or successful exit code. Do not replace exact supplier or applicable product requirements with generic guidance. If evidence is unavailable, explicitly leave the check open.

## References

- [build123d STEP import/export](https://build123d.readthedocs.io/en/latest/how_to/import_export.html)
- [Gmsh documentation](https://gmsh.info/doc/texinfo/)
- [CalculiX solver and documentation](https://calculix.de/)
