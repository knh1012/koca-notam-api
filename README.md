# KOCA NOTAM API

국토교통부 **항공정보통합관리(AIM)** 항공고시보 검색 화면  
([국내/외 유효 항공고시보](https://aim.koca.go.kr/xNotam/index.do?type=search2&language=ko_KR))  
를 분석해, **원하는 LOCATION(ICAO) · 발효 시간**으로 NOTAM **원문**을 반환하는 가벼운 FastAPI 프록시입니다.

> 공식 Open API가 아니라 웹 UI가 호출하는 `searchValidNotam.do` 를 재사용하는 비공식 클라이언트입니다.  
> 공공 데이터 이용 시 출처(국토교통부 AIM)를 명시하고, 과도한 호출을 피하세요.

## 디렉터리 구조

```text
koca-notam-api/
├── README.md
├── requirements.txt
├── .gitignore
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI 엔트리포인트 / 라우트
│   ├── config.py        # 환경설정
│   ├── models.py        # 요청·응답 스키마
│   ├── client.py        # AIM 업스트림 HTTP 클라이언트
│   └── service.py       # 조회·정규화 로직
├── examples/
│   ├── curl.sh
│   └── sample_response.json
└── tests/
    └── test_client_helpers.py
```

## 업스트림 구조 (요약)

| 항목 | 값 |
|------|-----|
| UI | `/xNotam/index.do?type=search2` |
| 검색 API | `POST /xNotam/searchValidNotam.do?ibpage={n}` |
| Content-Type | `application/x-www-form-urlencoded` |
| 주요 폼 필드 | `sch_airport`(LOCATION), `sch_from_date`/`sch_from_time`, `sch_to_date`/`sch_to_time`, `sch_inorout`(D/I) |
| 응답 | `{ "DATA": [ {...} ], "Total": N }` |
| 원문 필드 | `FULL_TEXT` |

웹 검색 폼의 `serialize()` 파라미터를 그대로 재현합니다.

## 빠른 시작

```bash
cd koca-notam-api
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

브라우저에서 OpenAPI 문서: [http://127.0.0.1:8080/docs](http://127.0.0.1:8080/docs)

## API

### `GET /health`

서비스 상태 확인.

### `GET /v1/notams`

| 파라미터 | 필수 | 설명 |
|----------|------|------|
| `location` | ✅ | ICAO (예: `RKSI`, `RKSS`, `RKPC`) |
| `start` | ✅ | 발효 구간 시작 ISO-8601 (UTC 권장) |
| `end` | ✅ | 발효 구간 종료 ISO-8601 |
| `scope` | | `D`(국내, 기본) / `I`(국제) |
| `series` | | `A,C,E` 등 |
| `notam_no` | | NOTAM 번호 |
| `text` | | 원문 키워드 (`&` 구분) |
| `airspace` | | `RP`/`RR`/`RT`/`RA` (반복 가능) |
| `include_raw` | | `true`(기본)면 `raw_texts`·`full_text` 포함 |

**예시**

```bash
curl -G "http://127.0.0.1:8080/v1/notams" \
  --data-urlencode "location=RKSI" \
  --data-urlencode "start=2026-12-10T00:00:00Z" \
  --data-urlencode "end=2026-12-11T23:59:00Z"
```

응답에서 원문만 쓰려면 `raw_texts` 배열을 사용하면 됩니다.

### `POST /v1/notams`

동일한 조건을 JSON body로 전달합니다.

```bash
curl -X POST "http://127.0.0.1:8080/v1/notams" \
  -H "Content-Type: application/json" \
  -d "{\"location\":\"RKSI\",\"start\":\"2026-12-10T00:00:00Z\",\"end\":\"2026-12-11T23:59:00Z\"}"
```

## 주요 공항 LOCATION

| ICAO | 공항 |
|------|------|
| RKSI | 인천국제공항 |
| RKSS | 김포국제공항 |
| RKPC | 제주국제공항 |
| RKPK | 김해국제공항 |
| RKTU | 청주국제공항 |
| RKJJ | 광주공항 |
| RKRR | 인천 FIR (FIR 단위 공역 NOTAM) |

## 테스트

```bash
pip install pytest
pytest -q
```

## 라이선스 / 고지

- 본 저장소 코드: MIT (원하시면 LICENSE 파일을 추가하세요)
- NOTAM 데이터 저작권·이용 조건: 국토교통부 AIM 정책을 따릅니다.
- 비행 운항에 사용할 경우 반드시 공식 채널로 재확인하세요.
