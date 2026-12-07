# CI and validation budget

Only CI runs automatically on pushes and pull requests. `publish.yml` runs
only when a GitHub release is published. Pull requests run one combined
Ubuntu/Python 3.12 job; pushes to main run the same job unless the push changes only
README.md or docs/. Feature branch pushes without an open PR do not
start CI. The post-merge main run intentionally verifies the merged
revision. New automatic runs cancel superseded runs for the same branch
or PR. PRs remain unfiltered to report the baseline check even on
documentation-only changes.

The baseline installs routing and development dependencies once, runs
the complete Python test suite (including routing), skill/toolchain
checks, routing fixture and CLI smoke checks, compiles a local authoring
catalog, rebuilds and tests the renderer, checks its checked-in
distribution and runs the JavaScript authoring, PCB, compressed-catalog
regressions and UNO verification script. The routing fixture uses
--no-verify only as a diagnostic regression, not engineering acceptance.

## Full compatibility

In Actions > CI > Run workflow, explicitly select **full_matrix** for
all eight Ubuntu/Windows and Python 3.10–3.13 combinations plus clean
wheel verification. The default manual run is the one-job baseline.
JavaScript checks run once in the Linux 3.12 combination. Use full
validation before release or after changes to dependencies, packaging
or platform-specific behavior.

    gh workflow run ci.yml --ref main -f full_matrix=true

Manual runs have separate concurrency groups.

## Specialist validation

All specialist workflows are manual. Project-level checks use the installed
lifecycle (`kicad-scene generate`); `demo-export.yml` continues to use the
shared builder for native manufacturing exports. Historical artifacts remain
available in Git history:

| Workflow | Scope |
| --- | --- |
| authoring.yml | Schematic tests plus sensor and Uno lifecycle project generation |
| renderer.yml | Renderer build and reproducibility |
| pcb-authoring.yml | Greenfield buck lifecycle project generation |
| compact-radio.yml | Compact radio lifecycle project and preview generation |
| standalone-erc.yml | ERC demo acceptance and injected defects |
| demo-export.yml | Native manufacturing exports and renders for selected demos |
| library-corpus.yml | Legacy library migration and corpus |

    gh workflow run compact-radio.yml --ref main
    gh workflow run standalone-erc.yml --ref main

Run relevant specialist checks before accepting a benchmark or release;
record run IDs for the exact commit. A green baseline is not evidence
of successful specialist checks or native KiCad verification.

## Job counts and budgets

Routine core CI decreases from 17 jobs per event to one. Full core
compatibility decreases from 17 to nine by combining routing and
general test matrices. Up to five additional automatically triggered
specialist jobs become manual. Counts are not measured billed minutes.
Check billing usage and budgets: this policy cannot recover minutes
already consumed or lift an existing billing hold.

If branch protection requires old matrix or specialist checks, update
the required check to the surviving baseline
`tests (ubuntu-latest, Python 3.12)`. Do not treat skipped specialist
jobs as evidence of validation.

The manual `demo-export.yml` workflow installs KiCad 10, component 3D models and librsvg, generates a
selected demo or all four and uploads candidate exports. It does not run
on push/PR and has read-only repository permissions. Review each
acceptance and render manifests before copying the corresponding export into the
repository.

## Publishing to PyPI

`.github/workflows/publish.yml` runs when a GitHub release is published. It
builds the source distribution and wheel, checks that the release tag matches
the package version, runs `twine check`, verifies that packaged data and skills
are present, and publishes with PyPI trusted publishing.

Configure the PyPI trusted publisher with these values:

| Field | Value |
| --- | --- |
| PyPI project | `kicad-scene` |
| GitHub owner | `Sovichea` |
| Repository | `kicad-scene` |
| Workflow | `publish.yml` |
| Environment | `pypi` |

Create the same environment in the GitHub repository settings if protection
rules are wanted. No PyPI token is stored in the repository.

To release, update `version` in `pyproject.toml` and `TOOL_VERSION` in
`src/kicad_scene/version.py`, update `CHANGELOG.md`, commit the changes, create
a tag such as `v0.2.0` and publish a GitHub release for that tag. The workflow
rejects a tag that does not match the package version. It does not publish from
branch pushes or pull requests.
