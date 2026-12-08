"""離線測試：不連學校網站，只測解析邏輯。執行：python -m pytest"""

from pu_course.catalog import to_course
from pu_course.seats import parse_seats_page
from pu_course.timeslot import Slot, find_conflicts, parse_place_time, readable_place_time


def test_single_room():
    assert parse_place_time("三 11、12、13：主顧313") == [
        Slot(3, "11", "主顧313"), Slot(3, "12", "主顧313"), Slot(3, "13", "主顧313"),
    ]


def test_two_rooms_same_day():
    assert parse_place_time("五  3：靜安127; 4：一研101") == [
        Slot(5, "3", "靜安127"), Slot(5, "4", "一研101"),
    ]


def test_two_days_with_escaped_br():
    slots = parse_place_time("二  3、 4：伯鐸313&lt;br&gt;四  6：伯鐸313")
    assert [(s.day, s.period) for s in slots] == [(2, "3"), (2, "4"), (4, "6")]
    assert readable_place_time("二  3、 4：伯鐸313&lt;br&gt;四  6：伯鐸313") == "二 3、 4：伯鐸313 ／ 四 6：伯鐸313"


def test_no_fixed_time():
    assert parse_place_time("") == []
    assert parse_place_time(None) == []


def test_conflicts():
    a = {"code": "0001", "slots": parse_place_time("一  1、 2：靜安101")}
    b = {"code": "0002", "slots": parse_place_time("一  2、 3：任垣343")}
    c = {"code": "0003", "slots": parse_place_time("二  2：任垣343")}
    assert find_conflicts([a, b, c]) == [{"day": 1, "period": "2", "codes": ["0001", "0002"]}]


def test_to_course_marks_and_remain():
    row = {"selectno": "0793", "courseName": "計算機程式設計(一)", "tea_mark": "2", "cla_cn": "財工二A",
           "cus_select_cn": "必修", "credit": "2", "tea_name": "王老師", "emp_untcode": "20210", "emp_id": "083027",
           "placeTime": "五  3：靜安127", "cour_person": "60", "stdCount": 64, "course_note": " ", "tea_status": "*"}
    course = to_course(row)
    assert course["name"] == "計算機程式設計(一)(實驗)"
    assert course["group"] == "required"
    assert course["remain"] == 0          # 超收時餘額算 0，不會變負數
    assert course["coTeaching"] is True
    assert course["teachers"][0]["url"].endswith("MjAyMTAmMDgzMDI3")


SEATS_PAGE = """<html><body><h2>選課代號：0793</h2><h2>科目名稱：計算機程式設計(一)</h2>
<table><tr><td>人數上限</td><td>60</td></tr><tr><td>修課人數</td><td>52</td></tr>
<!--<tr><td>人數餘額</td><td>8</td></tr>--></table></body></html>"""


def test_seats_page():
    assert parse_seats_page("0793", SEATS_PAGE) == {
        "code": "0793", "found": True, "name": "計算機程式設計(一)", "stage": "", "capacity": 60,
        "kind": "enrolled", "enrolled": 52, "remain": 8,
    }


def test_seats_page_unknown_code():
    page = "<html><body><h2>該選課代號不存在！</h2></body></html>"
    assert parse_seats_page("9999", page)["found"] is False


def test_escaped_html_note_becomes_text():
    row = {"selectno": "2535", "courseName": "基礎程式設計", "course_note": "資訊學院A班，&lt;a href=&quot;https://example.com&quot;&gt;課程網站&lt;/a&gt;"}
    assert to_course(row)["note"] == "資訊學院A班， 課程網站"


def test_period_times_are_in_order():
    from pu_course.timeslot import PERIOD_TIMES
    order = [PERIOD_TIMES[p] for p in sorted(PERIOD_TIMES, key=int)]
    starts = [s for s, _ in order]
    assert starts == sorted(starts)
    for start, end in order:
        assert start < end


def test_by_code_rejects_bad_input():
    from app import app
    client = app.test_client()
    assert client.post("/api/courses/by-code", json={"codes": []}).status_code == 400
    bad = client.post("/api/courses/by-code", json={"codes": ["07a3"]})
    assert bad.status_code == 400 and "07a3" in bad.get_json()["error"]
    many = client.post("/api/courses/by-code", json={"codes": [f"{i:04d}" for i in range(21)]})
    assert many.status_code == 400


def _seats_page(rows: str, stage: str = "第一階段（初選）") -> str:
    return f"""<html><body><h2>選課代號：1681</h2><h2>科目名稱：基礎日文(二)</h2>
    {stage}<br><table><tr><td>人數上限</td><td>50</td></tr>{rows}</table></body></html>"""


def test_seats_first_stage_registered():
    from pu_course.seats import parse_seats_page
    r = parse_seats_page("1681", _seats_page("<tr><td>一階加選人數</td><td>47</td></tr>"))
    assert r["kind"] == "registered" and r["capacity"] == 50 and r["registered"] == 47
    assert r["stage"] == "第一階段（初選）" and "remain" not in r


def test_seats_first_stage_wishes():
    from pu_course.seats import parse_seats_page
    rows = "".join(f"<tr><td>一階第{i}志願</td><td>{n}</td></tr>" for i, n in [(2, 3), (1, 5), (10, 1)])
    r = parse_seats_page("2267", _seats_page(rows))
    assert r["kind"] == "wishes" and r["wishes"] == [5, 3, 1] and r["registered"] == 9


def test_seats_term_from_phase_text():
    from pu_course.seats import yearsem_of
    assert yearsem_of("115下學期第一階段") == "1152"
    assert yearsem_of("115上學期第三階段（加退選）") == "1151"
    assert yearsem_of("") == ""
