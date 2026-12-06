"""Small Supabase REST repository for DarkCodex persistent memory.

The CLI keeps its SQLite database as the source of truth while offline. This
module is only used by the authenticated API server and never exposes the
Supabase service-role key to terminal clients.
"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import requests

try:
    from . import device
except ImportError:  # pragma: no cover - direct execution from server/
    import device  # type: ignore[no-redef]


MAX_MESSAGES_PER_SYNC = 50
MAX_MEMORIES_PER_SYNC = 30
MAX_MESSAGE_CHARS = 100_000
MAX_MEMORY_CHARS = 10_000
VALID_ROLES = {"user", "assistant", "system", "tool"}


def _headers(prefer: str | None = None) -> dict[str, str]:
    extra = {"Prefer": prefer} if prefer else {}
    return device.service_headers(extra)


def _request(method: str, table: str, *, params: dict[str, str] | None = None,
             payload: Any = None, prefer: str | None = None) -> Any:
    response = requests.request(
        method,
        device.rest_url(table, params),
        headers=_headers(prefer),
        json=payload,
        timeout=20,
    )
    if not response.ok:
        raise RuntimeError(
            f"Supabase {table}: HTTP {response.status_code} {response.text[:300]}"
        )
    if not response.content:
        return []
    try:
        return response.json()
    except ValueError:
        return []


def _uuid(value: Any, field: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(f"{field} doit être un UUID valide.") from exc


def _timestamp(value: Any) -> str:
    if not value:
        return dt.datetime.now(dt.timezone.utc).isoformat()
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Horodatage invalide.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc).isoformat()


def push(user_id: str, payload: dict[str, Any]) -> dict[str, int]:
    """Upsert a bounded batch. Ownership is always taken from the API token."""
    user_id = _uuid(user_id, "user_id")
    conversation_id = _uuid(payload.get("conversation_id"), "conversation_id")
    title = str(payload.get("title") or "Nouvelle conversation").strip()[:200]
    device_id = str(payload.get("device_id") or "")[:128] or None

    _request(
        "POST", "dc_conversations",
        params={"on_conflict": "user_id,id"},
        payload={"user_id": user_id, "id": conversation_id, "title": title,
                 "device_id": device_id, "updated_at": _timestamp(payload.get("updated_at"))},
        prefer="resolution=merge-duplicates,return=minimal",
    )

    raw_messages = payload.get("messages") or []
    raw_memories = payload.get("memories") or []
    if not isinstance(raw_messages, list) or len(raw_messages) > MAX_MESSAGES_PER_SYNC:
        raise ValueError(f"Maximum {MAX_MESSAGES_PER_SYNC} messages par synchronisation.")
    if not isinstance(raw_memories, list) or len(raw_memories) > MAX_MEMORIES_PER_SYNC:
        raise ValueError(f"Maximum {MAX_MEMORIES_PER_SYNC} souvenirs par synchronisation.")

    messages = []
    for item in raw_messages:
        if not isinstance(item, dict):
            raise ValueError("Format de message invalide.")
        role = str(item.get("role") or "")
        content = str(item.get("content") or "")
        if role not in VALID_ROLES:
            raise ValueError("Rôle de message invalide.")
        if not content.strip() or len(content) > MAX_MESSAGE_CHARS:
            raise ValueError("Contenu de message vide ou trop volumineux.")
        metadata = item.get("metadata") or {}
        if not isinstance(metadata, dict):
            metadata = {}
        messages.append({
            "user_id": user_id,
            "id": _uuid(item.get("id"), "message.id"),
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "metadata": metadata,
            "created_at": _timestamp(item.get("created_at")),
            "updated_at": _timestamp(item.get("updated_at") or item.get("created_at")),
        })
    if messages:
        _request(
            "POST", "dc_messages", params={"on_conflict": "user_id,id"},
            payload=messages, prefer="resolution=merge-duplicates,return=minimal",
        )

    memories = []
    for item in raw_memories:
        if not isinstance(item, dict):
            raise ValueError("Format de souvenir invalide.")
        content = str(item.get("content") or "").strip()
        if not content or len(content) > MAX_MEMORY_CHARS:
            raise ValueError("Souvenir vide ou trop volumineux.")
        importance = max(1, min(5, int(item.get("importance") or 3)))
        source_id = item.get("source_conversation_id")
        memories.append({
            "user_id": user_id,
            "id": _uuid(item.get("id"), "memory.id"),
            "category": str(item.get("category") or "general")[:64],
            "content": content,
            "importance": importance,
            "source_conversation_id": _uuid(source_id, "source_conversation_id") if source_id else None,
            "updated_at": _timestamp(item.get("updated_at")),
        })
    if memories:
        _request(
            "POST", "dc_memories", params={"on_conflict": "user_id,id"},
            payload=memories, prefer="resolution=merge-duplicates,return=minimal",
        )

    return {"conversations": 1, "messages": len(messages), "memories": len(memories)}


def pull(user_id: str, since: str | None = None, limit: int = 100) -> dict[str, Any]:
    """Fetch only this user's changed rows; callers merge them into SQLite."""
    user_id = _uuid(user_id, "user_id")
    limit = max(1, min(int(limit), 500))
    params = {"user_id": f"eq.{user_id}", "select": "*", "order": "updated_at.asc", "limit": str(limit)}
    if since:
        params["updated_at"] = f"gt.{_timestamp(since)}"
    conversations = _request("GET", "dc_conversations", params=params)
    messages = _request("GET", "dc_messages", params=params)
    memories = _request("GET", "dc_memories", params=params)
    return {
        "conversations": conversations if isinstance(conversations, list) else [],
        "messages": messages if isinstance(messages, list) else [],
        "memories": memories if isinstance(memories, list) else [],
    }
