from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class Scope(str, Enum):
    """국내(D) / 국제(I). 웹 UI의 sch_inorout 과 동일."""

    domestic = "D"
    international = "I"


class NotamItem(BaseModel):
    notam_no: str = Field(description="NOTAM 번호 (예: A1831/26)")
    location: str = Field(description="LOCATION / ICAO 코드")
    fir: str | None = None
    series: str | None = None
    qcode: str | None = None
    qcode_mean: str | None = None
    ais_type: str | None = None
    issue_time: str | None = Field(default=None, description="발행시각 YYMMDDHHMM (UTC)")
    effective_start: str | None = Field(default=None, description="발효시작 YYMMDDHHMM (UTC)")
    effective_end: str | None = Field(default=None, description="발효종료 YYMMDDHHMM 또는 PERM")
    ecode: str | None = Field(default=None, description="E) 항목 요약 텍스트")
    full_text: str = Field(description="NOTAM 원문 전체")
    seq: str | None = None

    @classmethod
    def from_upstream(cls, raw: dict[str, Any]) -> NotamItem:
        return cls(
            notam_no=str(raw.get("NOTAM_NO") or ""),
            location=str(raw.get("LOCATION") or ""),
            fir=raw.get("FIR"),
            series=raw.get("SERIES") or raw.get("AIS_TYPE"),
            qcode=raw.get("QCODE"),
            qcode_mean=raw.get("QCODE_MEAN"),
            ais_type=raw.get("AIS_TYPE"),
            issue_time=raw.get("ISSUE_TIME"),
            effective_start=raw.get("EFFECTIVESTART"),
            effective_end=raw.get("EFFECTIVEEND"),
            ecode=raw.get("ECODE"),
            full_text=str(raw.get("FULL_TEXT") or ""),
            seq=str(raw["SEQ"]) if raw.get("SEQ") is not None else None,
        )


class NotamSearchRequest(BaseModel):
    location: str = Field(
        ...,
        min_length=2,
        max_length=16,
        description="ICAO LOCATION (예: RKSI, RKSS, RKPC). 대소문자 무관.",
        examples=["RKSI"],
    )
    start: datetime = Field(
        ...,
        description="발효 구간 시작 (ISO-8601). UTC 권장. 예: 2026-12-10T00:00:00Z",
        examples=["2026-12-10T00:00:00Z"],
    )
    end: datetime = Field(
        ...,
        description="발효 구간 종료 (ISO-8601). UTC 권장. 예: 2026-12-11T23:59:00Z",
        examples=["2026-12-11T23:59:00Z"],
    )
    scope: Scope = Field(default=Scope.domestic, description="국내(D) 또는 국제(I)")
    series: str | None = Field(
        default=None,
        description="SERIES 필터. 쉼표 구분 (예: A,C,E). 비우면 전체.",
    )
    notam_no: str | None = Field(default=None, description="NOTAM 번호 부분 검색")
    text: str | None = Field(
        default=None,
        description="원문 TEXT 검색. 여러 단어는 & 로 구분 (업스트림 규칙).",
    )
    airspace: list[str] | None = Field(
        default=None,
        description="공역 필터: RP/RR/RT/RA",
    )
    elevation_min: str | None = Field(default=None, description="고도 하한 FL (000~999)")
    elevation_max: str | None = Field(default=None, description="고도 상한 FL (000~999)")
    include_raw: bool = Field(
        default=True,
        description="응답에 full_text(원문) 포함 여부. false면 메타만.",
    )

    @field_validator("location")
    @classmethod
    def normalize_location(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("end")
    @classmethod
    def end_after_start(cls, value: datetime, info) -> datetime:
        start = info.data.get("start")
        if start is not None and value < start:
            raise ValueError("end must be >= start")
        return value


class NotamSearchResponse(BaseModel):
    query: dict[str, Any]
    source: str = "https://aim.koca.go.kr/xNotam/index.do?type=search2"
    total: int
    count: int
    items: list[NotamItem]
    raw_texts: list[str] = Field(
        default_factory=list,
        description="요청 조건에 맞는 NOTAM 원문(FULL_TEXT) 목록",
    )


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    upstream: str