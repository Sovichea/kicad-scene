# Vendored Espressif KiCad assets

## Source

- Repository: <https://github.com/espressif/kicad-libraries>
- Release: `4.0.0` (tag `4.0.0`), published 2026-11-16
- Commit: `c5b496179855afb2feb9c526e66645819af72eb8`
- Download: <https://github.com/espressif/kicad-libraries/releases/download/4.0.0/espressif-kicad-addon.zip>
- Retrieved: 2026-11-30

## Files

- `Espressif.kicad_sym` — extracted `ESP32-H2-MINI-1` symbol from the release's
  `symbols/Espressif.kicad_sym`. The default footprint was changed to the
  project-local `Espressif:ESP32-H2-MINI-1`, and the description was corrected.
- `Espressif.pretty/ESP32-H2-MINI-1.kicad_mod` — copied from the release. The
  model path was changed from
  `${KICAD8_3RD_PARTY}/3dmodels/com_github_espressif_kicad-libraries/espressif.3dshapes/ESP32-H2-MINI-1.STEP`
  to `${KIPRJMOD}/espressif.3dshapes/ESP32-H2-MINI-1.stpz`. The project footprint was saved with KiCad 10.0.8. Its front silkscreen stops at the antenna boundary and the rest of that outline is on F.Fab.
- `espressif.3dshapes/ESP32-H2-MINI-1.stpz` stores the release STEP as gzip-compressed STEP. Decompressed SHA-256 is `3ca5ac24b6943edf816eb1e75c525a42f13118cd5546b70812c1d21149bcdcab`. KiCad 10.0.8 exported the module geometry from a test board.

## License

The Espressif KiCad libraries are licensed under the
[Creative Commons CC-BY-SA 4.0 License](https://creativecommons.org/licenses/by-sa/4.0/legalcode)
with the KiCad library design exception. See the upstream
[`LICENSE.md`](https://github.com/espressif/kicad-libraries/blob/4.0.0/LICENSE.md).
The exception waives share-alike for electronic designs that use the library
data. Preserve this attribution when redistributing the library files.
