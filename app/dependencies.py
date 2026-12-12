from typing import Annotated

from fastapi import Path, Query

from app.core.dependencies import Administrator, CurrentUser, Database, Manager
from app.schemas.common import MAX_BIGINT
from app.schemas.pagination import ProjectPagination, TaskPagination, UserPagination


PathId = Annotated[int, Path(gt=0, le=MAX_BIGINT)]
UserPage = Annotated[UserPagination, Query()]
ProjectPage = Annotated[ProjectPagination, Query()]
TaskPage = Annotated[TaskPagination, Query()]
