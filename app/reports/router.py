from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import StreamingResponse

from app.dependencies import CurrentUser, Database, Manager, PathId
from app.reports.analytics import AnalyticsService
from app.reports.documents import DocumentService
from app.reports.exports import CSV_TYPE, EXCEL_TYPE, csv_chunks, excel_response
from app.reports.metrics import DashboardService, DeadlinePoint, KPI, Period, PriorityCounts
from app.schemas.common import ErrorResponse
from app.services.crud import CRUD_ERRORS


router = APIRouter(prefix="/reports", tags=["reports"], responses={code: CRUD_ERRORS[code] for code in (400, 401, 403)})
PeriodQuery = Annotated[Period, Query(description="Последние 7, 30 или 365 дней, включая сегодня (UTC)")]
ANALYTICS_PATH = "/analytics/tasks-by-priority"
PDF_TYPE = "application/pdf"
ATTACHMENT_HEADERS = {"Cache-Control": "no-store"}


@router.get("/dashboard/kpi")
def kpi(db: Database, user: Manager, period: PeriodQuery = "month") -> KPI:
    return DashboardService(db, user).get_kpi_summary(period)


@router.get("/dashboard/deadlines-chart")
def deadlines_chart(db: Database, user: Manager, period: PeriodQuery = "week") -> list[DeadlinePoint]:
    return DashboardService(db, user).get_deadline_chart_data(period)


def priority_report(
    db: Database,
    user: Manager,
    date_from: Annotated[date, Query(description="Первая дата срока, включительно (UTC)")],
    date_to: Annotated[date, Query(description="Последняя дата срока, включительно (UTC)")],
) -> list[PriorityCounts]:
    return AnalyticsService(db, user).tasks_by_priority(date_from, date_to)


PriorityReport = Annotated[list[PriorityCounts], Depends(priority_report)]


@router.get(ANALYTICS_PATH)
def tasks_by_priority(report: PriorityReport) -> list[PriorityCounts]:
    return report


def binary_content(media_type: str) -> dict:
    return {200: {"content": {media_type: {"schema": {"type": "string", "format": "binary"}}}}}


@router.get(ANALYTICS_PATH + "/csv", response_class=StreamingResponse, responses=binary_content(CSV_TYPE))
def tasks_by_priority_csv(report: PriorityReport) -> StreamingResponse:
    return StreamingResponse(
        csv_chunks(report),
        media_type=CSV_TYPE,
        headers={**ATTACHMENT_HEADERS, "Content-Disposition": 'attachment; filename="tasks-by-priority.csv"'},
    )


@router.get(ANALYTICS_PATH + "/excel", response_class=StreamingResponse, responses=binary_content(EXCEL_TYPE))
def tasks_by_priority_excel(report: PriorityReport) -> StreamingResponse:
    return excel_response(report, "tasks-by-priority.xlsx")


@router.get(
    "/documents/task/{task_id}/pdf",
    response_class=Response,
    responses={**binary_content(PDF_TYPE), 404: CRUD_ERRORS[404], 503: {"model": ErrorResponse}},
)
def task_card_pdf(task_id: PathId, db: Database, user: CurrentUser) -> Response:
    pdf = DocumentService(db, user).generate_task_pdf(task_id)
    return Response(
        pdf, media_type=PDF_TYPE,
        headers={**ATTACHMENT_HEADERS, "Content-Disposition": f'attachment; filename="task-{task_id}.pdf"'},
    )
