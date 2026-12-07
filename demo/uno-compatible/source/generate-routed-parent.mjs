// Build the native placement parent for the reviewed Uno Rev3e routing.
// The placement record is authoritative; this script reproduces it with the
// demo catalog footprints and the recorded outline. It does not route.
import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {openDemoCatalog, layout} from './layout.mjs';

const [catalogSource, destination] = process.argv.slice(2);
if (!catalogSource || !destination) {
  throw Error('usage: node generate-routed-parent.mjs <catalog directory or URL> <output directory>');
}
const source = path.dirname(fileURLToPath(import.meta.url));
const read = async (name) => JSON.parse(await fs.readFile(path.join(source, name), 'utf8'));
// The placement record names an older NPTH footprint. This is the installed
// KiCad 10 equivalent with the same 3.2 mm drill and no annular copper.
const MOUNTING_HOLE = `(footprint "MountingHole_3.2mm_M3"
  (version 20240108)
  (generator kicad_scene)
  (layer "F.Cu")
  (property "Reference" "REF**" (at 0 -4.15 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (property "Value" "MountingHole_3.2mm_M3" (at 0 4.15 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (attr exclude_from_pos_files exclude_from_bom)
  (pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask"))
)`;
const placement = await read('layout-source/placement.json');
const plan = await read('circuit-intent.json');

const byRef = new Map();
for (const sheet of plan.sheets) {
  for (const part of sheet.parts) {
    if (!byRef.has(part.ref)) byRef.set(part.ref, {...part, pins: {}});
    const physical = byRef.get(part.ref);
    if (physical.footprint !== part.footprint || physical.k !== part.k) {
      throw Error('inconsistent multiunit part ' + part.ref);
    }
    for (const [pin, net] of Object.entries(part.pins)) {
      if (pin in physical.pins) throw Error('duplicate physical pin ' + part.ref + '.' + pin);
      physical.pins[pin] = net;
    }
  }
}
const placementParts = placement.parts.filter((item) => !/^H\d+$/.test(item.reference));
const parts = [...byRef.values()];
const poses = Object.fromEntries(
  placementParts.map((item) => [item.reference, [item.origin[0], item.origin[1], item.angle]]),
);
const nets = Object.fromEntries(
  ['PWRIN', 'VIN', 'VBUS', 'USBVCC', '+5V', '+3V3', 'GND'].map((name) => [
    name,
    {width_mm: name === 'GND' ? 0.25 : 0.35},
  ]),
);
for (const name of ['XTAL1', 'XTAL2', 'USB_XTAL1', 'USB_XTAL2']) {
  nets[name] = {width_mm: 0.15, active_layers: ['F.Cu'], max_vias: 0};
}
for (const name of ['USB_DP', 'USB_DM', 'U_DP', 'U_DM']) {
  nets[name] = {width_mm: 0.18, active_layers: ['F.Cu'], max_vias: 0};
}
const catalog = await openDemoCatalog(catalogSource);
const result = await layout(catalog, {
  title: 'Uno-inspired controller (non-shield layout)',
  parts,
  outline: [0, 0, 68.58, 53.34],
  poses,
  planes: {GND: 'In1.Cu', '+5V': 'In2.Cu'},
  nets,
  priority: ['USB_DP', 'USB_DM', 'U_DP', 'U_DM', 'XTAL1', 'XTAL2', 'USB_XTAL1', 'USB_XTAL2'],
});
result.board.model.outline = placement.outline;
const localModels = {
  J3: ['USB_B_Lumberg_2411_02_Horizontal', 'usb-b-2411-02'],
  F1: ['Fuse_1812_4532Metric', 'fuse-1812'],
  U2: ['QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm', 'qfn32-5mm'],
};
for (const part of result.board.model.parts) {
  const model = localModels[part.id];
  if (!model) continue;
  const [original, replacement] = model;
  const updated = part.footprint_native.replace(
    /\(model "[^"]+\.step"/g,
    (entry) => entry.endsWith('/' + original + '.step"')
      ? '(model "${KIPRJMOD}/models/' + replacement + '.wrl"'
      : entry,
  );
  if (updated === part.footprint_native) {
    throw Error('expected stock model reference for ' + part.id);
  }
  part.footprint_native = updated;
  part.footprint_sha256 = createHash('sha256').update(updated).digest('hex');
}
for (const item of placement.parts.filter((part) => /^H\d+$/.test(part.reference))) {
  result.board.model.parts.push({
    id: item.reference,
    origin: item.origin,
    angle: item.angle,
    fixed: true,
    sheet_instance: '/',
    footprint: 'MountingHole:MountingHole_3.2mm_M3',
    value: 'MountingHole_3.2mm_M3',
    reference_at: [item.origin[0], item.origin[1] - 4.15],
    pins: {},
    footprint_native: MOUNTING_HOLE,
    footprint_sha256: null,
    footprint_source: null,
    catalog_id: result.board.model.catalog_id,
  });
}
await fs.mkdir(destination, {recursive: false});
await fs.cp(path.join(source, 'models'), path.join(destination, 'models'), {recursive: true});
await fs.writeFile(path.join(destination, 'board.json'), JSON.stringify(result.board.model, null, 2) + '\n');
await fs.writeFile(path.join(destination, 'fabrication.json'), JSON.stringify(result.fabrication, null, 2) + '\n');
await fs.writeFile(path.join(destination, 'routing-intent.json'), JSON.stringify(result.routingIntent, null, 2) + '\n');
await fs.writeFile(path.join(destination, 'mechanical-placement.json'), JSON.stringify({
  status: 'reference-demo-proposal',
  anchors: result.mechanical,
}, null, 2) + '\n');
console.log(JSON.stringify({
  status: 'parent-generated',
  parts: result.board.model.parts.length,
  pads: result.board.model.pads.length,
  outline: result.board.model.outline.kind,
}, null, 2));
