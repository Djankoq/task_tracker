import logging
import os
from datetime import date
from functools import lru_cache
from hashlib import sha256

from pydantic import TypeAdapter, ValidationError
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry
from sqlalchemy.orm import Session

from app.models import Task, User
from app.reports.metrics import PRIORITY_LABELS, PriorityCounts, count_tasks


logger = logging.getLogger(__name__)
report_type = TypeAdapter(list[PriorityCounts])
CACHE_TTL_SECONDS = 60


@lru_cache(maxsize=1)
def connect_cache(url: str) -> Redis:
    return Redis.from_url(
        url, socket_connect_timeout=0.25, socket_timeout=0.25, retry=Retry(NoBackoff(), 0),
    )


class AnalyticsService:
    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user

    def tasks_by_priority(self, date_from: date, date_to: date) -> list[PriorityCounts]:
        statement = count_tasks(self.user, date_from, date_to, Task.priority)
        cache_url = os.getenv("REPORTS_REDIS_URL")
        cache = None
        # Project membership takes effect immediately. Only global administrator aggregates are cached.
        if self.user.is_admin and cache_url:
            bind = self.db.get_bind()
            engine = bind.engine
            database = sha256(engine.url.render_as_string(hide_password=True).encode()).hexdigest()
            key = f"task-tracker:reports:priority:v1:{database}:{date_from}:{date_to}"
            try:
                cache = connect_cache(cache_url)
                cached = cache.get(key)
                if cached is not None:
                    return report_type.validate_json(cached)
            except (RedisError, ValueError, ValidationError) as error:
                logger.warning("Could not read reports cache (%s)", type(error).__name__)
                cache = None

        rows = {row.priority: PriorityCounts(**row) for row in self.db.execute(statement).mappings()}
        report = [rows.get(priority, PriorityCounts(priority=priority)) for priority in PRIORITY_LABELS]
        if cache is not None:
            try:
                cache.setex(key, CACHE_TTL_SECONDS, report_type.dump_json(report))
            except RedisError as error:
                logger.warning("Could not write reports cache (%s)", type(error).__name__)
        return report
