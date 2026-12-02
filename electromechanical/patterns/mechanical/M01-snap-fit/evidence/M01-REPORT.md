# M01 snap-fit structural evidence

Solver: CalculiX 2.22, 2D plane stress, PETG bulk estimate E=2000 MPa, nu=0.35.
The printed-part orientation and orthotropy are not modelled.

| variant | analytical F at 1.5 mm | FE F at 1.5 mm | FE/analytical | analytical root strain | FE root strain | contact force at 0.4 mm stroke |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| recommended | 0.7500 N | 0.9629 N | 1.284 | 0.00375 | 0.00346 | 0.1982 N |
| counterexample | 54.2535 N | 66.5684 N | 1.227 | 0.03906 | 0.03452 | 13.3392 N |

The analytical formulas are small-deflection limits. The FE beam is geometrically nonlinear, so the force ratio above 1 is expected at 1.5 mm tip displacement. The contact model uses a kinematically driven indenter, a 0.2 friction coefficient and a linear pressure-overclosure stiffness. It is not a fatigue, creep or retention-life prediction.
