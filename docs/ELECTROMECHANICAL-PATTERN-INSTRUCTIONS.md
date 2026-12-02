# Electromechanical engineering skill, toolchain and pattern library

## Objective and scope

Continue from the latest main commit containing the 19 skills and 259 specialist topic references. Implement the previously specified PCB simulation-validated pattern library together with a bounded mechanical pattern proof of concept and real PCB/enclosure integration. The skills are qualitative guidance, not already validated patterns. Do not rewrite the core scene engine, duplicate KiCad/CAD/simulation functionality, or implement a general mechanical-scene engine during this PoC.

Keep three independently usable components: the read-only dependency-free kicad-scene engine; portable engineering skills and selective reference/pattern retrieval; optional native CAD, slicing, extraction, and simulation tools. Native KiCad files and parametric mechanical CAD are geometry authorities. STEP is an exchange derivative; STL/3MF and slicer output are manufacturing derivatives. Keep geometry, intent, models, assumptions and evidence separate.

## M0: baseline and source audit

Run existing regression and skill structure tests. Inspect the actual repository, available toolchain, scene schema, native project status and skill links; do not assume planned setup or patterns already exist. Address only release-blocking failures or explicit scope decisions. Check applicable sources, licenses and numerical requirements for each selected pattern. Preserve immutable design snapshots; do not use a dirty external project as a baseline.

Acceptance: baseline revision, tests, available capabilities, constraints, source registry and limitations recorded. Every new numerical criterion has units, provenance, applicability, tolerance and verification method.

## M1: automated optional toolchain and skill installation

Provide idempotent doctor/check/plan/install commands with machine-readable capability and version reports. Profiles: review (Python and kicad-scene), electronics (KiCad CLI and compatible authoring/libraries), mechanical (build123d or FreeCAD parametric CAD and STEP export/import), print (supported slicer, e.g. PrusaSlicer or OrcaSlicer CLI, verified actual CLI capabilities), circuit (ngspice), EM (openEMS/CSXCAD and RF postprocessing), structural (Gmsh and CalculiX or equivalent). CFD is optional, only add OpenFOAM if a real thermal/airflow case requires it. Prefer project-local environments; pin compatible versions, reuse installations, obtain permission before administrator/global changes, verify downloads and avoid arbitrary shell execution. No mandatory public package availability. Install all 19 skills side by side or selected specialists using documented client discovery paths. Detect conflicts, manage only owned files, preserve local settings, support update/uninstall and record revision.

Acceptance: review works without KiCad/MCAD; missing optional tools do not break unrelated tasks; check/install is idempotent and offline discovery works. Test Windows/Linux where supported; document platform-specific solver limitations and runnable environment. Smoke-test known RC circuit, transmission line, STEP solid and linear cantilever against analytical expectation. No simulated pass for unavailable solver. Confirm actual skill activation where client is available; otherwise label untested.

## M2: electromechanical interface contract

Define a versioned interface manifest with board revision/fingerprint, populated variant, units, 4x4 rigid transform (explicit axis handedness and datum), outline/thickness, mounting holes and allowable contact areas, component model coverage and conservative envelopes, connector body/mating/cable swept envelopes, buttons/LEDs, antenna and isolation keepouts, heat sources and service access. Native geometry, not manually guessed bounding boxes, is authoritative; missing model coverage must be explicit.

Use KiCad STEP export with recorded options and build123d/FreeCAD import. Audit at least three non-collinear landmarks, bottom-side parts and actual connector direction, dimensions and PCB thickness. Generate compact text queries for part IDs, datum coordinates, exact clearances, collisions, swept-volume checks and tolerance ranges using CAD kernel APIs. Do not introduce a new universal scene format; use a small versioned assembly report outside core.

Acceptance: native/CAD coordinates and units agree within declared tolerance; deliberately mirrored/offset model, missing component and obstructed connector are detected; known valid contacts are separated from interference; both static fit and assembly/removal motion are checked. Native KiCad and mechanical CAD remain unchanged by inspection.

## M3: shared pattern format and geometry pipeline

Use shared pattern IDs, versioned metadata, original parametric generators, native geometry, recommended/counterexample variants, actual source links, variables/controls, applicable conditions, expected mechanisms, independently validated numerical metrics, evidence class and status. Each pattern has a compact agent-readable summary and on-demand relevant actual scene/CAD geometry. Keep large field dumps, meshes and caches ignored; commit reproducible inputs and compact results.

For PCB examples, generate actual .kicad_pro/.kicad_sch/.kicad_pcb, refill zones, generate real scene outputs, run native ERC/DRC/unconnected/parity and declare expected intentional defects. Prefer DRC-clean contrasting layouts. Extract actual copper, fills, stackup, pad/via shapes, material/port/return geometry from native files or supported export; do not simulate bounding boxes as copper.

For mechanical examples, generate native parametric source, STEP solids and appropriate 3MF/STL derivative, record export tessellation and units, actual material/process, joint state, fixture, load, contact and tolerances. Validate BREP/mesh integrity, part counts, dimensions and physical groups. Slicer preview or machine-readable actual toolpaths are required for print-specific claims; a mesh export is not a slice.

Acceptance: paired variants differ only in controlled documented variables; regenerate deterministic compact summaries; independent checks confirm model geometry and units. No fabricated inputs or evidence.

## M4: four PCB patterns (preserve earlier L5)

1. P01 local versus remote decoupling: actual mounted geometry and return; geometry-derived RLC or independently extracted parasitics; ngspice AC PDN impedance and transient droop, resonance and tolerance. Assumed parasitics only qualify as sensitivity study.
2. P03 continuous versus interrupted reference plane: actual filled reference and identical line/port excitation; full-wave openEMS or validated equivalent; S11/S21, field/current evidence if available, mesh/boundary convergence.
3. P05 differential transition: actual symmetric/asymmetric signal and return vias; consistent four-port model, mixed-mode convention; Sdd11/Sdd21 and differential-to-common conversion plus delay, convergence.
4. P11 Kelvin sensing: identical shunt/current and actual force/sense routing, copper resistance from native geometry; DC/ngspice, measurement error and temperature sensitivity.

Acceptance: each actual paired KiCad design and generated scene pass declared native checks; required simulations are executed, numerical results reproduced and tied to design fingerprint; EM cases cannot pass with arbitrary SPICE substitutions. Validate analytic limiting cases, port reference, material/mesh, passivity/reciprocity where applicable. Keep incomplete cases open.

## M5: mechanical PoC (three patterns)

M01 cantilever snap fit: create parameterized actual latch and mating lid, compare short/sharp or high-strain counterexample to manufacturable long/filleted latch. Keep undercut and assembly target constant where possible; if multiple variables change, isolate with a small sweep. For a slender rectangular beam, validate small-deflection linear limit I=b*t^3/12, F=3EI*delta/L^3, root strain=3*t*delta/(2*L^2). Then simulate actual large-deflection contact insertion/release with documented friction and material, and evaluate force-displacement, root strain away from singularities, retained load and permanent deformation only if model supports it. Use actual printed material/orientation data or label estimates. Print fit/force/cycle coupons if hardware and permission available; no fatigue-life claim from static FEA.

M02 mounting boss: compare unsupported boss to filleted/gusseted or process-approved reinforced boss with same fastener/insert and load. Use supplier-specific insert hole, depth, clamp stack and screw access; evaluate axial/lateral displacement, strain and load path using converged structural analysis. Pullout/torque-out/installation durability require physical tests or calibrated contact/thread model; bonded insert simplification must be disclosed. Produce print coupon with actual slicer profile.

M03 integrated PCB/enclosure: generate populated KiCad STEP board with both-side components, mounting features and connector; produce parametric base/lid and controlled obstruction variant. Include actual assembly sequence, connector plug insertion/cable envelope, underside clearance, screw/driver access, antenna region and material/process. Test collision, minimum clearance, tolerance stack, swept fit and export printable parts; slice one profile and inspect walls/supports/layer orientation. Add simple heat balance/conduction model only if specified; do not claim IP or EMC compliance. Compare valid vs obstructed assembly using actual CAD geometry, not pictures.

Acceptance: all three actual CAD patterns, appropriate STEP and printable outputs, geometry/assembly checks, structural solver for M01/M02, reproducible evidence and explicit pending physical tests. Distinguish solver-validated behavior under assumptions from hardware validation. If a solver cannot run, document blocker and do not mark mandatory simulation passed.

## M6: validation methodology and evidence

Record exact CAD/KiCad revision, geometry fingerprint, tool/version, commands, materials/process profile, boundary conditions, mesh, contacts, ports, load, solver tolerances and data provenance. Use analytical sanity checks, independent native geometry queries, convergence/refinement and sensitivity over material/tolerance/friction. For printed parts distinguish bulk and manufactured orthotropic data; do not derive fatigue life from isotropic static stress. Use matched physical coupons if authorized, measuring dimensional repeatability, insertion force, retention, pullout and assembly cycles; seal/IP and RF/EMC require applicable physical product tests. Report pass/fail/pending/not applicable with rationale. Never tune assumptions merely to force the desired outcome.

Acceptance: plots agree with raw numerical data; checks reproduce from committed inputs; expected bad variants detected, valid alternate solutions accepted; no hardware measurement or certification invented.

## M7: agent-facing retrieval and held-out evaluation

Index by mechanism, task, signal class, process, material and applicability. Load only relevant skill/topic/pattern metadata, scene excerpts or compact assembly report and optional evidence. Reference examples are not copy-ready. Compare written skill only, written plus conventional visuals, written plus scene/CAD text, and written plus scene/CAD text and simulation evidence. Use held-out geometry with changed coordinates, sizes, board orientations, references or materials while preserving requirements. Pin model/settings/prompts and independent grading; do not expose answer keys. Evaluate recognition, false positives, corrections, native verification, collision/tolerance/force/electrical outcomes, actual token consumption if available, tool calls, iteration count and setup/task time. Distinguish tool token estimates from actual model usage. If model harness unavailable, provide fixtures and defer results honestly.

Acceptance: compact retrieval works and generated text agrees with native geometry; benchmark protocol and held-out cases reproducible. Do not claim improvement without real trials.

## M8: CI, deliverables and stopping criteria

Provide documented commands for doctor/setup, pattern generation, native checks, circuit, EM, mechanical and print validation, and reproducible comparison report. Lightweight CI checks skill structure, schemas, fingerprints, generated summaries and core tests. Optional explicit jobs run native KiCad, slicer, numerical and expensive solvers; unavailable tiers are not executed, not passed. Keep runtime dependencies unchanged. Maintain checkpoint report including commits, test results, failed/deferred checks and limitations. Do not publish, order fabrication or run hazardous physical tests without authorization.

Mandatory PoC closure: four PCB + three mechanical patterns implemented and actual required simulations executed; native geometry, STEP/CAD, print slicing and independent verification agree; reproducible evidence and selective retrieval work; core regression passes. Physical coupon/product testing and real model benchmarking may remain explicitly pending if prerequisites unavailable; never describe them as passed. Review PoC before expanding. After closure, decide whether to expand the PCB 20-pattern initial collection and mechanical patterns based on observed failures; the longer-term 225+ concept is not a mandatory count. Do not introduce a general mechanical-scene engine, new solver, full automatic product design or indefinite scope expansion. Use focused lowercase conventional commits and stop at the defined gates.
