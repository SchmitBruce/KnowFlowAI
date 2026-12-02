from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.models.schemas import WorkspaceOverviewResponse
from app.services.workspace_service import WorkspaceService

router = APIRouter()


@router.get("/overview", response_model=WorkspaceOverviewResponse)
def workspace_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkspaceOverviewResponse:
    """Return the home dashboard from one atomic, owner-scoped read."""
    return WorkspaceService(db).overview(owner_id=current_user.id)
