# kicad-scene

Render KiCad designs as reviewable text instead of pictures.

`kicad-scene` reads schematics, boards, symbol libraries and footprint
libraries and turns them into geometry plus lint findings.  Text boxes come
from KiCad's own stroke-font metrics, so overlap and clearance checks are
computed, not eyeballed.  No image is generated at review time.

## Status

Work in progress.  See `VALIDATION.md` for results against real projects.

## Install

```powershell
pip install -e .
```

## Commands

```powershell
kicad-scene build kicad/ct200h-dongle.kicad_pro -o outputs/scene
kicad-scene lint  kicad/ct200h-dongle.kicad_pro
kicad-scene zoom  kicad/ct200h-dongle.kicad_pro --near U9 --radius 12
kicad-scene map   kicad/ct200h-dongle.kicad_pcb --area 60,70,30,20
kicad-scene lib   kicad/dongle.kicad_sym
kicad-scene part  --symbol kicad/dongle.kicad_sym:LC76GABMD --footprint kicad/Dongle_RF.pretty:Quectel_L76K
```
