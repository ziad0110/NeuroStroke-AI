from uuid import uuid4

from app.db import SessionLocal
from app.models import Membership, Project, User
from app.security import passwords, token


def test_login_rate_limit_and_request_trace(client):
    for _ in range(10):
        response = client.post(
            "/api/v1/auth/login", json={"email": "missing@test.invalid", "password": "not-a-password"}
        )
        assert response.status_code == 401
    response = client.post(
        "/api/v1/auth/login", json={"email": "missing@test.invalid", "password": "not-a-password"}
    )
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60" and response.headers["X-Request-ID"]


def provision(project_id=None, role="researcher", password=None):
    with SessionLocal() as db:
        user = User(
            email=uuid4().hex + "@test.invalid",
            display_name="Operations test",
            password_hash=passwords.hash(password) if password else None,
        )
        db.add(user)
        db.flush()
        if not project_id:
            project = Project(code="OPS-" + uuid4().hex[:8], name="Operations project")
            db.add(project)
            db.flush()
            project_id = project.id
        db.add(Membership(project_id=project_id, user_id=user.id, role=role))
        db.commit()
        return user.id, user.email, project_id


def test_admin_membership_guards_and_immediate_revocation(client):
    ident, _, project = provision(role="admin")
    other, email, _ = provision()
    client.headers["Authorization"] = "Bearer " + token(ident)
    assert client.delete(f"/api/v1/projects/{project}/members/{ident}").status_code == 409
    assert (
        client.put(f"/api/v1/projects/{project}/members/{ident}", json={"role": "viewer"}).status_code == 409
    )
    target = f"/api/v1/projects/{project}/members"
    assert client.post(target, json={"email": email, "role": "reviewer"}).status_code == 201
    assert client.post(target, json={"email": email, "role": "reviewer"}).status_code == 409
    assert client.put(f"{target}/{other}", json={"role": "admin"}).status_code == 200
    created = client.post(
        "/api/v1/projects", json={"name": "New research workspace", "code": "NEW-" + uuid4().hex[:8]}
    )
    assert created.status_code == 201
    assert client.get(f"/api/v1/projects/{created.json()['id']}/members").json()[0]["role"] == "admin"
    assert client.put(f"{target}/{ident}", json={"role": "viewer"}).status_code == 200
    assert client.get(target).status_code == 403
    client.headers["Authorization"] = "Bearer " + token(other)
    assert client.delete(f"{target}/{ident}").status_code == 200
    client.headers["Authorization"] = "Bearer " + token(ident)
    assert client.get(target).status_code == 404
    # Membership in the newly created project is independent of the revoked parent membership.
    assert client.get(f"/api/v1/projects/{created.json()['id']}/members").status_code == 200


def test_password_change_and_session_revocation_invalidate_old_access(signed):
    studies = signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
    study = next(item for item in studies if item["is_demo"])
    ident, email, _ = provision(project_id=study["project_id"], password="Initial-test-password-123")
    signed.cookies.clear()
    old_token = token(ident)
    signed.headers["Authorization"] = "Bearer " + old_token
    manifest = signed.get(f"/api/v1/studies/{study['id']}/viewer-manifest").json()
    signed_url = manifest["volumes"][0]["url"]
    assert signed.get(signed_url).status_code == 200
    assert (
        signed.put(
            "/api/v1/auth/password",
            json={"current_password": "wrong", "new_password": "Updated-test-password-456"},
        ).status_code
        == 403
    )
    assert signed.get("/api/v1/me").status_code == 200
    changed = signed.put(
        "/api/v1/auth/password",
        json={"current_password": "Initial-test-password-123", "new_password": "Updated-test-password-456"},
    )
    assert changed.status_code == 200
    assert signed.get("/api/v1/me").status_code == 401
    assert signed.get(signed_url).status_code == 401
    del signed.headers["Authorization"]
    assert (
        signed.post(
            "/api/v1/auth/login", json={"email": email, "password": "Initial-test-password-123"}
        ).status_code
        == 401
    )
    assert (
        signed.post(
            "/api/v1/auth/login", json={"email": email, "password": "Updated-test-password-456"}
        ).status_code
        == 200
    )
    assert signed.post("/api/v1/auth/revoke-sessions").status_code == 200
    assert signed.get("/api/v1/me").status_code == 401
