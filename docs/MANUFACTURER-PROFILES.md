# Manufacturer profiles

`kicad_scene.manufacturer` provides a versioned, deterministic catalog of
fabrication profiles, stackups and conditional rules. A selected profile is an
input to the standalone DRC constraint resolver; it never rewrites the KiCad
project.

## Commands

```powershell
# built-in conservative catalog
kicad-scene manufacturer
kicad-scene manufacturer --profile fr4-4l-o1-i0.5-standard-color-routed

# normalize a full local archive to JSON
kicad-scene manufacturer --dataset C:\path\to\jlcpcb-kicad `
  --format json -o outputs/jlcpcb-catalog.json

# use the same archive for DRC
kicad-scene drc project.kicad_pro `
  --manufacturer jlcpcb `
  --profile fr4-4l-o1-i0.5-standard-color-routed `
  --dataset C:\path\to\jlcpcb-kicad
```

The `manufacturer` command returns 0 when structural validation passes and 1
when it fails. `--stackup` validates the stackup layer count and outer copper
weight against the selected profile.

## Built-in catalog

The built-in profiles are a conservative subset derived from public JLCPCB
capability pages. They are not an official JLCPCB release.

| profile | layers | outer copper | inner copper | track | clearance | via |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `fr4-2l-o1-standard-color-routed` | 2 | 1 oz | none | 0.10 mm | 0.10 mm | 0.45 / 0.20 mm |
| `fr4-2l-o2-standard-any-routed` | 2 | 2 oz | none | 0.16 mm | 0.16 mm | 0.45 / 0.20 mm |
| `fr4-4l-o1-i0.5-standard-color-routed` | 4 | 1 oz | 0.5 oz | 0.09 mm | 0.09 mm | 0.45 / 0.20 mm |
| `fr4-4l-o1-i0.5-small-via-color-routed` | 4 | 1 oz | 0.5 oz | 0.09 mm | 0.09 mm | 0.40 / 0.20 mm |
| `fr4-6l-o1-i0.5-standard-color-routed` | 6 | 1 oz | 0.5 oz | 0.09 mm | 0.09 mm | 0.45 / 0.20 mm |

The small-via profile is an explicit opt-in paid manufacturing option, not
an automatic fallback. [JLCPCB's published capabilities](https://jlcpcb.com/capabilities/Capab)
recommend a preferred 0.20 mm hole and 0.15 mm diameter difference; they
state that a 0.20 or 0.25 mm hole with a land below 0.45 mm costs more.
The selected 0.40 / 0.20 mm geometry retains a 0.10 mm radial ring. Other
profile minima are unchanged. Existing stricter project rules remain in
force until explicitly revised. Confirm the order's small-via option and
process; this profile does not authorize via-in-pad or reduce hole spacing.

The built-in catalog also includes the public JLC04161H-1080 and JLC04161H-1080A physical four-layer stackups. Both PCB demos use the latter nominal 1.6 mm stackup. Copper/mask thicknesses follow the normalized dataset conventions; actual order availability, tolerances and controlled impedance require manufacturer confirmation.

Each profile carries minimum track width, inner and outer track width,
clearance, via diameter, via drill, via annular ring, PTH and NPTH drill,
PTH annular ring, hole spacing, edge clearance, solder-mask web and mask to
copper values. Conditional rules include pad-to-track, SMD pad spacing and
via-to-via spacing.

Every profile records `source`, `dataset_version`, `validation_status` and
`notice`. Findings derived from a profile carry these values in their
constraint provenance.

## Full archive import

The supplied full dataset is not bundled because redistribution terms were not
established. Import it from a local directory or zip. The importer expects:

```text
profiles.json
stackups.json
rules/<profile>.kicad_dru
```

The normalized catalog schema is `kicad-scene-manufacturer/1` and contains:

- `manufacturer`, `name`, `dataset_version`, `source` and `notice`
- `profiles`: profile records with parsed conditional `rules`
- `stackups`: physical layer, gap and copper-weight records
- `unsupported`: rules or constraints that could not be parsed
- `validation`: deterministic structural validation results

Import is deterministic for a given source tree. Running it twice produces the
same object. Zip extraction uses a temporary directory and cleans it up.

The supplied archive was measured locally on 2026-12-04: 115 profiles,
49 stackups, 0 structural errors and 0 warnings. The four-layer standard
profile parsed 33 conditional rules.

Structural validation checks profile identity, layer counts, positive
dimensions, via drill versus diameter, stackup gap and copper counts, and
arithmetic stackup thickness. It does not prove current order availability or
manufacturing acceptance.

## Coverage inventory

Structural validation is separate from rule coverage. Inspect the evaluated
families before treating an imported profile as fully supported:

```powershell
kicad-scene manufacturer --dataset C:\path\to\jlcpcb-kicad `
  --coverage --coverage-only --format json -o coverage.json
```

The inventory reports each rule family, imported rule count, profiles using it,
supported and unsupported records, supported conditions and unsupported
condition examples. The supplied archive currently has 16 families, 3553 rule
records and 1678 conditions. All conditions parse with the supported subset and
all 3553 records are evaluated. The archive contains no `assertion` records.
`assertion` remains an explicitly unsupported constraint kind: if one appears
in a future dataset it is counted as unsupported and marks verification
incomplete instead of being reported as evaluated.

## Rule precedence

Manufacturer rules are resolved inside the manufacturer policy first. A rule
with a condition or a layer is more specific than a global rule. The strongest
minimum in the most specific applicable tier wins, so a specific via-to-via rule
can replace a general hole-to-hole floor. Project and manufacturer policies are
combined afterwards: the stricter minimum wins and the tighter maximum wins.
Manufacturer floors cannot be weakened by project or CLI values.

## Board compatibility

Selecting a profile and stackup is not enough. The DRC compares the selected
fabrication profile with actual board metadata:

- copper layer count
- outer and inner copper weight from the board stackup
- board material
- nominal board thickness
- through, blind and buried via usage
- physical stackup layer count and outer copper weight

Missing board metadata is reported as unknown coverage, not as a pass. A layer
count or clear material mismatch is an error. For FR4 profiles, common FR4
prepreg names such as `7628 rc58%` are treated as compatible.

## Conditional rule subset

The importer parses KiCad `.kicad_dru` rules with these constraints:

- `clearance`
- `track_width`
- `via_diameter`
- `annular_width`
- `hole_size`
- `hole_clearance`
- `hole_to_hole`
- `edge_clearance`
- `silk_clearance`
- `line_width`
- `text_height`
- `text_thickness`

Conditions support `==`, `!=`, `&&`, `||` and parentheses over item fields such
as `A.Type`, `B.Type`, `A.Pad_Type`, `A.NetClass` and `A.Layer`. The condition
parser never evaluates code. A condition outside the supported grammar returns
`None`, and the rule is not applied. The DRC reports the unsupported condition
and marks coverage incomplete.

`disallow` rules are evaluated for the item types `via`, `micro_via`,
`blind_via`, `buried_via`, `track`, `pad`, `through_hole` and `npth`. For
example, the imported four-layer standard profile disallows microvias, so a
microvia in the design produces `DRC-DISALLOW`. Other assertion strings are
reported as unsupported and mark coverage incomplete.

Successful condition parsing is not the same as rule evaluation. The coverage
totals distinguish parsed conditions, supported records, unsupported conditions
and unsupported constraints. A profile with an unsupported constraint can
still import structurally, but its verification is incomplete. Strict mode
therefore fails rather than presenting the profile as fully covered.

## Stackups

`--stackup` selects a physical stackup and checks:

- layer count equals the selected profile layer count
- outer copper weights match the profile
- gap count is `layers - 1`
- copper count equals the layer count
- calculated thickness agrees with the layer arithmetic within tolerance

The stackup is reported in the DRC result and constraint summary. It does not
change copper geometry.

## Adding a manufacturer

Add a loader that returns the same `kicad-scene-manufacturer/1` shape, then
extend `load_catalog`. Keep every value sourced and versioned. Do not add
hard-coded project exceptions to the engine; project-specific mappings belong
in `kicad-scene.json`.
