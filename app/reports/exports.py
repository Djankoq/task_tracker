import csv
from collections.abc import Iterator
from functools import partial
from io import StringIO
from tempfile import TemporaryFile

from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
from xlsxwriter import Workbook

from app.reports.metrics import PRIORITY_LABELS, PriorityCounts


CSV_TYPE = "text/csv"
EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
HEADERS = ("Приоритет", "Всего задач", "Выполнено", "Просрочено")


def export_rows(report: list[PriorityCounts]):
    for row in report:
        yield (PRIORITY_LABELS[row.priority], row.total_tasks, row.completed_tasks, row.overdue_tasks)


def csv_chunks(report: list[PriorityCounts]) -> Iterator[bytes]:
    yield b"\xef\xbb\xbf"
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(HEADERS)
    yield buffer.getvalue().encode("utf-8")
    for row in export_rows(report):
        buffer.seek(0)
        buffer.truncate()
        writer.writerow(row)
        yield buffer.getvalue().encode("utf-8")


def excel_response(report: list[PriorityCounts], filename: str) -> StreamingResponse:
    file = TemporaryFile(mode="w+b")
    try:
        with Workbook(file, {"constant_memory": True}) as workbook:
            sheet = workbook.add_worksheet("Задачи по приоритету")
            header = workbook.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#433B78"})
            sheet.set_column("A:D", 18)
            sheet.freeze_panes(1, 0)
            sheet.write_row(0, 0, HEADERS, header)
            for index, row in enumerate(export_rows(report), start=1):
                sheet.write_row(index, 0, row)
        file.seek(0)
    except BaseException:
        file.close()
        raise

    return StreamingResponse(
        iter(partial(file.read, 64 * 1024), b""),
        media_type=EXCEL_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
        background=BackgroundTask(file.close),
    )
