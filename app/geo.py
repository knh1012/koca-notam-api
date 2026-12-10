from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Literal

NM_TO_M = 1852.0
EARTH_RADIUS_M = 6371000.0

GeometryKind = Literal["circle", "polygon", "point", "fir_wide", "unknown"]


@dataclass(frozen=True)
class LatLon:
    lat: float
    lon: float


@dataclass
class Circle:
    center: LatLon
    radius_nm: float


@dataclass
class Polygon:
    vertices: list[LatLon]


@dataclass
class BBox:
    min_lat: float
    min_lon: float
    max_lat: float
    max_lon: float

    def normalized(self) -> BBox:
        return BBox(
            min_lat=min(self.min_lat, self.max_lat),
            min_lon=min(self.min_lon, self.max_lon),
            max_lat=max(self.min_lat, self.max_lat),
            max_lon=max(self.min_lon, self.max_lon),
        )

    def contains(self, p: LatLon) -> bool:
        b = self.normalized()
        return b.min_lat <= p.lat <= b.max_lat and b.min_lon <= p.lon <= b.max_lon

    def corners(self) -> list[LatLon]:
        b = self.normalized()
        return [
            LatLon(b.min_lat, b.min_lon),
            LatLon(b.min_lat, b.max_lon),
            LatLon(b.max_lat, b.min_lon),
            LatLon(b.max_lat, b.max_lon),
        ]


@dataclass
class AltitudeRange:
    lower_ft: float
    upper_ft: float


@dataclass
class ParsedNotamSpace:
    kind: GeometryKind
    circle: Circle | None = None
    polygon: Polygon | None = None
    altitude: AltitudeRange | None = None
    q_coord_raw: str | None = None
    source: str | None = None


# ICAO Q-line trailing coord: DDMMHDDDMHE[RRR] or with seconds DDMMSSHDDDMMSSH[RRR]
_COORD_TOKEN = re.compile(
    r"(?P<lat>\d{4,6}[NS])(?P<lon>\d{5,7}[EW])(?P<rad>\d{3})?",
    re.IGNORECASE,
)
_Q_LINE = re.compile(
    r"Q\)\s*(?P<body>[^\n\r]+)",
    re.IGNORECASE,
)
_CIRCLE_E = re.compile(
    r"CIRCLE\s+RADIUS\s+(?P<r>[\d.]+)\s*NM\s+CENTERED\s+ON\s+(?P<c>\d{4,6}[NS]\d{5,7}[EW])",
    re.IGNORECASE,
)
_BOUNDED = re.compile(
    r"AREA\s+BOUNDED\s+BY[\s\S]*?(?P<body>(?:\d{4,6}[NS]\d{5,7}[EW][-\s]*){3,})",
    re.IGNORECASE,
)
_FG_LINE = re.compile(
    r"^[FG]\)\s*(?P<val>.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)


def haversine_nm(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = math.radians(a.lat), math.radians(a.lon)
    lat2, lon2 = math.radians(b.lat), math.radians(b.lon)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return (2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))) / NM_TO_M


def parse_coord_token(token: str) -> LatLon | None:
    token = token.strip().upper().replace(" ", "")
    m = re.fullmatch(r"(\d{2})(\d{2})(\d{0,2})([NS])(\d{3})(\d{2})(\d{0,2})([EW])", token)
    if not m:
        return None
    lat_d, lat_m, lat_s, ns, lon_d, lon_m, lon_s, ew = m.groups()
    lat = int(lat_d) + int(lat_m) / 60.0 + (int(lat_s) if lat_s else 0) / 3600.0
    lon = int(lon_d) + int(lon_m) / 60.0 + (int(lon_s) if lon_s else 0) / 3600.0
    if ns == "S":
        lat = -lat
    if ew == "W":
        lon = -lon
    return LatLon(lat, lon)


def parse_q_altitude_field(raw: str) -> float | None:
    """Q-line lower/upper: hundreds of feet, 000=SFC, 999=UNL."""
    raw = (raw or "").strip().upper()
    if not raw or not raw.isdigit():
        return None
    value = int(raw)
    if value >= 999:
        return 99999.0
    return float(value * 100)


def parse_altitude_text(raw: str) -> float | None:
    text = (raw or "").strip().upper().replace(" ", "")
    if not text:
        return None
    if text in {"SFC", "GND", "GROUND", "SURFACE"}:
        return 0.0
    if text in {"UNL", "UNLIMITED", "UNLIM"}:
        return 99999.0
    m = re.fullmatch(r"FL(\d{1,3})", text)
    if m:
        return float(int(m.group(1)) * 100)
    m = re.fullmatch(r"(\d{1,5})(?:FT)?(?:AMSL|AGL)?", text)
    if m:
        return float(int(m.group(1)))
    return None


def _altitude_from_q_and_fg(full_text: str, q_lower: str | None, q_upper: str | None) -> AltitudeRange:
    lower = parse_q_altitude_field(q_lower or "")
    upper = parse_q_altitude_field(q_upper or "")
    f_val = g_val = None
    for match in _FG_LINE.finditer(full_text.replace("\r\n", "\n")):
        line = match.group(0)
        val = match.group("val")
        parsed = parse_altitude_text(val)
        if line.upper().startswith("F)") and parsed is not None:
            f_val = parsed
        if line.upper().startswith("G)") and parsed is not None:
            g_val = parsed
    if f_val is not None:
        lower = f_val
    if g_val is not None:
        upper = g_val
    if lower is None:
        lower = 0.0
    if upper is None:
        upper = 99999.0
    if lower > upper:
        lower, upper = upper, lower
    return AltitudeRange(lower_ft=lower, upper_ft=upper)


def _geometry_from_q_coord(coord_raw: str) -> tuple[GeometryKind, Circle | None]:
    m = _COORD_TOKEN.fullmatch(coord_raw.strip())
    if not m:
        return "unknown", None
    point = parse_coord_token(m.group("lat") + m.group("lon"))
    if point is None:
        return "unknown", None
    rad_raw = m.group("rad")
    radius = float(rad_raw) if rad_raw is not None else 0.0
    if radius >= 999:
        return "fir_wide", Circle(center=point, radius_nm=999.0)
    if radius <= 0:
        return "point", Circle(center=point, radius_nm=0.0)
    return "circle", Circle(center=point, radius_nm=radius)


def _polygon_from_bounded_text(body: str) -> Polygon | None:
    vertices: list[LatLon] = []
    for match in _COORD_TOKEN.finditer(body.replace("\n", " ")):
        p = parse_coord_token(match.group("lat") + match.group("lon"))
        if p is not None:
            vertices.append(p)
    if len(vertices) < 3:
        return None
    return Polygon(vertices=vertices)


def parse_notam_space(full_text: str) -> ParsedNotamSpace:
    text = full_text or ""
    q_lower = q_upper = q_coord = None
    q_match = _Q_LINE.search(text)
    if q_match:
        parts = [p.strip() for p in q_match.group("body").split("/")]
        # Q)FIR/QCODE/TRAFFIC/PURPOSE/SCOPE/LOWER/UPPER/COORD
        if len(parts) >= 8:
            q_lower, q_upper, q_coord = parts[5], parts[6], parts[7].split()[0]
        elif len(parts) >= 7:
            q_lower, q_upper = parts[5], parts[6]

    altitude = _altitude_from_q_and_fg(text, q_lower, q_upper)

    circle_match = _CIRCLE_E.search(text)
    if circle_match:
        center = parse_coord_token(circle_match.group("c"))
        if center is not None:
            return ParsedNotamSpace(
                kind="circle",
                circle=Circle(center=center, radius_nm=float(circle_match.group("r"))),
                altitude=altitude,
                q_coord_raw=q_coord,
                source="E_CIRCLE",
            )

    bounded = _BOUNDED.search(text)
    if bounded:
        poly = _polygon_from_bounded_text(bounded.group("body"))
        if poly is not None:
            return ParsedNotamSpace(
                kind="polygon",
                polygon=poly,
                altitude=altitude,
                q_coord_raw=q_coord,
                source="E_POLYGON",
            )

    if q_coord:
        kind, circle = _geometry_from_q_coord(q_coord)
        return ParsedNotamSpace(
            kind=kind,
            circle=circle,
            altitude=altitude,
            q_coord_raw=q_coord,
            source="Q_LINE",
        )

    return ParsedNotamSpace(kind="unknown", altitude=altitude, source=None)


def altitudes_overlap(a: AltitudeRange, b: AltitudeRange) -> bool:
    return a.lower_ft <= b.upper_ft and b.lower_ft <= a.upper_ft


def _point_in_polygon(point: LatLon, poly: Polygon) -> bool:
    # Ray casting
    x, y = point.lon, point.lat
    inside = False
    verts = poly.vertices
    n = len(verts)
    j = n - 1
    for i in range(n):
        xi, yi = verts[i].lon, verts[i].lat
        xj, yj = verts[j].lon, verts[j].lat
        intersect = ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-15) + xi
        )
        if intersect:
            inside = not inside
        j = i
    return inside


def _segment_intersects(a1: LatLon, a2: LatLon, b1: LatLon, b2: LatLon) -> bool:
    def orient(p: LatLon, q: LatLon, r: LatLon) -> float:
        return (q.lon - p.lon) * (r.lat - p.lat) - (q.lat - p.lat) * (r.lon - p.lon)

    def on_segment(p: LatLon, q: LatLon, r: LatLon) -> bool:
        return (
            min(p.lon, r.lon) <= q.lon <= max(p.lon, r.lon)
            and min(p.lat, r.lat) <= q.lat <= max(p.lat, r.lat)
        )

    o1 = orient(a1, a2, b1)
    o2 = orient(a1, a2, b2)
    o3 = orient(b1, b2, a1)
    o4 = orient(b1, b2, a2)
    if o1 * o2 < 0 and o3 * o4 < 0:
        return True
    if o1 == 0 and on_segment(a1, b1, a2):
        return True
    if o2 == 0 and on_segment(a1, b2, a2):
        return True
    if o3 == 0 and on_segment(b1, a1, b2):
        return True
    if o4 == 0 and on_segment(b1, a2, b2):
        return True
    return False


def _distance_point_to_bbox_nm(point: LatLon, bbox: BBox) -> float:
    b = bbox.normalized()
    clamped = LatLon(
        lat=min(max(point.lat, b.min_lat), b.max_lat),
        lon=min(max(point.lon, b.min_lon), b.max_lon),
    )
    return haversine_nm(point, clamped)


def circle_intersects_bbox(circle: Circle, bbox: BBox) -> bool:
    if bbox.contains(circle.center):
        return True
    return _distance_point_to_bbox_nm(circle.center, bbox) <= circle.radius_nm


def circle_intersects_circle(a: Circle, b: Circle) -> bool:
    return haversine_nm(a.center, b.center) <= (a.radius_nm + b.radius_nm)


def polygon_intersects_bbox(poly: Polygon, bbox: BBox) -> bool:
    b = bbox.normalized()
    if any(b.contains(v) for v in poly.vertices):
        return True
    if any(_point_in_polygon(c, poly) for c in b.corners()):
        return True
    # edge intersections against bbox edges
    box_edges = [
        (b.corners()[0], b.corners()[1]),
        (b.corners()[1], b.corners()[3]),
        (b.corners()[3], b.corners()[2]),
        (b.corners()[2], b.corners()[0]),
    ]
    verts = poly.vertices
    for i in range(len(verts)):
        a1, a2 = verts[i], verts[(i + 1) % len(verts)]
        for e1, e2 in box_edges:
            if _segment_intersects(a1, a2, e1, e2):
                return True
    return False


def _distance_point_to_segment_nm(point: LatLon, a: LatLon, b: LatLon) -> float:
    """Approximate local distance of point to segment using equirectangular meters."""
    lat0 = math.radians((a.lat + b.lat + point.lat) / 3.0)
    def to_xy(p: LatLon) -> tuple[float, float]:
        x = math.radians(p.lon) * math.cos(lat0) * EARTH_RADIUS_M
        y = math.radians(p.lat) * EARTH_RADIUS_M
        return x, y

    ax, ay = to_xy(a)
    bx, by = to_xy(b)
    px, py = to_xy(point)
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return haversine_nm(point, a)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    qx, qy = ax + t * dx, ay + t * dy
    dist_m = math.hypot(px - qx, py - qy)
    return dist_m / NM_TO_M


def polygon_intersects_circle(poly: Polygon, circle: Circle) -> bool:
    if _point_in_polygon(circle.center, poly):
        return True
    if any(haversine_nm(v, circle.center) <= circle.radius_nm for v in poly.vertices):
        return True
    verts = poly.vertices
    for i in range(len(verts)):
        if _distance_point_to_segment_nm(circle.center, verts[i], verts[(i + 1) % len(verts)]) <= circle.radius_nm:
            return True
    return False


def horizontal_overlap(
    parsed: ParsedNotamSpace,
    *,
    bbox: BBox | None,
    query_circle: Circle | None,
) -> bool:
    if parsed.kind == "fir_wide":
        return True
    if parsed.kind == "unknown":
        return False

    if parsed.kind in {"circle", "point"} and parsed.circle is not None:
        c = parsed.circle
        if bbox is not None:
            return circle_intersects_bbox(c, bbox)
        if query_circle is not None:
            return circle_intersects_circle(c, query_circle)
        return False

    if parsed.kind == "polygon" and parsed.polygon is not None:
        if bbox is not None:
            return polygon_intersects_bbox(parsed.polygon, bbox)
        if query_circle is not None:
            return polygon_intersects_circle(parsed.polygon, query_circle)
        return False

    return False


def circle_to_bbox(circle: Circle) -> BBox:
    """Rough geographic bbox from circle (good enough for Korea-scale queries)."""
    # 1 deg lat ~ 60 NM
    dlat = circle.radius_nm / 60.0
    cos_lat = max(0.2, math.cos(math.radians(circle.center.lat)))
    dlon = circle.radius_nm / (60.0 * cos_lat)
    return BBox(
        min_lat=circle.center.lat - dlat,
        min_lon=circle.center.lon - dlon,
        max_lat=circle.center.lat + dlat,
        max_lon=circle.center.lon + dlon,
    ).normalized()


def geometry_payload(parsed: ParsedNotamSpace) -> dict:
    payload: dict = {
        "kind": parsed.kind,
        "source": parsed.source,
        "q_coord_raw": parsed.q_coord_raw,
    }
    if parsed.circle is not None:
        payload["circle"] = {
            "lat": parsed.circle.center.lat,
            "lon": parsed.circle.center.lon,
            "radius_nm": parsed.circle.radius_nm,
        }
    if parsed.polygon is not None:
        payload["polygon"] = [
            {"lat": v.lat, "lon": v.lon} for v in parsed.polygon.vertices
        ]
    if parsed.altitude is not None:
        payload["altitude_ft"] = {
            "lower": parsed.altitude.lower_ft,
            "upper": parsed.altitude.upper_ft,
        }
    return payload
