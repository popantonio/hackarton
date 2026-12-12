"""Organizer endpoints for campaign drafts."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from ..deps import get_db, get_now, get_workspace_id
from .contract import CampaignView, DraftRequest
from .lifecycle import LifecycleError
from .store import CampaignStore, NotFoundError

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])


def get_store(
    db: Annotated[sqlite3.Connection, Depends(get_db)],
    workspace_id: Annotated[str, Depends(get_workspace_id)],
) -> CampaignStore:
    return CampaignStore(db, workspace_id=workspace_id)


Store = Annotated[CampaignStore, Depends(get_store)]
Now = Annotated[datetime, Depends(get_now)]


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Campaign not found.")


@router.post("", status_code=status.HTTP_201_CREATED, response_model=CampaignView)
def create_draft(request: DraftRequest, store: Store, now: Now) -> CampaignView:
    """Approve a completed scenario as a private campaign draft."""
    try:
        draft = store.create_draft(
            scenario=request.scenario.to_domain(request.run_id), target=request.target, deadline=request.deadline, now=now
        )
    except LifecycleError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    return CampaignView.from_domain(draft)


@router.get("", response_model=list[CampaignView])
def list_campaigns(store: Store, now: Now) -> list[CampaignView]:
    return [CampaignView.from_domain(campaign) for campaign in store.list(now=now)]


@router.get("/{campaign_id}", response_model=CampaignView)
def get_campaign(campaign_id: str, store: Store, now: Now) -> CampaignView:
    try:
        return CampaignView.from_domain(store.get(campaign_id, now=now))
    except NotFoundError as error:
        raise _not_found() from error


@router.post("/{campaign_id}/publish", response_model=CampaignView)
def publish_campaign(campaign_id: str, store: Store, now: Now) -> CampaignView:
    """Make a draft public at /c/{public_slug}. Publishing again changes nothing."""
    try:
        return CampaignView.from_domain(store.publish(campaign_id, now=now))
    except NotFoundError as error:
        raise _not_found() from error
    except LifecycleError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
