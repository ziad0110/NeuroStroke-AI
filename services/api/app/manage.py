"""Local account/project provisioning; no credentials in arguments or source."""

import argparse
import getpass
from sqlalchemy import select
from .db import SessionLocal
from .models import User, Project, Membership
from .security import passwords


def main():
    parser = argparse.ArgumentParser(description="Provision a research user into a project")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--project", required=True, help="Project code (creates it if absent)")
    parser.add_argument(
        "--role",
        choices=["admin", "ml_engineer", "researcher", "annotator", "reviewer", "viewer"],
        default="researcher",
    )
    args = parser.parse_args()
    password = getpass.getpass("New password (minimum 12 characters): ")
    if len(password) < 12:
        parser.error("Password must contain at least 12 characters")
    if password != getpass.getpass("Confirm password: "):
        parser.error("Passwords do not match")
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == args.email.lower())):
            parser.error(
                "User already exists; membership changes require an explicit administrative workflow"
            )
        project = db.scalar(select(Project).where(Project.code == args.project))
        if not project:
            project = Project(code=args.project, name=args.project)
            db.add(project)
            db.flush()
        user = User(email=args.email.lower(), display_name=args.name, password_hash=passwords.hash(password))
        db.add(user)
        db.flush()
        db.add(Membership(project_id=project.id, user_id=user.id, role=args.role))
        db.commit()
    print("Research account provisioned. Password is stored as an Argon2 hash.")


if __name__ == "__main__":
    main()
