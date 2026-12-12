from hashlib import pbkdf2_hmac

import jwt
import pytest
from sqlalchemy import select

from app.core.security import BCRYPT_SCHEME, JWT_ALGORITHM, JWT_AUDIENCE, JWT_ISSUER, verify_password
from app.models import AuthSession, User
from app.services.user_service import session_token_hash
from tests.auth_fixtures import ADMIN, MANAGER, REGULAR, SEED_PASSWORD, SETTINGS, auth_header, signed_token
from tests.test_api import assert_error, task_payload


def login(client, login_name, password=SEED_PASSWORD):
    return client.post("/auth/login", json={"login": login_name, "password": password})


def test_registration_bcrypt_and_access_token(client, db):
    password = "длинный-пароль-" * 7
    payload = {"login": "new_member", "display_name": "Новый участник", "password": password}
    for injected in ({"role": "admin"}, {"is_active": False}, {"user_id": 1}):
        assert_error(client.post("/auth/register", json={**payload, **injected}), 400, "validation_error")
    created = client.post("/auth/register", json=payload)
    assert created.status_code == 201
    profile = created.json()
    assert profile["role"] == "user" and profile["is_active"] is True
    assert "password" not in profile and "password_hash" not in profile
    password_hash = db.scalar(select(User.password_hash).where(User.user_id == profile["user_id"]))
    assert password_hash.startswith(BCRYPT_SCHEME)
    assert verify_password(password, password_hash)
    assert not verify_password(password[:-1] + "!", password_hash)
    assert_error(client.post("/auth/register", json=payload), 409, "conflict")

    issued = login(client, payload["login"], password)
    assert issued.status_code == 200
    assert issued.headers["Cache-Control"] == "no-store"
    data = issued.json()
    assert data["expires_in"] == 1800 and data["token_type"] == "bearer"
    claims = jwt.decode(
        data["access_token"], SETTINGS.secret, algorithms=[JWT_ALGORITHM],
        audience=JWT_AUDIENCE, issuer=JWT_ISSUER,
    )
    assert set(claims) == {"sub", "iss", "aud", "iat", "exp", "jti"}
    assert claims["sub"] == str(profile["user_id"])
    assert claims["exp"] - claims["iat"] == 1800
    headers = auth_header(data["access_token"])
    assert client.get("/auth/me", headers=headers).json() == profile
    assert client.get("/projects/", headers=headers).json()["items"] == []
    assert client.post("/auth/logout", headers=headers).status_code == 204
    assert_error(client.get("/auth/me", headers=headers), 401, "unauthorized")


def test_login_errors_match_for_wrong_password_unknown_and_inactive_user(client):
    failures = (
        login(client, "admin", "wrong password"), login(client, "nonexistent"),
        login(client, "pavel"),
    )
    messages = [assert_error(response, 401, "unauthorized")["message"] for response in failures]
    assert messages == ["Incorrect login or password"] * 3
    assert all(response.headers["WWW-Authenticate"] == "Bearer" for response in failures)


@pytest.mark.parametrize("method,path", [
    ("GET", "/auth/me"), ("GET", "/tasks/"), ("POST", "/tasks/"),
    ("GET", "/admin/users"), ("GET", "/projects/"), ("GET", "/reports/dashboard/kpi"),
    ("GET", "/reports/documents/task/1/pdf"),
])
def test_protected_routes_require_a_token(client, method, path):
    assert_error(client.request(method, path, json={} if method == "POST" else None), 401, "unauthorized")


def test_hierarchical_roles_keep_project_visibility(client):
    for headers, role in ((REGULAR, "user"), (MANAGER, "manager"), (ADMIN, "admin")):
        assert client.get("/auth/me", headers=headers).json()["role"] == role
    assert_error(client.get("/reports/dashboard/kpi", headers=REGULAR), 403, "forbidden")
    assert_error(client.get("/admin/users", headers=REGULAR), 403, "forbidden")
    assert_error(client.get("/admin/users", headers=MANAGER), 403, "forbidden")
    assert_error(client.get("/projects/2", headers=MANAGER), 404, "not_found")
    assert_error(client.get("/tasks/7", headers=REGULAR), 404, "not_found")
    assert client.get("/reports/dashboard/kpi", headers=MANAGER).status_code == 200
    assert client.get("/reports/dashboard/kpi", headers=ADMIN).status_code == 200
    assert client.get("/admin/users", headers=ADMIN).status_code == 200
    forged_actor = {**task_payload(), "user_id": 1}
    assert_error(client.post("/tasks/", headers=MANAGER, json=forged_actor), 400, "validation_error")


def test_rejects_expired_wrong_audience_and_unissued_tokens(client, db):
    for invalid in (signed_token(1, expired=True), signed_token(1, audience="another-api")):
        db.add(AuthSession(user_id=1, token_hash=session_token_hash(invalid), expires_at=db.scalar(
            select(AuthSession.expires_at).where(AuthSession.user_id == 1).limit(1)
        )))
        db.flush()
        assert_error(client.get("/auth/me", headers=auth_header(invalid)), 401, "unauthorized")
    assert_error(client.get("/auth/me", headers=auth_header(signed_token(1))), 401, "unauthorized")


def test_old_password_hash_is_upgraded_and_blocking_revokes_sessions(client, db):
    user = db.get(User, 4)
    password = "legacy-password"
    salt = "ae" * 16
    digest = pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()
    user.password_hash = f"pbkdf2_sha256$600000${salt}${digest}"
    db.flush()
    issued = login(client, "ivan", password)
    assert issued.status_code == 200
    assert db.scalar(select(User.password_hash).where(User.user_id == 4)).startswith(BCRYPT_SCHEME)
    headers = auth_header(issued.json()["access_token"])
    payload = {"login": "ivan", "display_name": "Иван Егоров", "role": "manager"}
    assert client.put("/users/4", headers=ADMIN, json=payload).status_code == 200
    assert client.get("/reports/dashboard/kpi", headers=headers).status_code == 200
    assert client.put("/users/4", headers=ADMIN, json={**payload, "is_active": False}).status_code == 200
    assert_error(client.get("/auth/me", headers=headers), 401, "unauthorized")
    assert_error(login(client, "ivan", password), 401, "unauthorized")
    assert client.put("/users/4", headers=ADMIN, json={**payload, "is_active": True}).status_code == 200
    assert_error(client.get("/auth/me", headers=headers), 401, "unauthorized")
