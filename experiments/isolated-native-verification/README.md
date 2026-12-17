# Confined native KiCad verification handoff

Experimental, opt-in, no live model invocation. This restores native feedback
inside a blind run without installing KiCad into the model's shell or allowing
the model supply native command arguments. Standalone route/audit stays unchanged.

## Roles and restrictions

- **Coordinator owns** the immutable fixture, hash manifest, benchmark
  baseline, local absolute KiCad CLI path and trusted KiCad Scene revision,
  private process/scratch directory, and report directory.
- **Agent can write only** its own trial output and a dedicated inbox (with
  agent-unwritable parents), **can read only** the trial kit, fixture,
  and response directory, and **cannot write** to responses nor read host
  fixture sources, manifests, unrelated paths, credentials, or other arms.
  Keep the worker local/offline. This file mailbox does not create OS-level
  confinement. Use the runner's OS sandbox and confirm it with synthetic
  path read/write/no-network canaries before starting any model.
- Avoid inherited user environment and writable host executables. Point
  the worker at the trusted normal KiCad CLI; never a candidate path or an
  executable found by the agent. Where the host supports a native
  least-privilege execution policy for KiCad, use it in addition to the model
  sandbox. No shared Windows filesystem mount in the model sandbox.
- The worker only reads fixed rNNN.kicad_pcb mailbox entries, not JSON input
  parameters, commands, environment, extra manifests, rules or filenames.
  Use a fresh disjoint inbox and results directory for each arm. Do not allow
  the agent to rename or replace these directories. Only complete, atomically
  published, regular single-link candidate files are accepted; no symlinks,
  junctions, devices, FIFOs, or hard links. Requests are bounded by per-file
  size, number, native command timeout and worker wall time.
- Candidate must preserve the placed project and all preexisting board
  objects. Only additive tracks, arcs, full stack vias and plain single-layer
  copper zones are accepted. Supported route fields and nesting are
  intentionally limited; unknown syntax fails closed. User-approved existing
  copper is immutable (not a repair backend). Source-backed
  kicad-scene native writeback is the natural producer. No rule or
  schematic from the mailbox is ever used. A new .kicad_dru cannot be
  smuggled into the check; a trusted existing custom-rule file must be pinned.
- Native KiCad runs in a new coordinator-private temporary project per
  request, with the original schematic/project/rules plus the proposed
  board under the exact project basename, clean config and no interactive
  shell. Native --refill-zones --save-board mutates only that copy.
  Native DRC has no pass if its execution failed or the report is missing.
  Verify physical/engineering requirements separately.

## Host example (Linux; use the same pinned source for the worker)

    export PYTHONPATH=/trusted/frozen-kicad-scene/src
    python native_verify_broker.py freeze \
      --fixture /trusted/rp2040-placed --manifest /trusted/rp2040-manifest.json \
      --stem RPI-RP2040-MINIMAL_R3-S1 --version 10.0.8 \
      --publication 18377101247ed7fb16ba19e6ec3ef1e09dd8c209 \
      --opens 150 --errors 0 --warnings 34 --parity 0
    python native_verify_broker.py preflight \
      --fixture /trusted/rp2040-placed --manifest /trusted/rp2040-manifest.json \
      --kicad /usr/bin/kicad-cli --scratch /trusted/empty-scratch \
      --report /trusted/rp2040-preflight.json
    python native_verify_broker.py serve \
      --fixture /trusted/rp2040-placed --manifest /trusted/rp2040-manifest.json \
      --kicad /usr/bin/kicad-cli --scratch /trusted/empty-scratch \
      --inbox /exchange/inbox --reports /exchange/reports \
      --requests 6 --worker-seconds 750

The first command pins trusted input; review the hashes against the benchmark
provenance rather than treating arbitrary local files as authoritative.
Use preflight before allocating any agent time. The preflight report contains
reference counts, native binary version, rule coverage and USB targets.
A request yields an input hash, refilled-copy hash, closed/open counts,
unchanged-fixture status, native scope and exact violation identity deltas.
A zero-exit submission just means a response was returned. Read
mandatory_native_gate_pass; briefs never imply acceptance.

On a Windows host with a WSL model, run the coordinator process with the
Windows Python and an absolute Windows KiCad executable path. Point it at the
fixed WSL inbox/reports directories via their explicit UNC equivalents; the
model runs the small submit client using the equivalent Linux paths, without a
Windows mount or access to the verifier executable. Stage only immutable
inputs with the coordinator and use Windows-local private scratch for KiCad.
Verify the end-to-end mailbox and UNC file safety against baseline on that
host before running any model. The submit/reply protocol and file guards have been tested on Linux. The
OS isolation policy is a separate deployment prerequisite, not supplied here.
If coordinator and agent have different OS identities, configure the exchange
so the worker can read submitted files and the agent can read responses; the
reference scripts create files with owner-only permissions.

## Agent example

    python3 kit/native_submit.py outputs/my-candidate.kicad_pcb \
      --inbox native-inbox --reports native-reports --id 1

Use consecutive request IDs beginning with 1, save candidates to the agent's
normal output directory, and verify the final exact candidate hash outside the
agent independently. A timeout, rejection, missing native evidence, unchanged
fixture or any remaining open is not a native pass. An unchanged baseline was
intentionally used to validate the mailbox, not as a routed result.

## USB differential pair

The fixture's untouched project applies USB_DIFF_90 to /USB_D+ and /USB_D-:
0.80 mm preferred differential width, 0.15 mm preferred gap, 0.15 mm
net-class clearance. Neither the official KiCad net-class preferred width nor
gap is itself a mandatory min/max DRC rule. There is no .kicad_dru in this
fixture. See the KiCad 10 PCB Editor documentation, sections Net Classes and
DRC Violation List: https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html
The broker reports this coverage gap. Check actual candidate routed geometry
using the existing kicad-scene pair-audit utility and explicit engineering
intent (no automatically invented min/max, exceptions, or impedance claim).
Native KiCad pass is coverage of the configured checks, not USB signal-integrity
or return-path evidence. This change supplies native feedback and pinned
constraints; it does not complete differential-pair routing automatically.

## Evidence

Actual RP2040 placed fixture 59bba1… verified with KiCad 10.0.8 at 150 opens,
0 errors, 0 schematic parity findings, and 34 inherited footprint warnings.
Native mailbox returned the same result on an exact replay and refused a
symlink. Ten synthetic unit checks cover append-only gate, net identity,
bounded file intake, forbidden rule changes/directives, UUID collisions,
ordinary source-backed zone/track parsing, and rejection of symlink, hard
link and FIFO. No PCB candidate was authored or model allowance spent.
