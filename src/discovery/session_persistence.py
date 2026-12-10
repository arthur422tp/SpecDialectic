"""Persist discovery Session blobs and append-only message rows."""

from collections.abc import Iterable, Mapping
from dataclasses import replace

from pydantic import TypeAdapter

from .public_lookup import PublicSource
from .state import Message, Session, Snapshot

STATE_SCHEMA_VERSION = 2
SESSION = TypeAdapter(Session)


class UnsupportedStateSchema(ValueError):
    def __init__(self, code: str, user_message: str):
        self.code = code
        self.user_message = user_message
        super().__init__(user_message)


def require_state_schema(row: Mapping) -> None:
    version = row.get("state_schema_version")
    if type(version) is not int:
        raise UnsupportedStateSchema("invalid", "場次資料版本無效。")
    if version < STATE_SCHEMA_VERSION:
        raise UnsupportedStateSchema("too_old", "場次資料尚未遷移，請執行資料庫升級。")
    if version > STATE_SCHEMA_VERSION:
        raise UnsupportedStateSchema("too_new", "場次資料版本過新，請升級應用程式。")


def messages_from_rows(rows: Iterable[Mapping]) -> tuple[Message, ...]:
    ordered = sorted(rows, key=lambda row: int(row["sequence"]))
    messages = []
    for row in ordered:
        sources = tuple(
            PublicSource(**source) if isinstance(source, Mapping) else source
            for source in (row.get("public_sources") or [])
        )
        messages.append(Message(
            id=row["id"],
            role=row["role"],
            text=row["text"],
            turn_id=row.get("turn_id") or "",
            sequence=int(row["sequence"]),
            is_control=bool(row.get("is_control") or False),
            public_sources=sources,
        ))
    return tuple(messages)


def hydrate_session(session: Session, rows: Iterable[Mapping]) -> Session:
    messages = messages_from_rows(rows)
    return replace(session, snapshot=replace(session.snapshot, messages=messages))


def session_state_for_persist(session: Session) -> dict:
    payload = SESSION.dump_python(session, mode="json")
    snapshot = dict(payload.get("snapshot") or {})
    snapshot["messages"] = []
    payload["snapshot"] = snapshot
    return payload


def new_messages(before: tuple[Message, ...], after: tuple[Message, ...]) -> tuple[Message, ...]:
    seen = {message.id for message in before}
    return tuple(message for message in after if message.id not in seen)