"""Isolated native filled power copper review, with one net/layer at a time."""
from html import escape
from shapely.ops import unary_union
from .pdn.geometry import collect_copper, stored_fills


def build_power_view(board, *, geom_path, board_panel, svg_text):
    """Return a self-contained panel, or an empty-state message.

    Select net/layer from actual non-ground filled zones, not net-name guesses.
    Render stored zone geometry and unioned conducting copper separately.
    Draw holes as voids; surrounding geometry is optional neutral context.
    """
    fills = stored_fills(board)
    ground = {"GND", "AGND", "DGND", "PGND", "GROUND"}
    keys = {(z.net, layer) for z in board.zones
            if z.net and z.net.upper() not in ground and not z.keepout
            for layer in z.layers if layer in fills.get(z.id, {})}
    holes = unary_union([h.geometry for h in board.holes
                         if h.geometry is not None and not h.geometry.is_empty])
    views = []
    for net, layer in sorted(keys):
        polygons = [g for z in board.zones if z.net == net and not z.keepout
                    for g in fills.get(z.id, {}).get(layer, [])]
        fill = unary_union(polygons).intersection(board.outline).difference(holes)
        if fill.is_empty:
            continue
        copper = unary_union(collect_copper(board, fills, layer, net)).intersection(board.outline).difference(holes)
        views.append((net, layer, fill, copper))
    if not views:
        return '<p class="pending">No stored non-ground power zone fills to review.</p>'
    views.sort(key=lambda row: (-row[2].area, row[0], row[1]))
    x0,y0,x1,y1 = board.outline.bounds
    margin = max(1, min(x1-x0,y1-y0)*.035)
    vb = f'{x0-margin:.3f} {y0-margin:.3f} {x1-x0+2*margin:.3f} {y1-y0+2*margin:.3f}'
    groups = []
    for i,(net,layer,fill,copper) in enumerate(views):
        color = '#a74e3d' if layer == 'F.Cu' else '#315f86' if layer == 'B.Cu' else '#58636c'
        hidden = '' if i == 0 else ' style="display:none"'
        groups.append(f'<g data-power-index="{i}"{hidden}>'
            f'<path data-power-kind="fill" d="{geom_path(fill)}" fill="{color}" fill-rule="evenodd"/>'
            f'<path data-power-kind="union" d="{geom_path(copper)}" fill="{color}" fill-rule="evenodd" style="display:none"/>'
            '</g>')
    # Neutral landmarks deliberately default to hidden to expose every real notch.
    context = []
    for via in board.vias:
        if via.geometry is not None:
            context.append(f'<path d="{geom_path(via.geometry)}" fill="none" stroke="#9ba3aa" stroke-width="0.035"/>')
    for part in board.parts:
        at = part.get('at')
        if at and len(at) >= 2:
            context.append(svg_text(at[0], at[1], part.get('reference', ''), size=.7, color='#7a8187'))
    svg = (f'<svg class="board-svg" viewBox="{vb}" preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg">'
           f'<path d="{geom_path(board.outline)}" fill="#f3f4f5" fill-rule="evenodd" stroke="#58636c" stroke-width="0.15"/>'
           + ''.join(groups) + f'<path d="{geom_path(holes)}" fill="white" fill-rule="evenodd"/>'
           + '<g id="power-context" style="display:none">' + ''.join(context) + '</g></svg>')
    opts = ''.join(f'<option value="{i}" data-fill-area="{fill.area:.3f}" data-union-area="{copper.area:.3f}">{escape(net)} | {escape(layer)}</option>' for i,(net,layer,fill,copper) in enumerate(views))
    script = '''<script>(function(){
const root=document.getElementById('power-review'); if(!root)return;
const select=root.querySelector('#power-select'), kind=root.querySelector('#power-kind'), context=root.querySelector('#power-landmarks'), area=root.querySelector('#power-area');
function sync(){const opt=select.selectedOptions[0];const active=select.value;const mode=kind.value;
root.querySelectorAll('[data-power-index]').forEach(g=>{g.style.display=g.dataset.powerIndex===active?'':'none';g.querySelectorAll('[data-power-kind]').forEach(p=>p.style.display=p.dataset.powerKind===mode?'':'none');});
root.querySelector('#power-context').style.display=context.checked?'':'none';area.textContent=(mode==='fill'?opt.dataset.fillArea:opt.dataset.unionArea)+' mm²';}
select.addEventListener('change',sync);kind.addEventListener('change',sync);context.addEventListener('change',sync);sync();})();</script>'''
    return ('<div id="power-review"><div class="section-head"><h2>Power copper</h2><span class="muted">Actual stored native fill; one net and layer at a time</span></div>'
            '<div class="pdn-controls"><label>Net / layer <select id="power-select">'+opts+'</select></label>'
            '<label>Geometry <select id="power-kind"><option value="fill">Filled polygons only</option><option value="union">All conducting copper (union)</option></select></label>'
            '<label><input type="checkbox" id="power-landmarks"> Show neutral landmarks</label></div>'
            '<div class="summary-strip"><div><span class="muted">Visible copper area</span><strong id="power-area">'+f'{views[0][2].area:.3f} mm²'+'</strong></div></div>'
            + board_panel(svg) + '<p class="note">Drawn from stored zone fills, not authored outlines or mesh pixels. Union mode combines same-net pads, tracks, vias and zones without overlapping shading. Holes are real voids. Visual constrictions indicate locations for engineering inspection, not a quantitative resistance measurement; use PDN separately.</p></div>'+script)
