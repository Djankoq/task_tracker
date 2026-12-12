import csv
from datetime import UTC, date, datetime, timedelta
from io import BytesIO, StringIO
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from pypdf import PdfReader

from app.reports import analytics, documents


ADMIN = {"Authorization": "Bearer test-admin-token"}
MANAGER = {"Authorization": "Bearer test-active-token"}
PRIORITY_PATH = "/reports/analytics/tasks-by-priority"


def test_dashboard_period_and_project_visibility(client):
    kpi = client.get("/reports/dashboard/kpi?period=week", headers=MANAGER).json()
    chart = client.get("/reports/dashboard/deadlines-chart?period=week", headers=MANAGER).json()
    assert len(chart) == 7
    assert date.fromisoformat(chart[-1]["day"]) - date.fromisoformat(chart[0]["day"]) == timedelta(days=6)
    assert chart[0]["day"] == kpi["date_from"]
    assert chart[-1]["day"] == kpi["date_to"]
    for key, expected in (("total_tasks", 4), ("completed_tasks", 1), ("overdue_tasks", 3)):
        assert kpi[key] == sum(row[key] for row in chart) == expected
    assert kpi["in_progress_tasks"] == 1
    admin = client.get("/reports/dashboard/kpi?period=week", headers=ADMIN).json()
    assert admin["total_tasks"] == 5
    assert admin["in_progress_tasks"] == 2
    assert client.get("/reports/dashboard/kpi?period=quarter", headers=ADMIN).status_code == 400
    assert client.get("/reports/dashboard/kpi").status_code == 401


def test_dashboard_year_returns_a_continuous_365_day_series(client):
    summary = client.get("/reports/dashboard/kpi?period=year", headers=MANAGER)
    chart = client.get("/reports/dashboard/deadlines-chart?period=year", headers=MANAGER)
    assert summary.status_code == chart.status_code == 200
    kpi, points = summary.json(), chart.json()
    start = date.fromisoformat(kpi["date_from"])
    assert kpi["date_to"] == (start + timedelta(days=364)).isoformat()
    assert [row["day"] for row in points] == [(start + timedelta(days=i)).isoformat() for i in range(365)]
    for key in ("total_tasks", "completed_tasks", "overdue_tasks"):
        assert kpi[key] == sum(row[key] for row in points)


def test_priority_report_and_exports_agree(client):
    now = datetime.now(UTC).date()
    dates = {"date_from": now - timedelta(days=7), "date_to": now + timedelta(days=7)}
    json_response = client.get(PRIORITY_PATH, params=dates, headers=ADMIN)
    assert json_response.status_code == 200
    rows = json_response.json()
    assert [row["priority"] for row in rows] == ["low", "medium", "high"]
    assert sum(row["total_tasks"] for row in rows) == 8
    manager = client.get(PRIORITY_PATH, params=dates, headers=MANAGER).json()
    assert sum(row["total_tasks"] for row in manager) == 6
    for suffix in ("", "/csv", "/excel"):
        bad = client.get(
            PRIORITY_PATH + suffix, params={"date_from": dates["date_to"], "date_to": dates["date_from"]},
            headers=ADMIN,
        )
        assert bad.status_code == 400

    values = [list(map(str, (row["total_tasks"], row["completed_tasks"], row["overdue_tasks"]))) for row in rows]
    csv_response = client.get(PRIORITY_PATH + "/csv", params=dates, headers=ADMIN)
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"] == "text/csv; charset=utf-8"
    assert csv_response.content.startswith(b"\xef\xbb\xbf")
    csv_rows = list(csv.reader(StringIO(csv_response.content.decode("utf-8-sig")), delimiter=";"))
    assert csv_rows[0] == ["Приоритет", "Всего задач", "Выполнено", "Просрочено"]
    assert [row[1:] for row in csv_rows[1:]] == values

    excel = client.get(PRIORITY_PATH + "/excel", params=dates, headers=ADMIN)
    assert excel.status_code == 200
    assert excel.headers["content-type"].endswith("spreadsheetml.sheet")
    with ZipFile(BytesIO(excel.content)) as workbook:
        sheet = ElementTree.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    header = [node.text for node in sheet.findall(".//s:row[@r='1']//s:t", ns)]
    assert header == csv_rows[0]
    data = sheet.findall(".//s:row", ns)[1:]
    assert [[cell.text for cell in row.findall("s:c/s:v", ns)] for row in data] == values


@pytest.mark.parametrize("status", ["todo", "done"])
def test_task_card_pdf(client, status):
    task = client.get("/tasks/", params={"status": status}, headers=MANAGER).json()["items"][0]
    task_id = task["task_id"]
    response = client.get(f"/reports/documents/task/{task_id}/pdf", headers=MANAGER)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert f"task-{task_id}.pdf" in response.headers["content-disposition"]
    content = PdfReader(BytesIO(response.content)).pages[0].extract_text()
    assert task["title"] in content
    assert "Личный кабинет" in content


def test_pdf_uses_plain_layout_if_html_renderer_fails(client, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("Failed to render HTML")

    monkeypatch.setattr(documents, "render_task_card", broken)
    done = client.get("/tasks/?status=done", headers=MANAGER).json()["items"][0]
    response = client.get(f"/reports/documents/task/{done['task_id']}/pdf", headers=MANAGER)
    assert response.status_code == 200
    assert "Выполнена" in PdfReader(BytesIO(response.content)).pages[0].extract_text()
    assert client.get("/reports/documents/task/7/pdf", headers=MANAGER).status_code == 404


def test_admin_priority_cache_reuses_result_without_affecting_project_scope(client, monkeypatch):
    class Cache:
        def __init__(self):
            self.values = {}
            self.reads = 0

        def get(self, key):
            self.reads += 1
            return self.values.get(key)

        def setex(self, key, ttl, value):
            assert ttl == 60
            self.values[key] = value

    cache = Cache()
    monkeypatch.setenv("REPORTS_REDIS_URL", "redis://example.test")
    monkeypatch.setattr(analytics, "connect_cache", lambda _: cache)
    dates = {"date_from": "2000-01-01", "date_to": "2100-01-01"}
    assert client.get(PRIORITY_PATH, params=dates, headers=ADMIN).status_code == 200
    assert client.get(PRIORITY_PATH + "/csv", params=dates, headers=ADMIN).status_code == 200
    assert client.get(PRIORITY_PATH, params=dates, headers=MANAGER).status_code == 200
    assert cache.reads == 2
    assert len(cache.values) == 1
