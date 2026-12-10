"""Patient Companion REST API routes (consumed by both the /patient web portal and the Flutter mobile app)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .contracts import StrictModel
from .db import get_db
from .models import Asset, Membership, Series, Study
from .neuro_symbolic import interpret_lesion_evidence
from .patient_portal import build_safe_wellness_guidance, evaluate_befast, summarize_study_for_patient
from .research_core import measurement_for, utc_time
from .research_models import ResearchReport
from .security import current_user

router = APIRouter(prefix="/api/v1/patient", tags=["Patient Companion"])
MASK_PURPOSES = {"mask", "annotation_mask", "prediction_mask"}


class BeFastInput(StrictModel):
    balance_loss: bool = False
    eye_vision_change: bool = False
    face_drooping: bool = False
    arm_weakness: bool = False
    speech_difficulty: bool = False
    onset_time_note: str = Field(default="", max_length=160)


class WellnessProfileInput(StrictModel):
    has_dysphagia: bool = False
    takes_warfarin: bool = False
    has_balance_impairment: bool = False
    has_diabetes: bool = False
    has_hypertension: bool = True
    mobility_level: Literal["seated_only", "walking_with_care", "independent"] = "walking_with_care"


@router.post("/befast")
def patient_befast_check(payload: BeFastInput):
    """Public/patient acute BE-FAST symptom screen (stateless, requires no login in emergencies)."""
    return evaluate_befast(payload.model_dump())


@router.post("/guidance")
def patient_wellness_guidance(payload: WellnessProfileInput):
    """Safety-gated general AHA/ASA nutrition & gentle rehabilitation exercise guidance."""
    return build_safe_wellness_guidance(payload.model_dump())


@router.get("/overview")
def patient_overview(db: Session = Depends(get_db), user=Depends(current_user)):
    """Return simplified patient-readable summaries of accessible studies and saved Arabic/English PDF reports."""
    project_ids = select(Membership.project_id).where(Membership.user_id == user.id)
    studies = db.scalars(
        select(Study)
        .where(Study.project_id.in_(project_ids), Study.archived.is_(False))
        .order_by(Study.created_at.desc())
        .limit(20)
    ).all()

    summaries = []
    for st in studies:
        seqs = [s.sequence_type for s in db.scalars(select(Series).where(Series.study_id == st.id)).all()]
        mask = db.scalar(
            select(Asset)
            .where(Asset.study_id == st.id, Asset.purpose.in_(MASK_PURPOSES), Asset.status == "validated")
            .order_by(Asset.created_at.desc())
        )
        measured = measurement_for(db, mask) if mask else None
        neuro = interpret_lesion_evidence(measured, is_demo=st.is_demo)
        study_dict = {
            "id": st.id,
            "study_code": st.study_code,
            "subject_code": st.subject_code,
            "is_demo": st.is_demo,
            "created_at": utc_time(st.created_at),
            "sequences": seqs,
        }
        summaries.append(summarize_study_for_patient(study_dict, measured, neuro))

    reports = db.scalars(
        select(ResearchReport)
        .where(ResearchReport.project_id.in_(project_ids))
        .order_by(ResearchReport.created_at.desc())
        .limit(20)
    ).all()
    report_items = [
        {
            "id": rep.id,
            "study_id": rep.study_id,
            "language": rep.language,
            "created_at": utc_time(rep.created_at),
            "download_path": f"/api/v1/reports/{rep.id}/pdf",
        }
        for rep in reports
    ]

    return {
        "user_display_name": user.display_name,
        "studies": summaries,
        "reports": report_items,
        "default_guidance": build_safe_wellness_guidance({}),
        "research_use_only": True,
    }
