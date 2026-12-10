# kicad-scene documentation

[Back to demo gallery](../README.md)

## Getting started

- [Installation and project onboarding](QUICKSTART.md): interactive setup, prerequisites, project creation and launch.
- [Toolchain management](TOOLCHAIN.md): selected tools, supported platforms, offline caches and legacy installer commands.
- [User guide and command reference](USER-GUIDE.md): reviewing boards, running checks, rendering and reproducing demos.
- [Agent onboarding](AGENT-ONBOARDING.md), [stage-aware workflow and engineering memory](AGENT-MEMORY.md), and [engineering skills](../skills/README.md).
- [Native project lifecycle](SCENE-PROJECTS.md): `init`, `generate`, scene builders and reproducible demos.

## Engineering workflows

- [Project viewer](PROJECT-VIEWER.md), [routing](ROUTING.md), [DC PDN](PDN.md).
- [Standalone ERC](STANDALONE-ERC.md), [standalone DRC](STANDALONE-DRC.md), [engineering audits](ENGINEERING-AUDITS.md), [manufacturer profiles](MANUFACTURER-PROFILES.md).
- [Manufacturer-led schematic composition and M2 audit](SCHEMATIC-REFERENCES.md).
- [Component and PCB reference catalogs](agent-context/CATALOGS.md): first-choice lookup and offline configuration.
- [Library compiler](LIBRARY-COMPILER.md) and [public component catalog](https://sovichea.github.io/kicad-scene-library/).
- [Demo redesign](DEMO-REDESIGN.md) and [demo sources](../demo/README.md).

## Development and validation

- [Development guide](DEVELOPMENT.md), [development instructions](DEVELOPMENT-INSTRUCTIONS.md), [repository agent instructions](../AGENTS.md).
- [Architecture](AGENT-NATIVE-ARCHITECTURE.md), [validation](VALIDATION.md), [CI policy](CI.md), [benchmark](BENCHMARK.md).
- [Checkpoint](CHECKPOINT.md), [review handoff](REVIEW-HANDOFF.md), [historical library validation](LEGACY-LIBRARY-VALIDATION.md), [standalone DRC plan](STANDALONE-DRC-PLAN.md).

Executable maintenance and compatibility scripts remain in `tools/`; their commands and advanced workflows are documented here rather than on the landing page.
