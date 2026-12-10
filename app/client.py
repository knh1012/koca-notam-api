from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import settings


def to_aim_date(dt: datetime) -> str:
    """AIM UI date field: YYYY-MM-DD (UTC)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


def to_aim_time(dt: datetime) -> str:
    """AIM UI time field: HHMM (UTC)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%H%M")


class KocaNotamClient:
    """
    KOCA AIM `searchValidNotam.do` 업스트림 클라이언트.

    웹 UI(searchForm)가 IBSheet DoSearchPaging 으로 POST 하는 폼 파라미터를
    그대로 재현한다.
    """

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = (base_url or settings.koca_base_url).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.koca_timeout_seconds
        self._client = client
        self._owns_client = client is None

    async def __aenter__(self) -> KocaNotamClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self.timeout,
                headers={
                    "User-Agent": settings.koca_user_agent,
                    "Referer": settings.koca_referer,
                    "Accept": "application/json, text/javascript, */*; q=0.01",
                    "X-Requested-With": "XMLHttpRequest",
                },
                follow_redirects=True,
            )
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    def _build_form(
        self,
        *,
        location: str = "",
        start: datetime,
        end: datetime,
        scope: str = "D",
        series: str | None = None,
        notam_no: str | None = None,
        text: str | None = None,
        airspace: list[str] | None = None,
        elevation_min: str | None = None,
        elevation_max: str | None = None,
    ) -> list[tuple[str, str]]:
        # 웹 폼 serialize 순서/이름을 최대한 맞춤
        fields: list[tuple[str, str]] = [
            ("sch_series", series or ""),
            ("search_type", "V"),
            ("sch_snow_series", ""),
            ("sch_select", ""),
            ("sch_inorout", scope),
            ("sch_from_date", to_aim_date(start)),
            ("sch_from_time", to_aim_time(start)),
            ("sch_to_date", to_aim_date(end)),
            ("sch_to_time", to_aim_time(end)),
            ("sch_series", series or ""),
            ("sch_notam_no", notam_no or ""),
            ("sch_elevation_min", elevation_min or ""),
            ("sch_elevation_max", elevation_max or ""),
            ("sch_airport", (location or "").upper()),
            ("sch_full_text", text or ""),
        ]
        if airspace:
            for code in airspace:
                fields.append(("sch_airspace", code.upper()))
        return fields

    async def search_page(
        self,
        *,
        location: str = "",
        start: datetime,
        end: datetime,
        scope: str = "D",
        series: str | None = None,
        notam_no: str | None = None,
        text: str | None = None,
        airspace: list[str] | None = None,
        elevation_min: str | None = None,
        elevation_max: str | None = None,
        page: int = 1,
    ) -> dict[str, Any]:
        if self._client is None:
            raise RuntimeError("Client is not started. Use `async with KocaNotamClient()`.")

        form = self._build_form(
            location=location,
            start=start,
            end=end,
            scope=scope,
            series=series,
            notam_no=notam_no,
            text=text,
            airspace=airspace,
            elevation_min=elevation_min,
            elevation_max=elevation_max,
        )
        url = f"{self.base_url}{settings.koca_search_path}?{urlencode({'ibpage': page})}"
        response = await self._client.post(
            url,
            content=urlencode(form),
            headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"},
        )
        response.raise_for_status()
        return response.json()

    async def search_all(
        self,
        *,
        location: str = "",
        start: datetime,
        end: datetime,
        scope: str = "D",
        series: str | None = None,
        notam_no: str | None = None,
        text: str | None = None,
        airspace: list[str] | None = None,
        elevation_min: str | None = None,
        elevation_max: str | None = None,
        max_pages: int | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """모든 페이지를 순회해 DATA 목록과 Total 을 반환."""
        limit = max_pages if max_pages is not None else settings.max_pages
        collected: list[dict[str, Any]] = []
        total = 0

        for page in range(1, limit + 1):
            payload = await self.search_page(
                location=location,
                start=start,
                end=end,
                scope=scope,
                series=series,
                notam_no=notam_no,
                text=text,
                airspace=airspace,
                elevation_min=elevation_min,
                elevation_max=elevation_max,
                page=page,
            )
            rows = payload.get("DATA") or []
            total = int(payload.get("Total") or len(rows))
            collected.extend(rows)
            if not rows or len(collected) >= total:
                break

        return collected, total