# Slicer validation and print release

## Engineering practice

Save exact model revision, mesh export units/tessellation, slicer version/profile, orientation, material and print settings. Check supports, walls, travel, seams, estimated mass/time and build plate fit.

## Inspection and acceptance

Verify mesh watertightness and actual sliced toolpath; compare measured print mass, dimensions and fit.

Record exact model revision, process, material, operating condition, numerical requirement, tolerance and acceptance method. Use CAD/kernel queries for factual geometry and appropriate independent tests for mechanical/electrical consequences.

## Limits

STL lacks reliable unit metadata; slicer estimate is not measured production result. Do not replace exact supplier or applicable product requirements with generic guidance. If evidence is unavailable, explicitly leave the check open.

## References

- [Prusa, modeling with 3D printing in mind](https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135)
- [build123d STEP import/export](https://build123d.readthedocs.io/en/latest/how_to/import_export.html)
