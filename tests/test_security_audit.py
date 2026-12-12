from sqlalchemy import event

from app.models import ProjectMember
from tests.auth_fixtures import ADMIN, EXECUTOR, MANAGER, auth_header
from tests.test_api import task_payload


def register_member(client, db, login, project_id):
    password = "DisposableAuditPassword!"
    profile = client.post(
        "/auth/register", json={"login": login, "display_name": login, "password": password},
    )
    assert profile.status_code == 201
    user_id = profile.json()["user_id"]
    db.add(ProjectMember(project_id=project_id, user_id=user_id, role="executor"))
    db.flush()
    token = client.post("/auth/login", json={"login": login, "password": password}).json()["access_token"]
    return user_id, auth_header(token)


def test_two_members_can_read_only_respective_project_objects(client, db):
    first_id, first = register_member(client, db, "audit_member_a", 1)
    second_id, second = register_member(client, db, "audit_member_b", 2)
    first_task = client.post("/tasks/", headers=MANAGER, json=task_payload(project_id=1, assignee_id=first_id))
    second_task = client.post("/tasks/", headers=EXECUTOR, json=task_payload(project_id=2, assignee_id=second_id))
    assert first_task.status_code == second_task.status_code == 201
    identities = [
        (1, first_id, first, first_task.json()["task_id"]),
        (2, second_id, second, second_task.json()["task_id"]),
    ]
    for own, other in (identities, identities[::-1]):
        project_id, user_id, headers, task_id = own
        foreign_project, foreign_user, _, foreign_task = other
        assert client.get("/auth/me", headers=headers).json()["user_id"] == user_id
        assert client.get(f"/projects/{project_id}", headers=headers).status_code == 200
        assert client.get(f"/projects/{project_id}/members", headers=headers).status_code == 200
        assert client.get(f"/tasks/{task_id}", headers=headers).status_code == 200
        assert client.get(f"/reports/documents/task/{task_id}/pdf", headers=headers).status_code == 200
        assert client.get("/tasks/", headers=headers, params={"project_id": foreign_project}).json()["total"] == 0
        assert client.get("/projects/", headers=headers, params={"member_id": foreign_user}).json()["total"] == 0
        for path in (
            f"/projects/{foreign_project}", f"/projects/{foreign_project}/members",
            f"/tasks/{foreign_task}", f"/reports/documents/task/{foreign_task}/pdf",
        ):
            assert client.get(path, headers=headers).status_code == 404
        for method in ("GET", "PUT", "DELETE"):
            response = client.request(
                method, f"/users/{foreign_user}", headers=headers,
                json={"login": "member", "display_name": "Member"} if method == "PUT" else None,
            )
            assert response.status_code == 403
        for method, suffix, payload in (
            ("PATCH", "", {"title": "Outside project"}),
            ("PUT", "", {"title": "Outside project", "description": "Test", "assignee_id": foreign_user,
                         "priority": "low", "due_at": "2030-01-01T12:00:00Z", "status": "todo"}),
            ("DELETE", "", None),
            ("POST", "/transitions", {"action": "submit_review"}),
        ):
            assert client.request(method, f"/tasks/{foreign_task}{suffix}", headers=headers, json=payload).status_code == 404
        inaccessible = client.post("/tasks/", headers=headers, json=task_payload(project_id=foreign_project))
        absent = client.post("/tasks/", headers=headers, json=task_payload(project_id=999999))
        assert inaccessible.status_code == absent.status_code == 404
        assert inaccessible.json() == absent.json()
        assert client.get("/reports/dashboard/kpi", headers=headers).status_code == 403


def test_search_binds_text_and_checks_typed_filters(client, db):
    marker = "Audit ' sample %_/"
    created = client.post("/tasks/", headers=MANAGER, json=task_payload(title=marker))
    assert created.status_code == 201
    statements = []
    connection = db.get_bind()

    def capture(_, __, statement, parameters, ___, ____):
        if "ILIKE" in statement:
            statements.append((statement, parameters))

    event.listen(connection, "before_cursor_execute", capture)
    try:
        response = client.get("/tasks/", headers=MANAGER, params={"search": marker, "project_id": 1})
    finally:
        event.remove(connection, "before_cursor_execute", capture)
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["title"] == marker
    assert statements
    assert all(marker not in statement and "Audit '" in str(values) for statement, values in statements)
    for field in ("project_id", "sort_by", "sort_order", "per_page"):
        assert client.get("/tasks/", headers=MANAGER, params={field: marker}).status_code == 400


def test_members_are_paginated(client):
    first = client.get("/projects/1/members?per_page=1", headers=ADMIN).json()
    second = client.get("/projects/1/members?per_page=1&page=2", headers=ADMIN).json()
    assert first["total"] == second["total"] == 4
    assert first["total_pages"] == 4
    assert [first["items"][0]["user_id"], second["items"][0]["user_id"]] == [2, 3]
    assert client.get("/projects/1/members?per_page=101", headers=ADMIN).status_code == 400


def test_pdf_reads_task_project_and_assignee_in_one_select(client, db):
    statements = []
    connection = db.get_bind()

    def capture(_, __, statement, ___, ____, _____):
        if statement.lstrip().startswith("SELECT"):
            statements.append(statement)

    event.listen(connection, "before_cursor_execute", capture)
    try:
        response = client.get("/reports/documents/task/1/pdf", headers=ADMIN)
    finally:
        event.remove(connection, "before_cursor_execute", capture)
    assert response.status_code == 200
    assert len(statements) == 2  # Authenticate the session, then read the document.
    assert all(table in statements[-1] for table in ("tasks", "projects", "project_members", "users"))
