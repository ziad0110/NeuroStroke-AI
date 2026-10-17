from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .contracts import StrictModel
from .db import get_db
from .models import Audit, Membership, Project, User
from .security import authorize, current_user

router = APIRouter(prefix="/api/v1", tags=["Project administration"])
Role = Literal["admin", "ml_engineer", "researcher", "annotator", "reviewer", "viewer"]


def lock_project(db, user, project_id):
    authorize(db, user, project_id, "project.manage")
    if db.bind.dialect.name == "sqlite":
        db.execute(update(Project).where(Project.id == project_id).values(name=Project.name))
    db.scalar(select(Project).where(Project.id == project_id).with_for_update())
    # Recheck after the lock in case a concurrent administrator revoked this actor.
    db.expire_all()
    authorize(db, user, project_id, "project.manage")


class ProjectInput(StrictModel):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=160)


@router.post("/projects", status_code=201)
def create_project(payload: ProjectInput, db: Session = Depends(get_db), user=Depends(current_user)):
    if not db.scalar(
        select(Membership.project_id).where(Membership.user_id == user.id, Membership.role == "admin")
    ):
        raise HTTPException(403, "An existing project administrator must provision new projects")
    project = Project(**payload.model_dump())
    db.add(project)
    db.flush()
    db.add(Membership(project_id=project.id, user_id=user.id, role="admin"))
    db.add(Audit(project_id=project.id, actor_id=user.id, action="project.created", entity_id=project.id))
    db.commit()
    return {"id": project.id, "name": project.name, "code": project.code}


@router.get("/projects/{project_id}/members")
def members(project_id: str, db: Session = Depends(get_db), user=Depends(current_user)):
    authorize(db, user, project_id, "project.manage")
    return [
        {
            "user_id": member.user_id,
            "role": member.role,
            "email": person.email,
            "display_name": person.display_name,
            "is_active": person.is_active,
        }
        for member, person in db.execute(
            select(Membership, User)
            .join(User, User.id == Membership.user_id)
            .where(Membership.project_id == project_id)
            .order_by(User.display_name, User.id)
        ).all()
    ]


class MemberInput(StrictModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^\s@]+@[^\s@]+$")
    role: Role

    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        return value.strip().lower()


@router.post("/projects/{project_id}/members", status_code=201)
def add_member(
    project_id: str, payload: MemberInput, db: Session = Depends(get_db), user=Depends(current_user)
):
    lock_project(db, user, project_id)
    person = db.scalar(select(User).where(User.email == payload.email, User.is_active.is_(True)))
    if not person:
        raise HTTPException(422, "Provision the account locally before granting project membership")
    if db.get(Membership, (project_id, person.id)):
        raise HTTPException(409, "Account is already a member; change its role explicitly")
    db.add(Membership(project_id=project_id, user_id=person.id, role=payload.role))
    db.add(
        Audit(
            project_id=project_id,
            actor_id=user.id,
            action="membership.added",
            entity_id=person.id,
            detail={"role": payload.role},
        )
    )
    db.commit()
    return {"user_id": person.id, "role": payload.role}


class RoleInput(StrictModel):
    role: Role


def mutable_member(db, project_id, user_id, replacement):
    member = db.get(Membership, (project_id, user_id))
    if not member:
        raise HTTPException(404, "Project member not found")
    if member.role == "admin" and replacement != "admin":
        active_admins = db.scalar(
            select(func.count())
            .select_from(Membership)
            .join(User, User.id == Membership.user_id)
            .where(Membership.project_id == project_id, Membership.role == "admin", User.is_active.is_(True))
        )
        if active_admins <= 1:
            raise HTTPException(409, "The last active project administrator cannot be removed or demoted")
    return member


@router.put("/projects/{project_id}/members/{user_id}")
def change_role(
    project_id: str,
    user_id: str,
    payload: RoleInput,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    lock_project(db, user, project_id)
    member = mutable_member(db, project_id, user_id, payload.role)
    before = member.role
    member.role = payload.role
    db.add(
        Audit(
            project_id=project_id,
            actor_id=user.id,
            action="membership.role_changed",
            entity_id=user_id,
            detail={"before": before, "after": payload.role},
        )
    )
    db.commit()
    return {"user_id": user_id, "role": payload.role}


@router.delete("/projects/{project_id}/members/{user_id}")
def remove_member(project_id: str, user_id: str, db: Session = Depends(get_db), user=Depends(current_user)):
    lock_project(db, user, project_id)
    member = mutable_member(db, project_id, user_id, None)
    db.delete(member)
    db.add(Audit(project_id=project_id, actor_id=user.id, action="membership.removed", entity_id=user_id))
    db.commit()
    return {"removed": True, "authorization_rechecked_on_every_request": True}
