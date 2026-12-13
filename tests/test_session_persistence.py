"""Unit tests for session message persistence helpers."""

import unittest

from discovery.domain import RequirementItem
from discovery.session_persistence import (
    STATE_SCHEMA_VERSION,
    UnsupportedStateSchema,
    hydrate_session,
    items_from_rows,
    messages_from_rows,
    new_messages,
    new_question_events,
    question_events_from_rows,
    require_state_schema,
    session_state_for_persist,
    sync_items,
)
from discovery.state import Message, QuestionEvent, Session, Snapshot


class RequireStateSchemaTests(unittest.TestCase):
    def test_current_schema_ok(self):
        require_state_schema({"state_schema_version": STATE_SCHEMA_VERSION})

    def test_too_old(self):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": 3})
        self.assertEqual(ctx.exception.code, "too_old")

    def test_too_new(self):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": STATE_SCHEMA_VERSION + 1})
        self.assertEqual(ctx.exception.code, "too_new")

    def test_invalid_type(self):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": "4"})
        self.assertEqual(ctx.exception.code, "invalid")


class MessageRoundTripTests(unittest.TestCase):
    def test_messages_from_rows_orders_by_sequence(self):
        rows = [
            {
                "id": "b", "role": "assistant", "text": "hi", "turn_id": "t1",
                "sequence": 2, "is_control": False, "public_sources": [],
            },
            {
                "id": "a", "role": "user", "text": "yo", "turn_id": "t1",
                "sequence": 1, "is_control": False,
                "public_sources": [{"title": "T", "url": "https://e.invalid", "excerpt": "x"}],
            },
        ]
        messages = messages_from_rows(rows)
        self.assertEqual([m.id for m in messages], ["a", "b"])
        self.assertEqual(messages[0].public_sources[0].title, "T")

    def test_hydrate_replaces_snapshot_messages(self):
        session = Session(snapshot=Snapshot(messages=(Message("x", "user", "old"),)))
        rows = [{
            "id": "n", "role": "user", "text": "new", "turn_id": "",
            "sequence": 1, "is_control": False, "public_sources": [],
        }]
        out = hydrate_session(session, rows)
        self.assertEqual([m.id for m in out.snapshot.messages], ["n"])

    def test_persist_strips_messages(self):
        session = Session(snapshot=Snapshot(
            messages=(Message("m1", "user", "hello", turn_id="t", sequence=1),),
            revision=3,
        ))
        payload = session_state_for_persist(session)
        self.assertEqual(payload["snapshot"]["messages"], [])
        self.assertEqual(payload["snapshot"]["revision"], 3)

    def test_persist_strips_nested_outcome_transcript(self):
        from discovery.state import TurnOutcome

        messages = tuple(Message(f"m{i}", "user", f"t{i}", sequence=i) for i in range(20))
        outcome = TurnOutcome(
            snapshot=Snapshot(messages=messages, revision=2, items=("note",)),
            response="ok",
            review=None,
            rejected_operations=(),
            error=None,
            model_attempts=(),
        )
        session = Session(
            snapshot=Snapshot(messages=messages, revision=2, items=("note",)),
            latest_outcome=outcome,
        )
        payload = session_state_for_persist(session)
        nested = payload["latest_outcome"]["snapshot"]
        self.assertEqual(nested["messages"], [])
        self.assertEqual(nested["question_events"], [])
        self.assertEqual(nested["items"], ["note"])
        self.assertEqual(payload["latest_outcome"]["model_attempts"], [])

    def test_new_messages_appends_only(self):
        before = (Message("a", "user", "1", sequence=1),)
        after = (
            Message("a", "user", "1", sequence=1),
            Message("b", "assistant", "2", sequence=2),
        )
        self.assertEqual([m.id for m in new_messages(before, after)], ["b"])


class QuestionEventRoundTripTests(unittest.TestCase):
    def test_question_events_from_rows_orders_by_sequence(self):
        rows = [
            {
                "id": "b", "turn_id": "t1", "message_id": "m2", "text": "second",
                "target_item_id": None, "sequence": 1,
            },
            {
                "id": "a", "turn_id": "t1", "message_id": "m1", "text": "first",
                "target_item_id": "item-1", "sequence": 0,
            },
        ]
        events = question_events_from_rows(rows)
        self.assertEqual([e.id for e in events], ["a", "b"])
        self.assertEqual(events[0].target_item_id, "item-1")

    def test_hydrate_replaces_snapshot_question_events(self):
        session = Session(snapshot=Snapshot(
            question_events=(QuestionEvent("x", "t", "m", "old", None),),
        ))
        rows = [{
            "id": "n", "turn_id": "t", "message_id": "m", "text": "new",
            "target_item_id": None, "sequence": 0,
        }]
        out = hydrate_session(session, question_event_rows=rows)
        self.assertEqual([e.id for e in out.snapshot.question_events], ["n"])

    def test_persist_strips_question_events(self):
        session = Session(snapshot=Snapshot(
            messages=(Message("m1", "user", "hello", sequence=0),),
            question_events=(QuestionEvent("q1", "t", "m1", "why?", None),),
            revision=3,
        ))
        payload = session_state_for_persist(session)
        self.assertEqual(payload["snapshot"]["messages"], [])
        self.assertEqual(payload["snapshot"]["question_events"], [])
        self.assertEqual(payload["snapshot"]["revision"], 3)

    def test_new_question_events_appends_only(self):
        before = (QuestionEvent("a", "t", "m1", "one", None),)
        after = (
            QuestionEvent("a", "t", "m1", "one", None),
            QuestionEvent("b", "t", "m2", "two", "item-1"),
        )
        self.assertEqual([e.id for e in new_question_events(before, after)], ["b"])


class ItemRoundTripTests(unittest.TestCase):
    def _item(self, item_id="i1", content="need daily counts"):
        return RequirementItem(
            id=item_id,
            category="requirement",
            content=content,
            source="human",
            evidence_ids=("m1",),
            stance="proposed",
            revision=2,
        )

    def test_items_from_rows_orders_by_sequence(self):
        rows = [
            {
                "id": "b", "category": "constraint", "content": "second",
                "source": "ai", "stance": "exploring", "verification": "not_applicable",
                "revision": 1, "payload": {"evidence_ids": ["m2"]}, "sequence": 1,
            },
            {
                "id": "a", "category": "requirement", "content": "first",
                "source": "human", "stance": "proposed", "verification": "not_applicable",
                "revision": 2, "payload": {"evidence_ids": ["m1"]}, "sequence": 0,
            },
        ]
        items = items_from_rows(rows)
        self.assertEqual([item.id for item in items], ["a", "b"])
        self.assertEqual(items[0].evidence_ids, ("m1",))

    def test_hydrate_typed_items_then_notes(self):
        session = Session(snapshot=Snapshot(items=("keep note", self._item("old"))))
        rows = [{
            "id": "n", "category": "objective", "content": "new",
            "source": "ai", "stance": "not_applicable", "verification": "not_applicable",
            "revision": 1, "payload": {"evidence_ids": ["m1"]}, "sequence": 0,
        }]
        out = hydrate_session(session, item_rows=rows)
        self.assertEqual(len(out.snapshot.items), 2)
        self.assertEqual(out.snapshot.items[0].id, "n")
        self.assertEqual(out.snapshot.items[1], "keep note")

    def test_persist_keeps_only_string_notes(self):
        session = Session(snapshot=Snapshot(
            items=(self._item(), "operator note"),
            messages=(Message("m1", "user", "hello", sequence=0),),
            revision=3,
        ))
        payload = session_state_for_persist(session)
        self.assertEqual(payload["snapshot"]["items"], ["operator note"])
        self.assertEqual(payload["snapshot"]["messages"], [])
        self.assertEqual(payload["snapshot"]["revision"], 3)

    def test_sync_items_replace_set(self):
        class FakeDb:
            def __init__(self):
                self.statements = []
                self.params = []

            def execute(self, sql, params=None):
                self.statements.append(sql)
                self.params.append(params)

        db = FakeDb()
        sync_items(db, "11111111-1111-1111-1111-111111111111", (self._item(), "note"))
        self.assertTrue(any("DELETE FROM discovery_items" in sql for sql in db.statements))
        inserts = [p for s, p in zip(db.statements, db.params) if "INSERT INTO discovery_items" in s]
        self.assertEqual(len(inserts), 1)
        self.assertEqual(inserts[0][1], "i1")
        self.assertEqual(inserts[0][9], 0)


if __name__ == "__main__":
    unittest.main()