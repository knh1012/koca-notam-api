from __future__ import annotations

from app.client import KocaNotamClient
from app.geo import (
    AltitudeRange,
    BBox,
    Circle,
    LatLon,
    altitudes_overlap,
    circle_to_bbox,
    geometry_payload,
    horizontal_overlap,
    parse_notam_space,
)
from app.models import (
    NotamItem,
    NotamSearchRequest,
    NotamSearchResponse,
    SpatialNotamItem,
    SpatialNotamRequest,
    SpatialNotamResponse,
)
from app.timeutil import time_ranges_overlap


async def search_notams(req: NotamSearchRequest) -> NotamSearchResponse:
    async with KocaNotamClient() as client:
        rows, total = await client.search_all(
            location=req.location,
            start=req.start,
            end=req.end,
            scope=req.scope.value,
            series=req.series,
            notam_no=req.notam_no,
            text=req.text,
            airspace=req.airspace,
            elevation_min=req.elevation_min,
            elevation_max=req.elevation_max,
        )

    items = [NotamItem.from_upstream(row) for row in rows]
    # 업스트림이 LOCATION 필터를 적용하지만, 안전하게 한 번 더 좁힌다.
    items = [item for item in items if item.location.upper() == req.location.upper()]

    if not req.include_raw:
        items = [
            item.model_copy(update={"full_text": "", "ecode": item.ecode})
            for item in items
        ]
        raw_texts: list[str] = []
    else:
        raw_texts = [item.full_text for item in items if item.full_text]

    return NotamSearchResponse(
        query={
            "location": req.location,
            "start": req.start.isoformat(),
            "end": req.end.isoformat(),
            "scope": req.scope.value,
            "series": req.series,
            "notam_no": req.notam_no,
            "text": req.text,
            "airspace": req.airspace,
        },
        total=len(items) if items else total,
        count=len(items),
        items=items,
        raw_texts=raw_texts,
    )


def _resolve_query_horizontal(req: SpatialNotamRequest) -> tuple[BBox | None, Circle | None, str]:
    if req.bbox is not None:
        bbox = BBox(
            min_lat=req.bbox.min_lat,
            min_lon=req.bbox.min_lon,
            max_lat=req.bbox.max_lat,
            max_lon=req.bbox.max_lon,
        ).normalized()
        return bbox, None, "bbox"
    assert req.center is not None
    circle = Circle(
        center=LatLon(req.center.lat, req.center.lon),
        radius_nm=req.center.radius_nm,
    )
    return None, circle, "center_radius"


async def search_notams_spatial(req: SpatialNotamRequest) -> SpatialNotamResponse:
    bbox, query_circle, horizontal_mode = _resolve_query_horizontal(req)
    query_alt = AltitudeRange(
        lower_ft=req.altitude.lower_ft,
        upper_ft=req.altitude.upper_ft,
    )

    # 수직 필터는 Q/F/G 파싱 후 클라이언트에서만 적용.
    # (업스트림 elevation 필드는 과도하게 결과를 비우는 경우가 있음)
    async with KocaNotamClient() as client:
        rows, _total = await client.search_all(
            location=req.location or "",
            start=req.start,
            end=req.end,
            scope=req.scope.value,
            series=req.series,
        )

    candidates = len(rows)
    matched: list[SpatialNotamItem] = []
    skipped_unparsed = 0

    for row in rows:
        base = NotamItem.from_upstream(row)
        parsed = parse_notam_space(base.full_text)

        temporal_ok = time_ranges_overlap(
            req.start,
            req.end,
            base.effective_start,
            base.effective_end,
        )
        if not temporal_ok:
            continue

        if parsed.kind == "unknown":
            skipped_unparsed += 1
            if not req.include_unparsed:
                continue
            horizontal_ok = True
            vertical_ok = True
        else:
            horizontal_ok = horizontal_overlap(
                parsed,
                bbox=bbox,
                query_circle=query_circle,
            )
            notam_alt = parsed.altitude or AltitudeRange(0.0, 99999.0)
            vertical_ok = altitudes_overlap(query_alt, notam_alt)

        if not (horizontal_ok and vertical_ok):
            continue

        item = SpatialNotamItem(
            **base.model_dump(),
            geometry=geometry_payload(parsed),
            match={
                "temporal": temporal_ok,
                "horizontal": horizontal_ok,
                "vertical": vertical_ok,
            },
        )
        if not req.include_raw:
            item = item.model_copy(update={"full_text": ""})
        matched.append(item)

    raw_texts = [item.full_text for item in matched if item.full_text] if req.include_raw else []

    query_payload = {
        "start": req.start.isoformat(),
        "end": req.end.isoformat(),
        "scope": req.scope.value,
        "location": req.location,
        "series": req.series,
        "altitude_ft": {
            "lower": query_alt.lower_ft,
            "upper": query_alt.upper_ft,
        },
        "horizontal_mode": horizontal_mode,
        "bbox": bbox.__dict__ if bbox is not None else None,
        "center": (
            {
                "lat": query_circle.center.lat,
                "lon": query_circle.center.lon,
                "radius_nm": query_circle.radius_nm,
                "approx_bbox": circle_to_bbox(query_circle).__dict__,
            }
            if query_circle is not None
            else None
        ),
        "include_unparsed": req.include_unparsed,
    }

    return SpatialNotamResponse(
        query=query_payload,
        candidates=candidates,
        total=len(matched),
        count=len(matched),
        items=matched,
        raw_texts=raw_texts,
        skipped_unparsed=skipped_unparsed,
    )
