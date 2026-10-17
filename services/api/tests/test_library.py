from uuid import uuid4

from app.db import SessionLocal
from app.models import Study


def test_paginated_search_and_overview_include_more_than_200_studies(signed):
    project = signed.get("/api/v1/me").json()["projects"][0]["id"]
    prefix = "LIB-" + uuid4().hex[:8]
    with SessionLocal() as db:
        db.add_all(
            Study(project_id=project, study_code=f"{prefix}-{index:03}", subject_code="LIBRARY-FIXTURE")
            for index in range(205)
        )
        db.add(
            Study(
                project_id=project,
                study_code=prefix + "-ARCHIVED",
                subject_code="LIBRARY-FIXTURE",
                archived=True,
            )
        )
        db.commit()
    query = {"project_id": project, "q": prefix, "limit": 200}
    first = signed.get("/api/v1/study-library", params=query).json()
    second = signed.get("/api/v1/study-library", params={**query, "offset": 200}).json()
    assert first["total"] == 205 and len(first["items"]) == 200 and len(second["items"]) == 5
    assert not {s["id"] for s in first["items"]} & {s["id"] for s in second["items"]}
    assert signed.get("/api/v1/study-library", params={**query, "has_images": True}).json()["total"] == 0
    assert signed.get("/api/v1/study-library", params={**query, "q": prefix + "%"}).json()["total"] == 0
    assert signed.get("/api/v1/overview", params={"project_id": project}).json()["study_count"] >= 205
    assert signed.get("/api/v1/study-library", params={"project_id": "outside-project"}).status_code == 404
