# Mechanical engineering reference registry

Source review: 2026-12-02. These are publisher guidance, tool documentation and standard pointers, not universal acceptance criteria. Follow exact material grade, printer/slicer profile, machine, hardware, seal, fabrication supplier, product standard and operating conditions. Source pointers do not imply all documents have been reviewed in full. The mechanical topic files are authored qualitative checklists and analytical screening guidance, not validated CAD/simulation patterns.

| Source | Applicability |
| --- | --- |
| [build123d CAD documentation](https://build123d.readthedocs.io/en/latest/) | Parametric BREP CAD |
| [build123d STEP import/export](https://build123d.readthedocs.io/en/latest/how_to/import_export.html) | STEP exchange and units |
| [KiCad PCB editor, mechanical model export](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html) | PCB export and geometry |
| [Prusa, modeling with 3D printing in mind](https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135) | FFF design and calibration |
| [Prusa filament material guide (process-specific)](https://help.prusa3d.com/filament-material-guide) | Printing material selection |
| [Formlabs, printed snap-fit joint design](https://formlabs.com/global/blog/designing-3d-printed-snap-fit-enclosures/) | Printed snap-fit design |
| [Covestro, engineering thermoplastics and snap-fit design guide (linked under downloads)](https://solutions.covestro.com/en/brands/apec) | Thermoplastic joint design; obtain exact grade data |
| [Formlabs Fuse SLS design guide (machine/material-specific)](https://formlabs.com/white-papers/fuse-series-sls-design-guide/) | Machine/material-specific SLS rules |
| [Formlabs wall thickness by print process](https://formlabs.com/eu/blog/minimum-wall-thickness-3d-printing/) | Process-specific wall guidance |
| [Formlabs FDM, SLA and SLS comparison](https://formlabs.com/eu/blog/fdm-vs-sla-vs-sls-how-to-choose-the-right-3d-printing-technology/) | Process comparison |
| [SPIROL, proper holes for heat/ultrasonic inserts](https://www.spirol.com/resources/white-papers/how-to-design-the-proper-hole-for-heat-ultrasonic-inserts/) | Insert hole design |
| [SPIROL threaded inserts for plastics](https://www.spirol.com/product/threaded-inserts-for-plastics/) | Insert type and installation |
| [Parker O-Ring Handbook ORD 5700](https://discover.parker.com/Parker-ORing-Handbook-ORD-5700) | Seal material/gland design |
| [IEC 60529 IP Code (obtain applicable consolidated edition/amendments)](https://webstore.iec.ch/en/publication/2447) | IP classification; obtain applicable edition and test requirements |
| [Protolabs injection molding design guide](https://www.protolabs.com/resources/guides-and-trend-reports/injection-molding-guide-process-design-tips-materials/) | Injection molding DFM |
| [Protolabs CNC milling design guidance](https://www.protolabs.com/services/cnc-machining/cnc-milling/design-guidelines/) | Machining process limitations |
| [Gmsh documentation](https://gmsh.info/doc/texinfo/) | Mesh generation and quality |
| [CalculiX solver and documentation](https://calculix.de/) | Mechanical solver |
| [FreeCAD FEM getting started](https://blog.freecad.org/2025/09/16/getting-started-with-fem/) | FEM workflow |
| [Espressif ESP32-H2 hardware layout (device-specific; obtain antenna/module data)](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32h2/pcb-layout-design.html) | Device-specific RF layout |
| [Prusa polyamide printing guide](https://help.prusa3d.com/article/polyamide-nylon_167188) | PA printing |
| [Prusa ASA printing guide](https://help.prusa3d.com/article/asa_1809) | ASA printing |
| [Prusa PETG printing guide](https://help.prusa3d.com/article/petg_2059) | PETG printing |
| [Protolabs sheet metal design guidelines](https://www.protolabs.com/services/sheet-metal-fabrication/design-guidelines/) | Bend, tooling, hole and hardware process constraints |
| [Formlabs Form 4 design specifications](https://formlabs.com/support/Design-specifications-for-3D-models-Form-4-generation/) | Example SLA machine-specific limits; consult actual printer and resin |
| [OpenFOAM standard solvers](https://www.openfoam.com/documentation/user-guide/a-reference/a.1-standard-solvers) | Conjugate heat transfer and airflow modeling; verify installed solver version |

Mechanical geometry is not evidence of fatigue, creep, sealing, RF or thermal compliance. Test representative manufactured parts and final assemblies where required.
