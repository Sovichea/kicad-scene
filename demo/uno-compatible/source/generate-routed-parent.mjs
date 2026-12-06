// Build the native placement parent for the reviewed Uno Rev3e routing.
// The placement record is authoritative; this script reproduces it with the
// demo catalog footprints and the recorded outline. It does not route.
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {openDemoCatalog, layout} from '../../common/layout.mjs';

const [catalogSource, destination] = process.argv.slice(2);
if (!catalogSource || !destination) {
  throw Error('usage: node generate-routed-parent.mjs <catalog directory or URL> <output directory>');
}
const source = path.dirname(fileURLToPath(import.meta.url));
const read = async (name) => JSON.parse(await fs.readFile(path.join(source, name), 'utf8'));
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
await fs.mkdir(destination, {recursive: false});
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
