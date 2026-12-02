# CAD-to-mesh verification

## Engineering practice

Export exact solids with explicit units and coordinate transforms; defeature only irrelevant details, preserve fillets, contacts, wall and load paths; define mesh groups by stable geometry rather than brittle face IDs.

## Inspection and acceptance

Verify dimensions, volume, part count and named load/contact regions; inspect element quality and mesh around thin walls and fillets.

Record exact model revision, process, material, operating condition, numerical requirement, tolerance and acceptance method. Use CAD/kernel queries for factual geometry and appropriate independent tests for mechanical/electrical consequences.

## Limits

STL or bounding boxes may lose exact contact geometry; mesh resolution must suit mechanism. Do not replace exact supplier or applicable product requirements with generic guidance. If evidence is unavailable, explicitly leave the check open.

## References

- [build123d STEP import/export](https://build123d.readthedocs.io/en/latest/how_to/import_export.html)
- [Gmsh documentation](https://gmsh.info/doc/texinfo/)
