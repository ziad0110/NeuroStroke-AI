from datetime import timedelta

from sqlalchemy import update

from .config import settings
from .models import Asset, now
from .research_core import utc_time


def expires_at(asset):
    return utc_time(asset.created_at) + timedelta(minutes=settings().upload_ttl_minutes)


def expire_uploads(db):
    deadline = now() - timedelta(minutes=settings().upload_ttl_minutes)
    stale_validation = deadline - timedelta(seconds=settings().validation_timeout_seconds + 60)
    db.execute(
        update(Asset)
        .where(Asset.purpose == "raw_image", Asset.status == "pending", Asset.created_at < deadline)
        .values(status="expired")
        .execution_options(synchronize_session="fetch")
    )
    db.execute(
        update(Asset)
        .where(
            Asset.purpose == "raw_image", Asset.status == "validating", Asset.created_at < stale_validation
        )
        .values(status="expired")
        .execution_options(synchronize_session="fetch")
    )
    db.commit()


def status(db, asset):
    if asset.status == "pending" and expires_at(asset) <= now():
        db.execute(
            update(Asset).where(Asset.id == asset.id, Asset.status == "pending").values(status="expired")
        )
        db.commit()
        db.refresh(asset)
    return {
        "upload_id": asset.id,
        "study_id": asset.study_id,
        "sequence": asset.sequence,
        "status": asset.status,
        "expires_at": expires_at(asset),
        "asset_id": asset.id if asset.status == "validated" else None,
    }
