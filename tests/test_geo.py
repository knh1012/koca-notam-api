from app.geo import (
    AltitudeRange,
    BBox,
    Circle,
    LatLon,
    altitudes_overlap,
    circle_intersects_bbox,
    horizontal_overlap,
    parse_coord_token,
    parse_notam_space,
)
from app.timeutil import time_ranges_overlap
from datetime import datetime, timezone


SAMPLE_CIRCLE = """GG RKZZNAXX
100718 RKRRYNYX
(D3825/26 NOTAMR D3820/26
Q)RKRR/QRPCA/IV/NBO/W/000/999/3638N12727E014
A)RKRR B)2612100717 C)2612100935
E)TEMPO PROHIBITED AREA ACT AS FLW:
1. AREA : A CIRCLE RADIUS 3NM CENTERED ON 363740N1272700E
F)SFC G)UNL)
"""

SAMPLE_POLYGON = """GG RKZZNAXX
071058 RKRRYNYX
(E5665/26 NOTAMN
Q)RKRR/QRTCA/IV/BO/W/000/100/3634N12613E006
A)RKRR B)2612100600 C)2612110900
D)0600-0900
E)TEMPO RESTRICTED AREA ACT AS FLW
AREA BOUNDED BY THE FOLLOWING
363838N1261328E-363656N1261708E-363018N1261223E-363200N1260844E-363838N1261328E
F)SFC G)10000FT AMSL)
"""

SAMPLE_Q_ONLY = """(A1831/26 NOTAMN
Q)RKRR/QFMAU/IV/BO/A/000/999/3728N12626E005
A)RKSI B)2612110000 C)2612110900
E)TDWR NOT AVBL)
"""


def test_parse_coord_dm_and_dms():
    p1 = parse_coord_token("3728N12626E")
    assert p1 is not None
    assert abs(p1.lat - (37 + 28 / 60)) < 1e-6
    p2 = parse_coord_token("363740N1272700E")
    assert p2 is not None
    assert abs(p2.lat - (36 + 37 / 60 + 40 / 3600)) < 1e-6


def test_parse_circle_from_e_text():
    parsed = parse_notam_space(SAMPLE_CIRCLE)
    assert parsed.kind == "circle"
    assert parsed.circle is not None
    assert parsed.circle.radius_nm == 3.0
    assert parsed.altitude is not None
    assert parsed.altitude.lower_ft == 0.0
    assert parsed.altitude.upper_ft == 99999.0


def test_parse_polygon_and_altitude_ft():
    parsed = parse_notam_space(SAMPLE_POLYGON)
    assert parsed.kind == "polygon"
    assert parsed.polygon is not None
    assert len(parsed.polygon.vertices) >= 4
    assert parsed.altitude is not None
    assert parsed.altitude.upper_ft == 10000.0


def test_parse_q_line_circle():
    parsed = parse_notam_space(SAMPLE_Q_ONLY)
    assert parsed.kind == "circle"
    assert parsed.circle is not None
    assert parsed.circle.radius_nm == 5.0


def test_horizontal_overlap_bbox_around_incheon():
    parsed = parse_notam_space(SAMPLE_Q_ONLY)
    # RKSI vicinity
    bbox = BBox(37.40, 126.30, 37.55, 126.55)
    assert horizontal_overlap(parsed, bbox=bbox, query_circle=None) is True
    far = BBox(33.0, 126.0, 34.0, 127.0)
    assert horizontal_overlap(parsed, bbox=far, query_circle=None) is False


def test_circle_intersects_bbox():
    c = Circle(center=LatLon(37.46, 126.44), radius_nm=10)
    assert circle_intersects_bbox(c, BBox(37.40, 126.30, 37.50, 126.50)) is True
    assert circle_intersects_bbox(c, BBox(35.0, 129.0, 35.5, 129.5)) is False


def test_altitude_overlap():
    a = AltitudeRange(0, 10000)
    b = AltitudeRange(5000, 20000)
    c = AltitudeRange(15000, 20000)
    assert altitudes_overlap(a, b) is True
    assert altitudes_overlap(a, c) is False


def test_time_overlap_perm():
    qs = datetime(2026, 12, 10, tzinfo=timezone.utc)
    qe = datetime(2026, 12, 11, tzinfo=timezone.utc)
    assert time_ranges_overlap(qs, qe, "2612100000", "PERM") is True
    assert time_ranges_overlap(qs, qe, "2612120000", "2612130000") is False
