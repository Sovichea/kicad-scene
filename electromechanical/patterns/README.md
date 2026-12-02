# Pattern format

Every pattern has a `pattern.json` with `schema: "em-pattern/1"`. The format
keeps geometry, engineering intent, assumptions, solver inputs and evidence
separate. `tools/em_patterns.py` validates the required fields, native file
links, generator links and evidence files, then writes `index.json`.

## Required fields

| field | meaning |
| --- | --- |
| `id`, `slug`, `title` | stable identity |
| `domain` | `pcb`, `mechanical` or `electromechanical` |
| `version`, `status` | pattern revision and validation state |
| `engineering_principle` | the mechanism being taught |
| `mechanism`, `circuit_function`, `signal_class` | retrieval facets |
| `materials`, `manufacturing`, `joint_type`, `design_stage` | process and use facets |
| `constraints` | requirements the pattern can check |
| `sources` | source documents and links |
| `native` | actual KiCad files, CAD solids or printable derivatives |
| `generators` | reproducible generation scripts |
| `variants` | recommended and counterexample definitions |
| `variables` | controlled and measured values |
| `controls` | what is held constant |
| `assumptions` | material, process and solver assumptions |
| `geometry_observations` | measured facts from native geometry |
| `simulation_inputs` | solver, mesh, loads, ports and excitation |
| `numerical_evidence` | committed evidence file and evidence class |
| `limitations` | what the evidence does not prove |
| `validation` | checks and their actual results |

## Evidence classes

Use the narrowest truthful class:

1. observed native geometry;
2. analytical calculation;
3. simulation with assumed parameters;
4. simulation with extracted parameters;
5. physical coupon measurement;
6. complete product measurement.

The classes are not interchangeable. A simulation with assumed capacitor ESR
is not a coupon measurement. A static stress model is not a fatigue test. A
STEP export is not a slice.

## Native and derived files

Native KiCad files and parametric mechanical source are authoritative. STEP is
an exchange derivative. STL, 3MF and G-code are manufacturing derivatives.
Large solver caches, field dumps and exploratory FEA decks are ignored.

## Validation

```powershell
python tools/em_patterns.py --write-index
python tools/em_retrieve.py --mechanism decoupling --evidence
```
