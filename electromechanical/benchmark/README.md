# Electromechanical agent benchmark

Status: **fixtures and protocol only; actual model trials are deferred.**

The benchmark compares four workflows on held-out engineering tasks:

| workflow | context supplied |
| --- | --- |
| A | written engineering skills only |
| B | written skills plus conventional images or screenshots |
| C | written skills plus textual PCB and mechanical geometry |
| D | written skills plus textual geometry and simulation evidence |

Use the same model, settings, prompts and equivalent starting designs for all
four workflows. Do not expose the reference answer or the held-out geometry
changes to the model.

## Metrics

Record per task:

- engineering defect recognition;
- false positives;
- correction success;
- native ERC, DRC, unconnected and parity results;
- electrical metrics (PDN impedance, droop, S11, S21, mixed-mode terms, current error);
- mechanical interference and clearance;
- tolerance compliance;
- contact force, retention and root strain where applicable;
- tool calls and actual model tokens, if the harness exposes them;
- engineering iterations;
- setup and task time.

Independent verification must decide whether a correction is valid. The
corrected layout or enclosure does not have to reproduce the reference
geometry exactly.

## Fixtures

`cases/` contains the task prompts and the held-out dimensions, coordinates,
orientations, materials and component references. `scoring.schema.json`
defines the result record. `results.json` is intentionally empty apart from a
deferred status. Do not fill it with invented numbers.

## Deferred work

Actual model trials require a pinned model, identical harness settings and an
independent grader. Those prerequisites are not available in this repository.
The benchmark therefore remains pending until a real trial is run.
