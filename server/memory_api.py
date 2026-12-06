"""Authenticated endpoints for DarkCodex cloud memory synchronization."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

try:
    from . import cloud_memory, device
except ImportError:  # pragma: no cover
    import cloud_memory  # type: ignore[no-redef]
    import device  # type: ignore[no-redef]

router = APIRouter(prefix="/memory", tags=["memory"])


class MemorySyncIn(BaseModel):
    conversation_id: str
    title: str = "Nouvelle conversation"
    device_id: str | None = None
    updated_at: str | None = None
    messages: list[dict[str, Any]] = Field(default_factory=list)
    memories: list[dict[str, Any]] = Field(default_factory=list)


def _user(authorization: str | None) -> dict[str, Any]:
    if not authorization:
        raise HTTPException(status_code=401, detail="Token manquant.")
    token = authorization.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    session = device.verifier_token(token)
    if not session:
        raise HTTPException(status_code=401, detail="Token invalide ou expiré.")
    return session


@router.post("/sync")
def sync_memory(payload: MemorySyncIn, authorization: str | None = Header(None)) -> dict[str, Any]:
    session = _user(authorization)
    try:
        counts = cloud_memory.push(str(session["user_id"]), payload.model_dump() if hasattr(payload, "model_dump") else payload.dict())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Synchronisation indisponible: {exc}") from exc
    return {"ok": True, "synced": counts}


@router.get("/pull")
def pull_memory(since: str | None = None, limit: int = 100,
                authorization: str | None = Header(None)) -> dict[str, Any]:
    session = _user(authorization)
    try:
        data = cloud_memory.pull(str(session["user_id"]), since=since, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Récupération mémoire indisponible: {exc}") from exc
    return {"ok": True, "data": data}
