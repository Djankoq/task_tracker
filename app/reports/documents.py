import logging
import os
from datetime import UTC
from functools import lru_cache
from html import escape
from io import BytesIO
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy.orm import Session, joinedload
from xhtml2pdf import pisa
from xhtml2pdf.config.resources import ResourceAccessPolicy

from app.exceptions import ServiceUnavailableError
from app.models import Project, ProjectMember, Task, User
from app.reports.metrics import PRIORITY_LABELS
from app.services.task_workflow import get_task


logger = logging.getLogger(__name__)
templates = Environment(
    loader=FileSystemLoader(Path(__file__).with_name("templates")),
    autoescape=select_autoescape(["html"]),
)
STATUS_LABELS = {
    "todo": "К выполнению",
    "in_progress": "В работе",
    "in_review": "На проверке",
    "done": "Выполнена",
}


@lru_cache(maxsize=1)
def pdf_font() -> Path:
    configured = os.getenv("REPORTS_PDF_FONT")
    candidates = [Path(configured)] if configured else [
        Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            font = candidate.resolve()
            pdfmetrics.registerFont(TTFont("TaskReport", str(font)))
            return font
    raise FileNotFoundError("Set REPORTS_PDF_FONT to a TrueType font with Cyrillic support")


def render_task_card(heading: str, title: str, details: dict[str, str], description: str) -> bytes:
    font = pdf_font()
    html = templates.get_template("task_card.html").render(
        heading=heading, title=title, details=details, description=description,
    )

    def resolve_file(uri: str, _: str) -> str:
        if uri != "task-report.ttf":
            raise ValueError("Unknown PDF template resource")
        return str(font)

    with BytesIO() as output:
        result = pisa.CreatePDF(
            html, dest=output, link_callback=resolve_file, encoding="utf-8",
            context_meta={"title": heading},
            resource_policy=ResourceAccessPolicy(base_dir=font.parent, allow_remote=False),
        )
        if result.err:
            raise RuntimeError("PDF renderer reported errors")
        return output.getvalue()


def render_plain_card(heading: str, title: str, details: dict[str, str], description: str) -> bytes:
    pdf_font()
    body = ParagraphStyle("body", fontName="TaskReport", fontSize=11, leading=16)
    headline = ParagraphStyle("heading", parent=body, fontSize=18, leading=23, spaceAfter=14)
    story = [
        Paragraph(escape(heading), headline),
        Paragraph(escape(title), body),
        Spacer(1, 12),
    ]
    story.extend(Paragraph(escape(f"{label} — {value}"), body) for label, value in details.items())
    story.extend([Spacer(1, 12), Paragraph("Описание", body)])
    story.extend(Paragraph(escape(line), body) if line else Spacer(1, 8) for line in description.splitlines())
    with BytesIO() as output:
        SimpleDocTemplate(output, pagesize=A4, title=heading).build(story)
        return output.getvalue()


class DocumentService:
    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user

    def generate_task_pdf(self, task_id: int) -> bytes:
        task = get_task(
            task_id, self.db, self.user,
            joinedload(Task.project).load_only(Project.name),
            joinedload(Task.assignee_membership).joinedload(ProjectMember.user).load_only(User.display_name),
        )
        heading = f"Карточка задачи № {task.task_id}"
        details = {
            "Проект": task.project.name,
            "Исполнитель": task.assignee_membership.user.display_name,
            "Срок": task.due_at.astimezone(UTC).strftime("%d.%m.%Y %H:%M UTC"),
            "Приоритет": PRIORITY_LABELS[task.priority],
            "Статус": STATUS_LABELS[task.status],
        }
        try:
            return render_task_card(heading, task.title, details, task.description)
        except Exception:
            logger.exception("HTML rendering failed for task %s. Using the plain PDF layout.", task_id)
            try:
                return render_plain_card(heading, task.title, details, task.description)
            except Exception:
                logger.exception("Plain PDF rendering failed for task %s", task_id)
                raise ServiceUnavailableError("Could not generate task PDF") from None
