"""Actual local before/after comparison from the extracted PCB geometry."""
import json,sys
from pathlib import Path
from html import escape
from power_shape import padshape,geom
from shapely.geometry import box
D=Path(__file__).resolve().parent
x0,y0,w,h=80.0,82.2,5.2,5.6;scale=75;panel=w*scale;ph=h*scale
r=json.loads((D/'pair_report.json').read_text());colors={13:'#e6a3ec',14:'#83d9f2'}
s=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {2*panel+32} {ph+100}" width="{2*panel+32}" height="{ph+100}"><rect width="100%" height="100%" fill="#17231f"/>']
def path(p):return ' '.join('M'+'L'.join(f'{x:.6f},{y:.6f}' for x,y in t.coords)+'Z' for t in (p.exterior,*p.interiors))
for i,(fn,title,key) in enumerate([(D/'v61_candidate.json','V6.1 · independently routed','before'),(D/'candidate.json','V7 · common corridor','after')]):
 c=json.loads(fn.read_text());ox=8+i*(panel+16);s.append(f'<text x="{ox+panel/2}" y="25" font-size="17" text-anchor="middle" font-family="sans-serif" fill="white">{title}</text><defs><clipPath id="p{i}"><rect x="{x0}" y="{y0}" width="{w}" height="{h}"/></clipPath></defs><g transform="translate({ox},40) scale({scale}) translate({-x0},{-y0})" clip-path="url(#p{i})"><rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="#263c33"/>')
 for t in c['traces']:
  if t['layer']!='F.Cu':continue
  a,b=t['a'],t['b'];color=colors.get(t['net'],'#a28b64');op=1 if t['net'] in colors else .45
  s.append(f'<path d="M{a[0]} {a[1]}L{b[0]} {b[1]}" stroke="{color}" stroke-opacity="{op}" stroke-width="{t["width"]}" stroke-linecap="round"/>')
 for p in c['power_polygons']:
  if p['layer']=='F.Cu':s.append(f'<path d="{path(geom(p))}" fill="#ad925e" fill-opacity=".5" fill-rule="evenodd"/>')
 for f in c['parts']:
  b=f['world_box'];s.append(f'<rect x="{b[0]}" y="{b[1]}" width="{b[2]-b[0]}" height="{b[3]-b[1]}" fill="none" stroke="#80938a" stroke-width=".025"/>')
  for p in f['world_pads']:
   if p['shape'] in ('p','b'):continue
   color=colors.get(p['net'],'#81aa96' if p['net']==39 else '#ab9876');s.append(f'<path d="{path(padshape(p))}" fill="{color}" fill-opacity="{1 if p["net"] in colors else .65}" stroke="#263c33" stroke-width=".018"/>')
  if f['ref'] in ('R24','R25','U9'):s.append(f'<text x="{f["origin"][0]}" y="{f["origin"][1]-.46}" font-family="sans-serif" font-size=".24" text-anchor="middle" fill="white" stroke="#263c33" stroke-width=".06" paint-order="stroke">{escape(f["ref"])}</text>')
 for v in c['vias']:
  x,y=v['at'];s.append(f'<circle cx="{x}" cy="{y}" r="{v["diameter"]/2}" fill="#8fac9d" fill-opacity=".7"/><circle cx="{x}" cy="{y}" r="{v["drill"]/2}" fill="#263c33"/>')
 s.append('</g>');m=r[key];s.append(f'<text x="{ox+panel/2}" y="{ph+61}" font-size="14" text-anchor="middle" fill="#dce9e2" font-family="sans-serif">Skew {m["skew_mm"]:.3f} mm · target-gap overlap {m["parallel_target_gap_overlap_mm"]:.2f} mm</text>')
s.append(f'<text x="{panel+16}" y="{ph+86}" text-anchor="middle" font-size="13" font-family="sans-serif" fill="#c5d6cb">Actual front copper · D+ purple, D− blue · geometry only</text></svg>')
(D/'pair_comparison.svg').write_text(''.join(s))
