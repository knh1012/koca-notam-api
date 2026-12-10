from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from app import __version__
from app.config import settings
from app.models import (
    HealthResponse,
    NotamSearchRequest,
    NotamSearchResponse,
    Scope,
    SpatialNotamRequest,
    SpatialNotamResponse,
)
from app.service import search_notams, search_notams_spatial

app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description=(
        "국토교통부 AIM 항공고시보(https://aim.koca.go.kr/xNotam)의 "
        "`searchValidNotam.do` 를 래핑하여, 위치(ICAO)·발효 시간·시공간(bbox/고도) "
        "조건으로 NOTAM 원문을 반환하는 API입니다."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=__version__,
        upstream=settings.koca_base_url,
    )


@app.get("/v1/notams", response_model=NotamSearchResponse, tags=["notams"])
async def get_notams(
    location: Annotated[str, Query(min_length=2, max_length=16, examples=["RKSI"])],
    start: Annotated[datetime, Query(examples=["2026-12-10T00:00:00Z"])],
    end: Annotated[datetime, Query(examples=["2026-12-11T23:59:00Z"])],
    scope: Scope = Scope.domestic,
    series: str | None = None,
    notam_no: str | None = None,
    text: str | None = None,
    airspace: Annotated[list[str] | None, Query()] = None,
    elevation_min: str | None = None,
    elevation_max: str | None = None,
    include_raw: bool = True,
) -> NotamSearchResponse:
    """
    위치·발효 시간으로 유효 NOTAM 을 조회합니다.

    - `location`: ICAO 코드 (예: RKSI=인천, RKSS=김포, RKPC=제주)
    - `start` / `end`: 발효 구간 (ISO-8601, UTC 권장)
    - 응답의 `raw_texts` 에 원문(`FULL_TEXT`) 목록이 들어갑니다.
    """
    try:
        req = NotamSearchRequest(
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
            include_raw=include_raw,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        return await search_notams(req)
    except Exception as exc:  # noqa: BLE001 - surface upstream failures cleanly
        raise HTTPException(status_code=502, detail=f"upstream error: {exc}") from exc


@app.post("/v1/notams", response_model=NotamSearchResponse, tags=["notams"])
async def post_notams(body: NotamSearchRequest) -> NotamSearchResponse:
    """GET 과 동일한 조회를 JSON body 로 수행합니다."""
    try:
        return await search_notams(body)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"upstream error: {exc}") from exc


@app.post("/v1/notams/spatial", response_model=SpatialNotamResponse, tags=["notams"])
async def post_notams_spatial(body: SpatialNotamRequest) -> SpatialNotamResponse:
    """
    시간 + 수평(bbox 우선, 없으면 중심+반경) + 수직(ft) 조건으로
    Q라인/원문 기하를 파싱해 겹치는 NOTAM 만 반환합니다.
    """
    try:
        return await search_notams_spatial(body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"upstream error: {exc}") from exc
