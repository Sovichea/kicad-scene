# Engineering toolchain

[Documentation index](README.md)

## Normal installation

`kicad-scene setup` displays a portable numbered checkbox selector grouped by
engineering intent. Only electrical analysis and PCB routing are preselected.
Each selected capability expands to its dependencies; shared tools are installed
or reused once. Before selection, discovered tools are marked `[installed]`
(green in color-enabled terminals), missing tools are marked `[missing]`,
and partially installed groups are identified. Status is independent of
checkbox selection. The following groups are available:

| Engineering capability | Intent ID | External dependencies | Default |
| --- | --- | --- | --- |
| Electrical analysis | `electrical` | ngspice | On |
| PCB routing | `routing` | Freerouting | On |
| DC PDN analysis | `pdn` | None (embedded) | Always available |
| RF and electromagnetic analysis | `em` | openEMS | Off |
| Mechanical design | `mechanical` | FreeCAD, Gmsh | Off |
| Structural analysis | `structural` | Gmsh, CalculiX | Off |
| Thermal analysis | `thermal` | Gmsh, CalculiX | Off |
| Airflow and fluid analysis | `cfd` | OpenFOAM | Off |
| 3D printing preparation | `printing` | PrusaSlicer | Off |
| Native PCB verification and 3D rendering | `verification` | KiCad | Off |

KiCad 10 CLI and `rsvg-convert` or `cairosvg` are required for full design
delivery, including native 3D renders. They are not required for standalone
calculation or intermediate review. Install them before the final delivery stage.

The standalone [DC PDN solver](PDN.md) is embedded in kicad-scene and uses
its normal NumPy/SciPy dependencies. It is displayed without a selectable
checkbox and does not require Gmsh or CalculiX. The existing `--intent pdn`
argument is accepted as a compatibility no-op. For external finite-element
studies, select structural or thermal analysis, or use the advanced `--tool`
options. Optional groups provision dependencies, not guaranteed end-to-end
solver integrations.

Already discovered tools are reused. Missing vendor installations and other
failures are reported individually and summarized by capability. The command
exits nonzero if any selected dependency is not ready. Dependency discovery
is not equivalent to a successful engineering simulation or route.

```sh
kicad-scene setup --yes                         # required capabilities only
kicad-scene setup --yes --intent thermal --intent em  # add optional capabilities
kicad-scene setup --yes --offline               # cached archives only
# Advanced compatibility: choose an individual optional dependency
kicad-scene setup --yes --tool openems
```

Managed tools use a writable user-level root: `$XDG_DATA_HOME/kicad-scene/toolchain`
(default `~/.local/share/kicad-scene/toolchain`) on Unix, or
`%LOCALAPPDATA%/kicad-scene/toolchain` on Windows. Downloads are cached in its
`cache/` directory. To reuse an older checkout-local installation, set
`KICAD_SCENE_TOOLCHAIN_ROOT` to its `outputs/toolchain` directory before setup
and launch; existing archives are not moved automatically. The [lock file](../tools/em_toolchain.lock.json)
pins archive versions and SHA-256 hashes. Set `KICAD_SCENE_TOOLCHAIN_ROOT` to use
a shared or alternate root; `setup --root PATH` is a one-command override.
The managed Freerouting path is automatically discovered by routing. The
project launcher also exposes discovered ngspice through `NGSPICE` and `PATH`.

| Tool | Automatic installation | Notes |
| --- | --- | --- |
| ngspice 47 | Windows, Linux (source build) | Windows requires 7-Zip; Linux requires a C toolchain, make, bison and flex. Existing system ngspice is reused. |
| Freerouting 2.6.0 | Linux x86-64, Windows x64 | AppImage or administrative MSI extraction; bundled Java. |
| openEMS | Windows | Existing managed Python 3.13 environment or pinned installer/wheels. |
| PrusaSlicer | Windows | Pinned archive. |
| KiCad, FreeCAD, Gmsh, CalculiX, OpenFOAM | Discover/reuse | Install vendor packages separately if missing. |

For Debian/Ubuntu, install Linux build prerequisites with your normal system
package manager (`build-essential`, `bison`, `flex`) or install distribution
`ngspice` directly. The installer does not invoke sudo or modify the global
package manager. Other platforms can use existing trusted executable
installations. Optional tools without an automatic installer are not silently
reported as installed. The Linux source build uses the official ngspice 47
[source archive](https://sourceforge.net/projects/ngspice/files/ng-spice-rework/47/ngspice-47.tar.gz/download),
with a pinned checksum. Windows and other platform limitations remain as above.

For offline use, put the archives named in the lock file in `cache/` first.
`--offline` rejects missing or invalid archives; it does not fetch Python
packages for openEMS. The Linux source build also needs its build tools
installed beforehand.

## Advanced and legacy commands

The original scripts and profiles remain compatible; these are not needed for
normal setup. Run from the compatible source checkout:

```sh
python tools/em_toolchain.py doctor --profile routing
python tools/em_toolchain.py doctor --profile circuit
python tools/em_toolchain.py plan --profile pcb
python tools/em_toolchain.py install --profile routing --yes
python tools/em_toolchain.py update --profile routing --yes
python tools/em_toolchain.py uninstall --tool freerouting
python tools/em_toolchain.py skills install --client opencode --project
```

See `python tools/em_toolchain.py --help` for all profiles and switches.
`kicad-scene capabilities` and `kicad-scene doctor` remain read-only capability
discovery commands. See [routing](ROUTING.md) for intent, restrictions and
experimental bounded routing, and [development](DEVELOPMENT.md) for scripts.
