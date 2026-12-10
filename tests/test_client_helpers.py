from datetime import datetime, timezone

from app.client import to_aim_date, to_aim_time
from app.models import NotamItem


def test_to_aim_date_time_utc():
    dt = datetime(2026, 12, 10, 9, 1, tzinfo=timezone.utc)
    assert to_aim_date(dt) == "2026-12-10"
    assert to_aim_time(dt) == "0901"


def test_notam_item_from_upstream():
    raw = {
        "NOTAM_NO": "A1831/26",
        "LOCATION": "RKSI",
        "FIR": "RKRR",
        "SERIES": "A",
        "QCODE": "QFMAU",
        "QCODE_MEAN": "test",
        "AIS_TYPE": "A",
        "ISSUE_TIME": "2612100437",
        "EFFECTIVESTART": "2612110000",
        "EFFECTIVEEND": "2612110900",
        "ECODE": "TDWR NOT AVBL",
        "FULL_TEXT": "GG ... (A1831/26 NOTAMN ...)",
        "SEQ": "16890590",
    }
    item = NotamItem.from_upstream(raw)
    assert item.notam_no == "A1831/26"
    assert item.location == "RKSI"
    assert "A1831/26" in item.full_text