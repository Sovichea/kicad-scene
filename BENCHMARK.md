# Benchmark

## Deterministic query benchmark

Command:

```powershell
python tools/benchmark_queries.py
```

Outputs `outputs/benchmark/query-benchmark.json` and `.md`. It measures the
same scene engine used by the CLI; it does not include model latency.

| design | surface | chars | est tokens | seconds |
| --- | --- | ---: | ---: | ---: |
| BRD4270B | lint | 426 | 107 | 0.0001 |
| BRD4270B | zoom around U1 | 7,249 | 1,812 | 0.0012 |
| BRD4270B | nearest U1, F.Cu, 5 | 304 | 76 | 0.0032 |
| BRD4270B | distance C12/C13 | 136 | 34 | 0.0000 |
| BRD4270B | space U1, 2×1 mm | 317 | 79 | 0.3208 |
| BRD4270B | probe C12 | 1,895 | 474 | 0.0001 |

The CT200h checkout changed externally during this cycle (components were
placed outside its outline and the working tree was dirty). Its queries were
exercised, but its numbers are not a stable regression baseline and are
therefore not published in this table. Geometry and native checks for the
measured working tree are recorded in `VALIDATION.md`.

The space query is the slowest because it checks a bounded candidate grid
against shape-aware obstacles. The 0.3 s result is for 1,024 candidates
before early filtering; output remains under 100 estimated tokens.

## Probe parity

`tools/probe_parity.py` applies the same move/rotation to a temporary native
board with `pcbnew`, reloads it, lints it, and compares finding IDs and
measurements with the probe.

```powershell
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/probe_parity.py `
    --board demo/brd4270b/brd4270b.kicad_pcb --ref C12 --at 55,40 --rotation 90
```

| case | predicted | native | mismatches |
| --- | ---: | ---: | ---: |
| C12 translation to (55,40) | 2 | 2 | 0 |
| C12 translation + 90° rotation | 2 | 2 | 0 |

## V7 agent workflow benchmark

The three-workflow AI benchmark (native, lint/zoom/review, probe/suggest) has
not been run. It requires a stable model harness with identical instructions,
repeated trials and access to actual input/output token accounting. Reporting
estimated tool tokens as model usage would be incorrect.

Prerequisites before running V7:

1. Pin one model and reasoning configuration.
2. Use identical task prompts for all three workflows.
3. Run enough trials to separate workflow effects from model variance.
4. Record actual model tokens where the provider exposes them; otherwise keep
   estimated tool tokens separate.
5. Use the deterministic final lint/DRC as the independent correctness check.

Until then, the 30% iteration and 30% review-context targets are **not
verified**. The deterministic measurements above only establish that the new
queries are compact and fast enough for an agent loop.
