"""Explicit search-only reservations for authored and already filled power zones."""
from math import isfinite

from shapely import set_precision
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import triangulate, unary_union

from .geometry import clearance, shape

# Extra search margin for the 1 um DSN grid. The original native fill is
# independently checked on import; neither shape changes the source PCB.
DSN_MARGIN_MM = .005


def region_ids(ids):
    if (not isinstance(ids, list)
            or any(not isinstance(i, str) or not i for i in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("reserve_power_regions must be a list of unique region IDs")
    return sorted(ids)


def resolve(board, policy):
    """Resolve only deliberately named, protected regions with known fill."""
    regions = {z["id"]: z for z in board["regions"]}
    result = []
    for i in region_ids(policy.get("reserve_power_regions", [])):
        zone = regions.get(i)
        if (not zone or zone["net"] not in policy.get("protected_nets", [])
                or zone.get("fill_status") != "stored" or not zone.get("fills")):
            raise ValueError(f"reserved power region {i!r} must have stored fill on a protected net")
        gap = zone.get("connect_clearance", 0)
        if not isfinite(gap) or gap < 0:
            raise ValueError(f"invalid clearance in reserved power region {i!r}")
        for fill in zone["fills"]:
            poly = shape(fill["shape"])
            if (poly.geom_type != "Polygon" or poly.is_empty or not poly.is_valid
                    or fill.get("layer", zone["layer"]) != zone["layer"]):
                raise ValueError(f"unsupported stored fill in power region {i!r}")
            result.append((zone, poly))
    return result


def _gap(board, region, net, *, via=False):
    layer = region["layer"]
    gap = max(clearance(board, region["net"], net, layer), region.get("connect_clearance", 0))
    if via:
        gap = max(gap, board["rules"]["hole_clearance_mm"],
                  (board.get("constraints") or {}).get("hole_clearance_mm") or 0)
    return gap


def _search_pieces(envelope, board, layer):
    # Freerouting 2.6 drops a board keepout if it encloses an SMD pin
    # center, even for an ignored protected class. Leave a microscopic
    # window wholly inside each affected land. The land remains an
    # obstacle to foreign copper, and the import uses the exact fill.
    windows = []
    for pad in board["pads"]:
        if pad["net"] is None or layer not in pad["layers"] or pad["plated"]:
            continue
        x, y = pad["at"]
        if envelope.covers(Point(x, y)):
            slot = box(x - .01, y - .01, x + .01, y + .01)
            if not shape(pad["shape"]).covers(slot):
                raise ValueError("reserved power pad cannot safely admit a DSN pin witness")
            windows.append(slot)
    geom = set_precision(envelope.difference(unary_union(windows)), .001)
    parts = [geom] if geom.geom_type == "Polygon" else geom.geoms
    for part in parts:
        if part.is_empty:
            continue
        if not part.interiors:
            yield part
            continue
        for triangle in triangulate(part):
            clipped = triangle.intersection(part)
            for piece in ([clipped] if clipped.geom_type == "Polygon"
                          else getattr(clipped, "geoms", ())):
                if piece.geom_type == "Polygon" and piece.area > 0:
                    if piece.interiors:
                        raise ValueError("cannot split power reservation DSN keepout")
                    yield piece


def search_obstacles(board, policy, reservations):
    signals = {n: s for n, s in policy["nets"].items() if n not in policy.get("protected_nets", [])}
    for zone, poly in reservations:
        if not signals:
            continue
        # Freerouting's polygon keepout has no windows. Close holes for the
        # search only; do not imply they are occupied in authoritative copper.
        envelope = Polygon(poly.exterior)
        gap = max(_gap(board, zone, n) for n in signals)
        tracks = envelope.buffer(gap + DSN_MARGIN_MM, join_style=2)
        radii = [_gap(board, zone, n, via=True) + s["via_diameter_mm"] / 2
                 for n, s in signals.items() if s["max_vias"] > 0]
        via_area = envelope.buffer(max(radii) + DSN_MARGIN_MM, join_style=2) if radii else None
        layer = zone["layer"]
        for piece in _search_pieces(tracks, board, layer):
            yield piece, [layer], "keepout"
        if via_area is not None:
            # Through-vias span every layer. Keep the all-layer exclusion
            # but leave pin witnesses on the particular layer that has them.
            for layer in board["layers"]:
                for piece in _search_pieces(via_area, board, layer):
                    yield piece, [layer], "via_keepout"


def require_clear(board, candidate, policy):
    """Do not trust a returned session to honor the DSN's search obstacles."""
    for zone, poly in resolve(board, policy):
        layer = zone["layer"]
        for track in candidate["tracks"][len(board["tracks"]):]:
            if track["layer"] != layer:
                continue
            distance = poly.distance(LineString([track["a"], track["b"]]))
            if distance < _gap(board, zone, track["net"]) + track["width_mm"] / 2 - 1e-9:
                raise ValueError(f"Freerouting track enters reserved power region {zone['id']!r} "
                                 f"on {layer} at {track['a']} to {track['b']} mm")
        for via in candidate["vias"][len(board["vias"]):]:
            if layer not in via["layers"]:
                continue
            distance = poly.distance(Point(via["at"]))
            if distance < _gap(board, zone, via["net"], via=True) + via["diameter_mm"] / 2 - 1e-9:
                raise ValueError(f"Freerouting via enters reserved power region {zone['id']!r}")
