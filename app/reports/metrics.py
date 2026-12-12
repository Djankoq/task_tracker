from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.exceptions import ValidationError
from app.models import Task, User
from app.schemas.task import TaskPriority
from app.services.crud import visible_projects


Period = Literal["week", "month", "year"]
PERIOD_DAYS = {"week": 7, "month": 30, "year": 365}
PRIORITY_LABELS = {"low": "Низкий", "medium": "Средний", "high": "Высокий"}


class TaskCounts(BaseModel):
    total_tasks: int = 0
    completed_tasks: int = 0
    overdue_tasks: int = 0


class KPI(TaskCounts):
    in_progress_tasks: int
    date_from: date
    date_to: date


class DeadlinePoint(TaskCounts):
    day: date


class PriorityCounts(TaskCounts):
    priority: TaskPriority


def deadline_window(period: Period) -> tuple[date, date]:
    today = datetime.now(UTC).date()
    return today - timedelta(days=PERIOD_DAYS[period] - 1), today


def count_tasks(user: User, date_from: date, date_to: date, *dimensions):
    if date_from > date_to:
        raise ValidationError("date_from must be on or before date_to")
    statement = select(
        *dimensions,
        func.count().label("total_tasks"),
        func.count().filter(Task.status == "done").label("completed_tasks"),
        func.count().filter(Task.status != "done", Task.due_at < func.now()).label("overdue_tasks"),
    ).where(Task.due_at >= datetime.combine(date_from, time.min, UTC))
    if date_to < date.max:
        end = datetime.combine(date_to + timedelta(days=1), time.min, UTC)
        statement = statement.where(Task.due_at < end)
    if not user.is_admin:
        statement = statement.where(Task.project_id.in_(visible_projects(user)))
    return statement.group_by(*dimensions)


class DashboardService:
    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user

    def get_kpi_summary(self, period: Period) -> KPI:
        start, end = deadline_window(period)
        statement = count_tasks(self.user, start, end).add_columns(
            func.count().filter(Task.status == "in_progress").label("in_progress_tasks"),
        )
        row = self.db.execute(statement).mappings().one()
        return KPI(date_from=start, date_to=end, **row)

    def get_deadline_chart_data(self, period: Period) -> list[DeadlinePoint]:
        start, end = deadline_window(period)
        day = cast(func.timezone("UTC", Task.due_at), Date).label("day")
        statement = count_tasks(self.user, start, end, day)
        points = {row.day: DeadlinePoint(**row) for row in self.db.execute(statement).mappings()}
        days = (start + timedelta(days=offset) for offset in range(PERIOD_DAYS[period]))
        return [points.get(day, DeadlinePoint(day=day)) for day in days]
