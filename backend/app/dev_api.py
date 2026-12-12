"""Local development endpoints. Only active when emails are captured locally."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from . import mail
from .db import from_db_time
from .deps import get_db, get_settings
from .settings import Settings

router = APIRouter(prefix="/api/dev", tags=["dev"])


class CapturedEmail(BaseModel):
    id: str
    to: str
    subject: str
    body: str
    link: str | None
    sent_at: datetime


@router.get("/outbox", response_model=list[CapturedEmail])
def outbox(
    db: Annotated[sqlite3.Connection, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[CapturedEmail]:
    """The newest captured emails, so a demo fan can open their verification link."""
    if settings.email_backend != "capture":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Email capture is off.")
    return [
        CapturedEmail(
            id=row["message_id"], to=row["to_address"], subject=row["subject"], body=row["body"],
            link=row["link"], sent_at=from_db_time(row["created_at"]),
        )
        for row in mail.captured(db)
    ]
