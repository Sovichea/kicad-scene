# Electromechanical PoC stabilization and complete toolchain bootstrap

Starting revision: `200aaf3` or its latest descendant. Read ELECTROMECHANICAL-PATTERN-INSTRUCTIONS.md, CHECKPOINT.md, VALIDATION.md and the actual implementation before editing. This instruction supersedes the previous PoC completion gates where more specific. Preserve the recent native-file and review skill rules. Do not expand the pattern library beyond its existing seven patterns.

## Objective

Close the seven-pattern proof of concept with trustworthy, reproducible evidence and a usable fresh-machine installation experience. The present implementation has seven patterns, 19 skills, 259 topics and 171 reported passing tests plus eight subtests. P05 failed, M02 is partial, and M01/M03 are overstated. CI success currently establishes lightweight regression/metadata checks, not execution of all solvers.

Keep kicad-scene dependency-free, independently installable and read-only. Use existing KiCad, CAD, slicer and solver tooling. No new general CAD/EDA engine, solver, mandatory cloud service or agent framework.

## T0: Reproduce baseline and establish fail-closed validation

- Run the existing core tests, skill validator, em_patterns, em_evidence, em_retrieve, doctor and smoke commands. Record host OS/architecture, versions, revision, input fingerprints and actual test counts.
- Inspect all seven pattern manifests, evidence, generators and committed native reports. Reproduce or disprove the findings in this instruction before changing implementation.
- Introduce a shared, versioned evidence contract. Separate available, executed, passed, failed, blocked, pending, not applicable and illustrative. A successful process exit, a file's existence or a metadata string does not establish an engineering pass. Distinguish native observations, calculations, assumed/extracted-parameter simulations and physical measurements.
- Required checks must be explicit and gate validated status. Reject missing, stale, nonfinite, invalid, contradictory or failed required evidence. Use normalized repository-relative POSIX paths, real input fingerprints (geometry, material, model/solver settings, generator and relevant profile), and validate referenced outputs. Verify complete native ERC/DRC/unconnected/parity reports for each relevant variant, not only ordinary violation counts; if ERC is shared, prove schematic equivalence. Check all variants and distinguish expected scoped defects from regressions.
- Add focused negative tests: missing result collection, stale geometry hash, NaN, missing file, failed solver, missing/failed assembly step, metadata claiming complete with blocked evidence. Structural CI should pass for honest partial states while an explicit strict completion command must fail.

**Checkpoint T0:** reproducible baseline; strict validator detects every intentionally invalid state; no false validated status. Preserve previous core behavior and report unsupported native or simulation checks honestly.

## T1: Complete fresh-machine bootstrap

Extend tools/em_toolchain.py and its lock/manifest rather than replacing it. Existing automatic downloads are Windows-only for ngspice, PrusaSlicer and openEMS; KiCad, FreeCAD, Gmsh and CalculiX are discovered, not installed. Implement a small cross-platform bootstrap entry point with clear help, check, plan, install, doctor, update and uninstall. Include a documented minimal Python prerequisite or native bootstrap that detects an existing supported interpreter; never require a working solver to run setup.

- Support Windows x64 and mainstream Linux x64 first (declare tested distributions). Provide macOS Apple Silicon/Intel adapters and explicit capability limitations where packages or bindings are unavailable. Do not advertise a full profile as supported until it is tested. Do not force a Linux/macOS tool to install via Windows archives.
- Preserve independent review, electronics, mechanical, print, circuit, EM and structural profiles, plus all. Review needs only compatible Python and project-local kicad-scene; no mandatory KiCad. Install missing compatible tools only. Include KiCad CLI, compatible authoring API/stock libs and STEP model coverage; FreeCAD headless or chosen supported CAD interface; slicer CLI; ngspice; openEMS/CSXCAD and required compatible bindings; Gmsh and CalculiX. Reuse existing compatible bundles (e.g. FreeCAD-provided Gmsh/ccx). Verify actual commands, APIs and dependencies, not filenames. Keep optional simulation Python environments isolated.
- Use official releases with verified pinned hashes when downloading, or trusted platform package managers/repositories with documented package/version policy. Validate archive extraction paths, architecture, licenses, disk requirements and executable provenance. Never execute arbitrary downloaded shell scripts. Do not silently upgrade installed tools or change global PATH. Explicitly obtain authorization for administrator privileges, system package changes and any unavoidable user-level modification. A plan must distinguish local install, package-manager action, manual prerequisite, unavailable and incompatible. --yes must not bypass privilege boundaries.
- Support offline discovery/cache reuse, safe interruption and retry, partial install recovery, deterministic tool resolution, portable local configuration, managed-only update/uninstall and no credential capture. A failed download or unsupported profile must produce nonzero/explicit incomplete status; preserve existing installations. Use timeouts and actionable diagnostics.
- Provide a single documented entry command per supported OS for the desired profiles and skill registration; install the 19 skills for selected documented client paths (Codex, Claude Code, OpenCode, etc.). Check actual activation in a real client if accessible; otherwise distinguish registration from activation. Never overwrite unmanaged custom skills.
- Verify fresh-environment setup rather than only discovery on the development host. Run native KiCad ERC/DRC and STEP authoring/export smoke, CAD solid geometry, slicer output, RC transient, matched transmission-line EM and structural cantilever smoke with predeclared analytic tolerances. Check installed versions/capabilities after install. Include Windows/Linux test evidence and macOS actual evidence or a clearly unsupported/deferred matrix entry.

**Checkpoint T1:** fresh supported environments can provision all declared supported profiles with explicit authorization and one documented workflow; repeated setup changes nothing unnecessary; offline, missing, corrupt, incompatible and interrupted cases are tested. No required profile falsely reports ready. Record platform-specific installation commands and remaining blockers.

## T2: P05 differential transition full-wave blocker

The prior openEMS run reported all signal/inner-plane box primitives unused and Sdd21 approximately -140.36 dB. Treat that result as invalid, not an electrically bad design.

- Debug actual CSXCAD geometry and grid/mesh intersection, units, layer z positions/thickness, material priority, plane antipads, via spans and port excitation/reference. Inspect exported solver geometry and confirm conductor occupancy/connectivity and port attachment. Do not replace physical conductor geometry with bounding boxes.
- Establish a minimal validated uniform single-ended line, then coupled differential line with four consistent ports, then symmetric layer transition; only then asymmetric case. Confirm port ordering, excitation/normalization, reference/de-embedding, correct mixed-mode conversion and consistent terminations. Use an analytically/independently checked reference to catch invalid transmission, phase and port mapping. The symmetric case must have physically plausible transmission and balance; do not tune geometry/parameters merely to force favorable comparison.
- Run both actual native-layout variants with comparable geometry extraction and settings. Report complex S-parameters, Sdd11/Sdd21, differential-to-common conversion, delay/skew, relevant fields if available, passivity/reciprocity where applicable, mesh and boundary convergence over declared band. Define tolerances before evaluation; compare numerical noise and uncertainty to observed differences. Record every solver warning and fail on unused required conductors/ports.
- Retain native DRC/parity and real generated scene output. Document counterexample variables and controlled conditions. No arbitrary SPICE substitution for full-wave evidence.

**Checkpoint T2:** both variants complete with physically valid, reproducible full-wave results and convergence within declared tolerances. Otherwise P05 remains blocked and the PoC is not complete.

## T3: M03 assembly and actual mechanical geometry

The committed recommended M03 assembly has zero final interference but sampled vertical insertion collisions of 5.405 mm3 at +10 mm and 14.016 mm3 at +5 mm. These are not included in its pass gate. Fix this first.

- Inspect actual CAD solids and devise a valid assembly/removal sequence (e.g. justified angled insertion, removable panel or enclosure revision); keep connector mating, PCB support, antenna and required service access. Do not hide a collision by dropping the sampled positions. Use exact CAD kernel swept-volume or conservative adaptive motion checks with declared resolution/tolerance and collision tests over the whole path. Static fit and assembly motion are separate gates. Validate insertion of lid, screws/tools and mating connector/cable, including intended contact exemptions only for explicitly identified surfaces.
- Independently extract actual mounting-hole landmarks from imported board geometry and boss centers from enclosure geometry, rather than comparing manifest constants to hardcoded expected points. Apply offset/mirror fixtures to actual solids and verify transformed geometry; distinguish symmetric geometry ambiguity. Check per-component model coverage, not merely populated-minus-bare volume; test omission of one relevant component as well as all components. Missing models require an explicit conservative envelope or pending result.
- Use consistent board thickness, datums, mounting contact, tolerance chain and clearance requirement. Reconcile nominal 1.6 mm versus observed 1.54 mm; require worst-case clearance to meet a documented requirement, not just nominal clearance. Check PCB/support relationship and actual underside parts. Propagate nonfinite Boolean results as failures.
- Report native CAD solids, dimensions, locations, named interfaces, exact measured distances/interference, tolerance bounds and verified assembly path. Regenerate actual printable base/lid and run slicer using the declared profile. Confirm layer/wall/support and toolpath behavior; no physical print/ingress/EMC claims without tests.

**Checkpoint T3:** recommended variant has a verified collision-free assembly and removal path, appropriate static/worst-case clearances and per-part coverage; intentional obstruction, offset, missing model and tolerance failures are detected and block completion. Reproduce CAD and slicing results from actual inputs.

## T4: M01 actual snap-fit geometry and contact cycle

Current FEA compares rectangular beams and a 0.4 mm indenter stroke; it omits actual hook/fillet contact geometry and full engagement/release. CPE4 is plane strain, not plane stress. Current force differs from the analytical beam estimate by roughly 23–28%; do not attribute that solely to geometric nonlinearity without checking element formulation, root constraints, mesh and load scaling.

- Generate actual mating latch/catch CAD and derive mesh geometry from it, preserving root fillet, undercut, lead-in and contact surfaces. Use appropriate 3D or justified 2D formulation with correct width/force scaling. Verify small-displacement prismatic-beam analytic limit with mesh refinement and declared tolerance before actual latch analysis.
- Use nonlinear displacement-driven engagement and, for releasable design, removal. Include realistic friction sensitivity, material and large deflection as applicable. Trace entire force-displacement curve, peak insertion force, root strain in physically meaningful regions, seated retention and release force; permanent set only if constitutive model supports it. Avoid singular point stress claims. Use matched undercut/function; isolate length, thickness and fillet effects using a bounded sweep if needed.
- Use actual material/process data when available, otherwise explicitly label isotropic bulk estimates as illustrative simulation under assumptions. Distinguish print orientation and material uncertainty, not verified fatigue/creep/strength. Generate actual printable fit coupons; physical force/retention/cycle tests remain pending unless hardware and authorization available.

**Checkpoint T4:** actual latch CAD corresponds to solver geometry, analytic benchmark and mesh/contact convergence pass, full engagement/release is evaluated and limitations are explicit. A rectangular beam-only or partial indenter study does not satisfy the snap-fit checkpoint.

## T5: M02 axial and lateral boss validation

- Complete lateral structural load using a suitable actual 3D CAD-derived model; axisymmetric analysis cannot represent lateral loading. Verify existing axial CAX model load scaling, distributed load and reaction equilibrium; report total mesh nodes/elements (not only constrained-node count).
- Use same specific fastener/insert, supplier hole/depth and clamp/load assumptions in paired variants. Model actual fillet/gusset and load path. Verify displacement, strain/stress away from singularities, reactions and mesh refinement for both axial and lateral cases. The current fine-mesh peak stress of the reinforced case is slightly higher than unsupported; report this rather than assuming reinforcement reduces all stress. Reconcile result with load path and uncertainty.
- Keep bonded-hole-wall load approximation explicitly separate from actual pullout, thread/insert slip and torque-out. Produce and slice representative coupons using actual profile. Physical pullout, torque and installation durability remain pending without representative measured data or a validated model.

**Checkpoint T5:** reproducible axial and lateral results correspond to native CAD, convergence and force balance pass, coupon slicing verified, and unsupported retention claims are excluded.

## T6: P01/P03/P11 evidence quality

- P01: inspect both native branch routes, verify geometry-derived R/L model and return-path assumptions, distinguish trace inductance estimate from complete loop extraction. Preserve capacitor ESR/ESL, source/load and bulk conditions across variants. Validate AC/transient convergence, analytic limiting cases and sensitivity; report conditional findings and true circuit geometry.
- P03: further refine slot mesh and boundary/port sensitivity. Existing 400-to-300 um change is about 0.0382 in |S21| and 0.0575 in |S11| at 5 GHz, so numerical values are provisional. Define frequency-band convergence criteria and refine until met or mark evidence incomplete. Check actual filled copper geometry, PEC/loss assumptions, passivity and independent baseline; provide current/field evidence only if actually obtained.
- P11: verify dedicated Kelvin pads and force-path taps from native connectivity, copper resistance cross-section and temperature coefficients. Distinguish shared copper error from assumed shunt TCR. Confirm results with independent Ohm's-law calculations; keep example-specific error magnitude and uncertainty.

**Checkpoint T6:** three cases meet declared numerical/evidence gates, source fingerprints and complete native verification for all variants; no unsupported physical measurement.

## T7: Pattern retrieval and portable reproduction

- Make tools/em_retrieve.py return actual compact native geometry for both PCB variants (layer, pad/net/via/track relationships and relevant schematic links), not only the first board map. For mechanical patterns return CAD-derived dimensions, part IDs, relative transforms, mating/contact features, clearances, motion and evidence, not filenames and byte counts. Distinguish recommended/counterexample and observed/inferred fields. Use existing scene CLI and small CAD reports; do not implement a universal mechanical scene.
- Filter by intended metadata fields; do not treat any text match as a field-specific match. Make status and failed/pending checks prominent even when evidence is not requested. Clearly flag inapplicability and prevent failed evidence from becoming a recommendation. Test retrieval on all seven patterns, multi-domain queries and unrelated queries; measure compact output size.
- Normalize paths and reproduction commands; eliminate hardcoded development-host absolute paths in committed inputs, use resolved doctor paths. Keep optional binaries, scratch meshes/field dumps and bulky regenerable artifacts out of Git unless a documented small fixture is required. Preserve exact input hashes and deterministic summaries; verify clean checkout regeneration on a second supported environment.
- Connect the coordinator/specialist skills to actual installed retrieval and toolchain commands with progressive loading; preserve exact device-specific requirements and recent native-file review rules.

**Checkpoint T7:** selective two-variant text geometry and trustworthy status available without loading full designs; fresh checkout commands work without developer-specific paths; no stale or failed evidence hidden.

## T8: Completion, CI and benchmark

Maintain lightweight CI (skill/schema/evidence checks, regression tests, dependency-free wheel install). Add explicit opt-in native/solver/slicer jobs or reproducible local commands with logs. Never equate lightweight CI with simulation execution. Publish checkpoint status with actual commands, versions, metrics, convergence, failures, runtime, artifact sizes and commit IDs. Update CHECKPOINT.md, VALIDATION.md, electromechanical/README.md and CI documentation.

Keep the model benchmark separate: the current four held-out case specifications and scoring schema have no actual trials. Strengthen independent held-out fixtures and grading only as needed; run written-only, visual, text geometry, text+evidence trials with pinned settings if a harness exists. Otherwise mark deferred and do not claim improved engineering performance or token savings. Physical coupon and product tests remain pending unless performed.

## Definition of done and stopping rule

Close this stabilization cycle only when T0–T7 mandatory gates pass, all seven patterns satisfy their declared native and applicable solver/slicer checks, the core regression suite passes and fresh-machine bootstrap works on the declared supported platforms. Platform limitations, unavailable physical testing and deferred model trials must remain explicit. If any mandatory case is blocked, stop and report the exact blocker and smallest next action, not a new feature roadmap or fabricated success.

Do not add more patterns, new skills or a mechanical scene engine during this cycle. Do not chase numerical precision beyond predeclared engineering tolerances. After closure, use the toolkit on a real product design and decide whether broader pattern expansion is justified by observed failures. Do not publish, order fabrication or modify external user projects without authorization.

Use focused lowercase conventional commits, for example:
- test: enforce pattern evidence acceptance gates
- feat: complete toolchain bootstrap and capability checks
- fix: validate differential transition solver geometry
- fix: require collision-free enclosure assembly
- test: validate actual snap fit contact cycle
- test: complete boss lateral load analysis
- fix: expose comparative pattern geometry
- docs: record electromechanical stabilization results

Return a concise checkpoint report with pass/partial/fail/deferred status, evidence paths, commit IDs, unresolved blockers and exact reproduction commands. Store long development instructions and validation reports as Markdown files under docs/ rather than lengthy chat messages.
