#!/usr/bin/env bash
# 로컬 서버(기본 http://127.0.0.1:8080) 기준 예시

BASE="${BASE_URL:-http://127.0.0.1:8080}"

echo "== health =="
curl -sS "$BASE/health" | python -m json.tool

echo
echo "== GET /v1/notams (RKSI, 하루) =="
curl -sS -G "$BASE/v1/notams" \
  --data-urlencode "location=RKSI" \
  --data-urlencode "start=2026-12-10T00:00:00Z" \
  --data-urlencode "end=2026-12-11T23:59:00Z" \
  | python -m json.tool

echo
echo "== POST /v1/notams =="
curl -sS -X POST "$BASE/v1/notams" \
  -H "Content-Type: application/json" \
  -d '{
    "location": "RKSI",
    "start": "2026-12-10T00:00:00Z",
    "end": "2026-12-11T23:59:00Z",
    "scope": "D",
    "include_raw": true
  }' | python -m json.tool

echo
echo "== POST /v1/notams/spatial (Incheon bbox) =="
curl -sS -X POST "$BASE/v1/notams/spatial" \
  -H "Content-Type: application/json" \
  -d '{
    "start": "2026-12-10T00:00:00Z",
    "end": "2026-12-10T12:00:00Z",
    "bbox": {"min_lat": 37.40, "min_lon": 126.30, "max_lat": 37.55, "max_lon": 126.55},
    "altitude": {"lower_ft": 0, "upper_ft": 10000},
    "scope": "D"
  }' | python -m json.tool