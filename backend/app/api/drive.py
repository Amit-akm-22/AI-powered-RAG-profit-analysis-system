"""Google Drive OAuth 2.0 and synchronization endpoints."""

from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app.container import AppContainer, get_container
from app.models.schemas import (
    DriveConnectResponse,
    DriveDisconnectResponse,
    DriveStatusResponse,
    DriveSyncRequest,
    DriveSyncResponse,
)
from app.services.google_drive import DriveConfigurationError, DriveSyncConflictError

router = APIRouter(prefix="/api/drive", tags=["Google Drive"])


@router.post("/connect", response_model=DriveConnectResponse)
def connect_drive(container: AppContainer = Depends(get_container)) -> DriveConnectResponse:
    """Start Google Drive OAuth 2.0 flow on the backend."""
    try:
        return container.google_drive_service.initiate_connect()
    except DriveConfigurationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/callback", response_model=None)
def drive_oauth_callback(
    request: Request,
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    container: AppContainer = Depends(get_container),
):
    """Handle Google OAuth 2.0 callback without exposing credentials to frontend."""
    wants_json = "application/json" in (request.headers.get("accept") or "").lower()
    frontend_drive_url = f"{container.settings.frontend_url.rstrip('/')}/admin/drive"

    if error:
        if wants_json:
            raise HTTPException(status_code=400, detail=f"Google OAuth authorization declined: {error}")
        return RedirectResponse(url=f"{frontend_drive_url}?error={quote(error)}")

    if not code:
        raise HTTPException(status_code=400, detail="Missing authorization code in Google OAuth callback.")

    try:
        result = container.google_drive_service.handle_oauth_callback(code=code, state=state)
    except (DriveConfigurationError, ValueError) as exc:
        if wants_json:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return RedirectResponse(url=f"{frontend_drive_url}?error={quote(str(exc))}")

    if wants_json:
        return JSONResponse(content=result.model_dump())
    return RedirectResponse(url=f"{frontend_drive_url}?connected=true")


@router.post("/disconnect", response_model=DriveDisconnectResponse)
def disconnect_drive(container: AppContainer = Depends(get_container)) -> DriveDisconnectResponse:
    """Disconnect Google Drive and remove backend-stored OAuth credentials."""
    return container.google_drive_service.disconnect()


@router.post("/sync", response_model=DriveSyncResponse)
def sync_drive(
    payload: Optional[DriveSyncRequest] = None,
    container: AppContainer = Depends(get_container),
) -> DriveSyncResponse:
    """Check Drive file metadata and synchronize profit_data.xlsx if modified."""
    force = payload.force if payload else False
    try:
        return container.google_drive_service.sync_now(force=force)
    except DriveSyncConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except DriveConfigurationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/status", response_model=DriveStatusResponse)
def drive_status(container: AppContainer = Depends(get_container)) -> DriveStatusResponse:
    """Return Google Drive connection status and latest validation/sync metadata."""
    return container.google_drive_service.get_status()
