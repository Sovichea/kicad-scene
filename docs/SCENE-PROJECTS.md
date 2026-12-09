# KiCad Scene project lifecycle

`kicad-scene init` and `kicad-scene generate` are installed CLI commands.
They work independently of the source repository for native and command
builders. The JavaScript scene builders additionally need the compatible
authoring modules and Node.js; the four programmatic demos carry their authored source
in the repository and share its authoring modules. The Custom OBD2 dongle demo uses the native builder.

## Start or rebuild a project

```sh
kicad-scene init my-board
cd my-board
kicad-scene generate all
# repeat after editing authored sources:
kicad-scene generate all --force
# add native KiCad renders and the full preview:
kicad-scene generate all --full
# include the optional DC PDN solve:
kicad-scene generate all --pdn
```

`init .` initializes an existing empty directory without replacing it.
Initialization refuses nonempty directories, files and symbolic-link
destinations. The default scaffold contains a blank native schematic,
a provisional two-layer rectangular PCB outline (40 × 30 mm, 1.6 mm
thickness), project metadata, and a PDN-intent README. It deliberately
does not make up a circuit, power nets or simulation currents.

```text
my-board/
  scene-project.json       # versioned project manifest
  README.md
  .gitignore
  source/                  # authored native or programmatic source
  library/                 # optional authoring inputs / local catalogs
  simulation/pdn/          # optional authored intent.json
  build/                   # generated; never edit as source
    project/               # native .kicad_pro, .kicad_sch, .kicad_pcb
      libraries/
        footprints/        # generated project .pretty libraries
        symbols/           # generated project .kicad_sym libraries
      simulation/pdn/      # copied intent and solver results
      <stem>.review.html   # self-contained HTML preview
    render/                # schematic sheets, PCB layers and 3D renders
    verification/          # builder evidence (not hardware qualification)
    work/                  # programmatic builder intermediates, if used
    generation.json        # requested stage outcomes and build ownership
```

The same stages can be executed from the project root or from another
directory by passing its path or manifest filename:

```sh
kicad-scene generate project /path/to/my-board
kicad-scene generate render /path/to/my-board
kicad-scene generate pdn /path/to/my-board
kicad-scene generate preview /path/to/my-board
```

`generate` without arguments defaults to `all` in the nearest ancestor
project. `all` runs project and preview in order. Add `--full` to include
native KiCad renders and the full interactive preview. Native 2D plots are
publication artifacts; the preview keeps kicad-scene schematic and PCB
drawings and uses native images only for 3D. This requires KiCad 10 CLI and
either `rsvg-convert` or `cairosvg`. Add `--pdn` to include the DC
PDN stage; PDN is opt-in because a full mesh solve can be expensive and is not
required to inspect or view a project. Quick preview and PDN use kicad-scene
geometry directly and do not require native KiCad. Project must succeed before
dependent stages run. A render or PDN failure does not prevent preview
generation; the command returns nonzero for failed stages and records the
cause. An explicitly requested PDN without intent fails.

`--output` sets a build path (relative to the project, or absolute).
`--force` permits replacement of a directory only if its generation report
identifies the same project. A failed project rebuild preserves the previous
build and retains the failed candidate beside it. Successful project rebuilds
invalidate the previous render, PDN and preview by replacing the build.
`generate render --force` preserves previous renders on a failed rerun.
`pdn` and `preview` can be rerun directly; after generating a new render or
simulation, regenerate the preview to embed the latest results. Independent
stages use the existing generated native board, not a hidden regeneration
of changed source. Use a fresh output for old unmanaged build directories.

## Complete design delivery

For an accepted routed design with current fills, authored PDN intent and
approved native rules, run `kicad-scene generate delivery --force`. This is
not the quick `all` command: it generates a native project, runs strict
standalone ERC/parity/DRC with current-zone evidence, solves all PDN scenarios,
exports full KiCad plots and top/bottom 3D images, and generates full review
HTML embedding current heatmaps and the renders. It returns nonzero on a
failed stage; the generation report records status and diagnostics. Repeat
any approved explicit `--manufacturer`, `--profile`, `--stackup`, and
`--dataset` options used for the final fill and DRC. If strict
verification fails, PDN and rendering are blocked and preview is diagnostic.
A missing PDN intent is a failure, not an implicit skip. This requires KiCad
10 CLI and a rasterizer. Review the resulting artifacts and obtain human M6
approval; generation success is not fabrication approval. Intermediate `all`
and single-stage commands retain their existing behavior. See the
[delivery guide](../skills/kicad-scene/references/delivery.md).

## Manifest

Example:

```json
{
  "schema": "kicad-scene-project/1",
  "id": "my-board",
  "native_stem": "my-board",
  "source": "source",
  "builder": {"type": "native"}
}
```

`id` and `native_stem` are safe filename identifiers; `source` is an
existing project-relative directory. Optional `output` defaults to
`build`. Optional `catalog` is a path relative to the project or a URL,
and `dataset` is a local manufacturing dataset. CLI options take precedence,
then the `KICAD_SCENE_CATALOG` and `JLCPCB_DATASET` environment variables,
then the manifest settings. Paths supplied via CLI/environment are relative
to the invoking directory.

If `pdn` is absent, `simulation/pdn/intent.json` is automatically used if
present. Set `pdn` to another project-relative intent path to require it,
or to `null` to disable PDN. The original intent is copied into the native
project for the existing solver and viewer; no artificial default scenario
is created.

### Native builder

Copy matching native `.kicad_pro`, `.kicad_sch`, `.kicad_pcb`, child
schematics and local libraries from `source/`. Keep local libraries
referenced by native tables inside `source/`, with `${KIPRJMOD}`-relative
paths that work after export. The root `library/` directory is for authoring
catalog inputs. A copied native design is not automatically verified;
explicitly run ERC, parity, DRC and engineering review on it.

### Scene builder

```json
{
  "type": "scene",
  "route": "fill",
  "render_scene": false
}
```

The source `generate-project.mjs` accepts catalog and output-directory
arguments and emits `board.json`, the matching schematic and
`fabrication.json`. `route` explicitly selects `fill` for authored copper,
`route` for intentional batch routing with `routing-intent.json`, or
`replay` for reviewed authored checkpoints. Replay requires a
source-relative `replay_script`; it receives the board and checkpoint
evidence paths and fabrication flags. `render_scene` controls the source
builder's optional routed-scene diagnostic, not native image generation.
Strict constraints, ERC, parity, connectivity audit, DRC, native export
and serialized-fill checks remain authoritative. A successful candidate is
not a manufacturing release.

### Command builder

```json
{
  "type": "command",
  "command": ["{python}", "{source}/generate-project.py", "{work}"],
  "project_dir": "export/project",
  "verification_dir": "export/verification",
  "options": {"dataset": "--dataset"}
}
```

Run a trusted project-authored builder with the project directory as cwd,
without a shell. The argument array supports `{python}`, `{root}`,
`{source}`, `{work}`, `{catalog}` and `{stem}` placeholders. `{work}` is
a new directory the builder must create. `project_dir` (default `project`)
and optional `verification_dir` resolve beneath that work directory.
`verification_files` can list additional work-relative evidence files.
`optional_verification_files` copies the same kind of evidence only when the
builder produced it, for example a native netlist that requires KiCad CLI.
`options` can append `dataset` and `kicad_cli` as named flags when provided.
`KICAD_SCENE_PROJECT`, `KICAD_SCENE_CATALOG` and, when selected,
`JLCPCB_DATASET` are also passed to the builder.

The command must fail nonzero on an incomplete result and produce the
required native files on success. These are checked for readable native
document syntax, not assumed electrically qualified. This mechanism
executes project code, so generate only trusted manifests and source.

## Demos and compatibility

All demos use this manifest format and the installed CLI. No per-demo
`generate.py` wrappers are required. Source-specific composition and
reviewed replay remain with the authored design. Existing maintainer
publication workflows remain separate, with their original native
verification gates; generation never overwrites historical `export/`.

From the repository root:

```sh
kicad-scene generate all demo/buck-converter --catalog /path/to/local/catalog
kicad-scene generate all demo/sensor-filter --catalog /path/to/local/catalog
kicad-scene generate all demo/uno-compatible --catalog /path/to/local/catalog
kicad-scene generate all demo/compact-radio
kicad-scene generate all demo/custom-obd2-dongle
```
