"""Persist discovery Session blobs and append-only message / event / item rows."""

from collections.abc import Iterable, Mapping
from dataclasses import replace

from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from .domain import RequirementItem
from .public_lookup import PublicSource
from .state import Message, QuestionEvent, Session

STATE_SCHEMA_VERSION = 4
SESSION = TypeAdapter(Session)
ITEM_COLUMN_KEYS = frozenset({
    "id", "category", "content", "source", "stance", "verification", "revision",
})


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


def question_events_from_rows(rows: Iterable[Mapping]) -> tuple[QuestionEvent, ...]:
    ordered = sorted(rows, key=lambda row: int(row["sequence"]))
    return tuple(
        QuestionEvent(
            id=row["id"],
            turn_id=row.get("turn_id") or "",
            message_id=row.get("message_id") or "",
            text=row["text"],
            target_item_id=row.get("target_item_id"),
        )
        for row in ordered
    )


def items_from_rows(rows: Iterable[Mapping]) -> tuple[RequirementItem, ...]:
    ordered = sorted(rows, key=lambda row: int(row["sequence"]))
    items = []
    for row in ordered:
        payload = dict(row.get("payload") or {})
        data = {
            "id": row["id"],
            "category": row["category"],
            "content": row["content"],
            "source": row["source"],
            "stance": row["stance"],
            "verification": row["verification"],
            "revision": int(row["revision"]),
            **payload,
        }
        items.append(RequirementItem.model_validate(data))
    return tuple(items)


def item_notes(items: Iterable[RequirementItem | str]) -> tuple[str, ...]:
    return tuple(item for item in items if isinstance(item, str))


def typed_items(items: Iterable[RequirementItem | str]) -> tuple[RequirementItem, ...]:
    return tuple(item for item in items if isinstance(item, RequirementItem))


def hydrate_session(
    session: Session,
    message_rows: Iterable[Mapping] = (),
    question_event_rows: Iterable[Mapping] = (),
    item_rows: Iterable[Mapping] = (),
) -> Session:
    messages = messages_from_rows(message_rows)
    events = question_events_from_rows(question_event_rows)
    notes = item_notes(session.snapshot.items)
    items = items_from_rows(item_rows) + notes
    return replace(
        session,
        snapshot=replace(
            session.snapshot,
            messages=messages,
            question_events=events,
            items=items,
        ),
    )


def _slim_snapshot_blob(snapshot: dict, *, notes: list[str] | None = None) -> dict:
    slim = dict(snapshot)
    slim["messages"] = []
    slim["question_events"] = []
    if notes is not None:
        slim["items"] = notes
    elif "items" in slim:
        slim["items"] = [
            item for item in (slim.get("items") or []) if isinstance(item, str)
        ]
    return slim


def session_state_for_persist(session: Session) -> dict:
    """Dump Session for CAS jsonb: strip table-backed lists and nested transcripts.

    Nested ``latest_outcome.snapshot`` keeps metadata only (no messages/events/
    typed items); ``model_attempts`` are cleared. Reload must hydrate draft
    state from the top-level snapshot plus table rows, not from nested outcome.
    """
    payload = SESSION.dump_python(session, mode="json")
    payload["snapshot"] = _slim_snapshot_blob(
        dict(payload.get("snapshot") or {}),
        notes=list(item_notes(session.snapshot.items)),
    )
    outcome = payload.get("latest_outcome")
    if isinstance(outcome, dict) and isinstance(outcome.get("snapshot"), dict):
        outcome = dict(outcome)
        outcome["snapshot"] = _slim_snapshot_blob(outcome["snapshot"])
        outcome["model_attempts"] = []
        payload["latest_outcome"] = outcome
    return payload


def new_messages(before: tuple[Message, ...], after: tuple[Message, ...]) -> tuple[Message, ...]:
    seen = {message.id for message in before}
    return tuple(message for message in after if message.id not in seen)


def new_question_events(
    before: tuple[QuestionEvent, ...], after: tuple[QuestionEvent, ...]
) -> tuple[QuestionEvent, ...]:
    seen = {event.id for event in before}
    return tuple(event for event in after if event.id not in seen)


def fetch_message_rows(db, session_id):
    result = db.execute(
        """SELECT id, role, text, turn_id, sequence, is_control, public_sources
           FROM discovery_messages WHERE session_id = %s ORDER BY sequence""",
        (session_id,),
    )
    return list(result.fetchall())


def insert_messages(db, session_id, messages: tuple[Message, ...]) -> None:
    for message in messages:
        db.execute(
            """INSERT INTO discovery_messages
               (session_id, id, role, text, turn_id, sequence, is_control, public_sources)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                session_id,
                message.id,
                message.role,
                message.text,
                message.turn_id,
                message.sequence,
                message.is_control,
                Jsonb([
                    {"title": s.title, "url": s.url, "excerpt": s.excerpt}
                    for s in message.public_sources
                ]),
            ),
        )


def fetch_question_event_rows(db, session_id):
    result = db.execute(
        """SELECT id, turn_id, message_id, text, target_item_id, sequence
           FROM discovery_question_events WHERE session_id = %s ORDER BY sequence""",
        (session_id,),
    )
    return list(result.fetchall())


def insert_question_events(
    db, session_id, events: tuple[QuestionEvent, ...], *, start_sequence: int
) -> None:
    for offset, event in enumerate(events):
        db.execute(
            """INSERT INTO discovery_question_events
               (session_id, id, turn_id, message_id, text, target_item_id, sequence)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (
                session_id,
                event.id,
                event.turn_id,
                event.message_id,
                event.text,
                event.target_item_id,
                start_sequence + offset,
            ),
        )


def fetch_item_rows(db, session_id):
    result = db.execute(
        """SELECT id, category, content, source, stance, verification, revision,
                  payload, sequence
           FROM discovery_items WHERE session_id = %s ORDER BY sequence""",
        (session_id,),
    )
    return list(result.fetchall())


def sync_items(db, session_id, items) -> None:
    typed = typed_items(items)
    db.execute("DELETE FROM discovery_items WHERE session_id = %s", (session_id,))
    for sequence, item in enumerate(typed):
        dumped = item.model_dump(mode="json")
        payload = {key: value for key, value in dumped.items() if key not in ITEM_COLUMN_KEYS}
        db.execute(
            """INSERT INTO discovery_items
               (session_id, id, category, content, source, stance, verification,
                revision, payload, sequence)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                session_id,
                dumped["id"],
                dumped["category"],
                dumped["content"],
                dumped["source"],
                dumped["stance"],
                dumped["verification"],
                dumped["revision"],
                Jsonb(payload),
                sequence,
            ),
        )
