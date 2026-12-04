# Experiment migration inventory

Production runtime code must not import from `experiments/`. Experiments may
consume production APIs. This table records the consolidation decision for the
existing experiment tree.

| directory | current responsibility | consumers | decision |
| --- | --- | --- | --- |
| `routing-aware-layout/` | early geometry contract, C++ corridor kernel, two-terminal and board routing, native template exporter, research tests | previous compact-radio workflow | **promoted** to `src/kicad_scene/routing/`; retain original kernel, tests and reports as historical evidence |
| `buck-converter/` | compatibility wrappers for the canonical buck demo | old scripts only | **retained as wrappers**; canonical demo is `demo/buck-converter/` |
| `uno-synthesis/` | hierarchical schematic composition and legacy symbol fixtures | authoring workflow | **promoted** to `demo/uno-compatible/`; thin compatibility wrapper retained |
| `sensor-filter/` | introductory schematic fixture | authoring workflow | **promoted** to `demo/sensor-filter/`; thin compatibility wrapper retained |
| `library-catalog-evaluation/` | V1/V2/V3 catalog architecture comparison and decision | historical documentation | **retained** as historical evidence; V1 remains the production contract |
| `library-packaging/` | release archive, browser, renderer and retrieval measurements | historical packaging work | **retained**; `make_release.py` is not part of the active repository release workflow |
| `native-schematic-acceptance/` | earlier native schematic acceptance evidence | historical reports | **retained** as historical evidence |
| `library-corpus-validation/` | earlier corpus measurements | historical reports | **retained** as historical evidence |

## Promoted routing surface

- `src/kicad_scene/routing/geometry.py`: search representation and independent audit.
- `src/kicad_scene/routing/kernel.py`: native loader, source build, Python fallback.
- `src/kicad_scene/routing/transaction.py`: two-terminal and branch transactions.
- `src/kicad_scene/routing/planner.py`: bounded board orchestration.
- `src/kicad_scene/routing/constraints.py`: authoritative bundle adapter.
- `src/kicad_scene/routing/intent.py`: explicit policy normalization.
- `src/kicad_scene/routing/verify.py`: authoritative DRC candidate acceptance.
- `src/kicad_scene/routing/corridor.cpp`: preserved numerical kernel.

## Historical routing artifacts

The original experiment remains useful for reproducing the research baseline.
Its tests still depend on a manually built `corridor.so` and are not collected
by the project test suite. Production routing tests live under `tests/`.
The experimental `native_export.mjs` demonstrates template-backed preservation
of an existing native board. That capability is not part of the current
production exporter, which writes a native project from the internal model.
It remains historical until a real project requires native template patching.
