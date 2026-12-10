from __future__ import annotations

from app.client import KocaNotamClient
from app.models import NotamItem, NotamSearchRequest, NotamSearchResponse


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