import hashlib
import json
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .contracts import StrictModel
from .db import get_db
from .models import Study, now
from .reporting import TEMPLATE_VERSION, make_pdf
from .research_core import event, owned, utc_time
from .research_models import Evaluation, ResearchReport
from .routes_science import serialize_evaluation
from .security import current_user, membership
from .storage import storage

router = APIRouter(prefix="/api/v1", tags=["Research reports"])


class ReportInput(StrictModel):
    study_id: str
    language: Literal["en", "ar"]
    prediction_id: str | None = None
    mask_asset_id: str | None = None
    evaluation_ids: list[str] = Field(default_factory=list, max_length=10)


def summary(row):
    return {
        "id": row.id,
        "study_id": row.study_id,
        "language": row.language,
        "sha256": row.sha256,
        "template_version": row.template_version,
        "created_at": utc_time(row.created_at),
        "study_code": row.record["study"]["study_code"],
    }


@router.post("/reports", status_code=201)
def create_report(payload: ReportInput, db: Session = Depends(get_db), user=Depends(current_user)):
    study = owned(db, user, Study, payload.study_id, "report.write")
    from .main import manifest

    current = manifest(
        study.id, prediction_id=payload.prediction_id, mask_asset_id=payload.mask_asset_id, user=user, db=db
    )
    evaluations = []
    for ident in dict.fromkeys(payload.evaluation_ids):
        row = owned(db, user, Evaluation, ident)
        if row.study_id != study.id:
            raise HTTPException(422, "Report evaluations must belong to this study")
        if payload.prediction_id and row.prediction_id != payload.prediction_id:
            raise HTTPException(422, "Report evaluations must match the selected prediction")
        evaluations.append(serialize_evaluation(row))
    ident = str(uuid4())
    # Construct an allowlisted record; short-lived download tokens and storage keys are excluded.
    record = {
        "schema_version": "research-report-v1",
        "report_id": ident,
        "issued_at": now().isoformat(),
        "research_use_only": True,
        "study": current["study"],
        "geometry": [
            {"sequence": volume["sequence"], "geometry": volume["geometry"]} for volume in current["volumes"]
        ],
        "mask_asset_id": current["mask"]["id"] if current["mask"] else None,
        "mask_source": current["mask"]["source"] if current["mask"] else None,
        "measurement": current["measurement"],
        "annotation_version": current["annotation_version"],
        "selected_prediction": current["prediction"],
        "trustmap": {k: v for k, v in current["trustmap"].items() if k != "uncertainty_url"}
        if current.get("trustmap")
        else None,
        "evaluations": evaluations,
        "warnings": current["warnings"],
    }
    record = json.loads(json.dumps(record, default=lambda value: value.isoformat(), allow_nan=False))
    content = make_pdf(record, payload.language)
    key = f"{study.project_id}/{study.id}/reports/{ident}.pdf"
    try:
        storage.put(key, content)
        report = ResearchReport(
            id=ident,
            project_id=study.project_id,
            study_id=study.id,
            language=payload.language,
            storage_key=key,
            sha256=hashlib.sha256(content).hexdigest(),
            record=record,
            template_version=TEMPLATE_VERSION,
            created_by=user.id,
        )
        db.add(report)
        event(
            db,
            user,
            study,
            "report.created",
            {"report_id": ident, "language": payload.language, "sha256": report.sha256},
        )
        db.commit()
        return summary(report)
    except Exception:
        db.rollback()
        storage.delete(key)
        raise


@router.get("/reports")
def reports(
    project_id: str,
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    membership(db, user, project_id)
    return [
        summary(row)
        for row in db.scalars(
            select(ResearchReport)
            .where(ResearchReport.project_id == project_id)
            .order_by(ResearchReport.created_at.desc())
            .offset(offset)
            .limit(50)
        ).all()
    ]


@router.get("/reports/{ident}")
def report_detail(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    row = owned(db, user, ResearchReport, ident)
    return {**summary(row), "record": row.record}


@router.get("/reports/{ident}/content")
def report_content(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    row = owned(db, user, ResearchReport, ident)
    content = storage.get(row.storage_key)
    if hashlib.sha256(content).hexdigest() != row.sha256:
        raise HTTPException(409, "Stored report checksum mismatch")
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="research-report-{ident}.pdf"'},
    )
