import hashlib

from app.db import SessionLocal
from app.models import Membership, User
from app.security import token


def test_private_bilingual_pdf_history_and_integrity(signed):
    study = next(
        s
        for s in signed.get("/api/v1/study-library", params={"q": "SYN-001"}).json()["items"]
        if s["is_demo"]
    )
    for language in ("en", "ar"):
        created = signed.post("/api/v1/reports", json={"study_id": study["id"], "language": language})
        assert created.status_code == 201, created.text
        row = created.json()
        assert row["language"] == language and row["template_version"] == "research-evidence-v1"
        detail = signed.get(f"/api/v1/reports/{row['id']}")
        assert "access=" not in detail.text and "storage_key" not in detail.text
        record = detail.json()["record"]
        assert record["selected_prediction"] is None and record["study"]["is_demo"]
        assert record["measurement"]["source"] == "synthetic_reference"
        content = signed.get(f"/api/v1/reports/{row['id']}/content")
        assert content.status_code == 200 and content.content.startswith(b"%PDF-")
        assert content.headers["content-type"] == "application/pdf"
        assert hashlib.sha256(content.content).hexdigest() == row["sha256"]
    history = signed.get("/api/v1/reports", params={"project_id": study["project_id"]})
    assert len(history.json()) >= 2
    with SessionLocal() as db:
        outsider = User(email="report-outsider@test.invalid", display_name="Outside project")
        db.add(outsider)
        db.commit()
        ident = outsider.id
    signed.cookies.clear()
    signed.headers["Authorization"] = "Bearer " + token(ident)
    assert signed.get(f"/api/v1/reports/{row['id']}/content").status_code == 404
    with SessionLocal() as db:
        db.add(Membership(project_id=study["project_id"], user_id=ident, role="viewer"))
        db.commit()
    assert signed.post("/api/v1/reports", json={"study_id": study["id"], "language": "en"}).status_code == 403
    assert signed.get(f"/api/v1/reports/{row['id']}/content").status_code == 200
