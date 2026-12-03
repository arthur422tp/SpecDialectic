from unittest import TestCase

from discovery.graph import build_b, build_br
from discovery.state import Action, Proposal, Review


def add(op_id, content, evidence, **fields):
    return {
        "op": "add_item",
        "op_id": op_id,
        "item": {
            "category": "decision",
            "content": content,
            "source": "human",
            "evidence_ids": [evidence],
            "stance": "adopted",
            "stance_evidence_ids": [evidence],
            **fields,
        },
    }


class DomainTests(TestCase):
    def test_invalid_operations_do_not_prevent_independent_commit(self):
        def propose(state):
            current = state["user_message"].id
            return Proposal(
                {
                    "operations": [
                        add("one", "Daily summary", current),
                        add("two", "External choice", "other-session"),
                        {"op": "unknown", "op_id": "three"},
                    ]
                },
                Action("Recorded"),
            )

        result = build_b(propose=propose).turn("s", "Use a daily summary")
        self.assertEqual(result.snapshot.revision, 1)
        self.assertEqual(
            [item.content for item in result.snapshot.items], ["Daily summary"]
        )
        self.assertEqual(
            [r.reason for r in result.rejected_operations],
            ["invalid_evidence", "invalid_operation"],
        )

    def test_changed_proposition_cannot_inherit_adoption_or_reason(self):
        def propose(state):
            current = state["user_message"].id
            if not state["base"].items:
                op = add(
                    "initial",
                    "Daily",
                    current,
                    decision_reason="Morning meeting",
                    decision_reason_evidence_ids=[current],
                )
            else:
                item = state["base"].items[0]
                op = {
                    "op": "revise_item",
                    "op_id": "revision",
                    "item_id": item.id,
                    "changes": {"content": "Hourly", "evidence_ids": [current]},
                    "reason": "Preference changed",
                }
            return Proposal({"operations": [op]}, Action("Discussed"))

        graph = build_b(propose=propose)
        before = graph.turn("s", "Daily because of our morning meeting").snapshot
        after = graph.turn("s", "What if hourly?")
        self.assertEqual(after.snapshot.items, before.items)
        self.assertEqual(after.snapshot.revision, before.revision)
        self.assertEqual(after.rejected_operations[0].reason, "axis_rebind_required")

    def test_resolve_question_on_same_id_with_no_revision_for_format_only(self):
        def extract(state):
            message = state["user_message"]
            if not state["base"].items:
                return {
                    "operations": [
                        {
                            "op": "add_item",
                            "op_id": "initial",
                            "item": {
                                "category": "open_question",
                                "content": "Delivery time?",
                                "source": "human",
                                "evidence_ids": [message.id],
                            },
                        }
                    ]
                }
            item = state["base"].items[0]
            changes = (
                {"content": " 9 a.m. "}
                if message.text == "Same"
                else {
                    "category": "decision",
                    "content": "9 a.m.",
                    "source": "human",
                    "evidence_ids": [message.id],
                    "stance": "adopted",
                    "stance_evidence_ids": [message.id],
                    "verification": "not_applicable",
                    "verification_evidence_ids": [],
                    "verification_owner": None,
                }
            )
            return {
                "operations": [
                    {
                        "op": "revise_item",
                        "op_id": "resolve",
                        "item_id": item.id,
                        "changes": changes,
                        "reason": "Delivery timing",
                    }
                ]
            }

        graph = build_br(
            extract=extract,
            review=lambda state: Review("continue", state["preview"].items[0].content),
            plan=lambda state: Action(state["review"].summary),
        )
        first = graph.turn("s", "What time?").snapshot.items[0]
        resolved = graph.turn("s", "Use 9 a.m.").snapshot
        unchanged = graph.turn("s", "Same").snapshot
        self.assertEqual(resolved.items[0].id, first.id)
        self.assertEqual(resolved.items[0].category, "decision")
        self.assertEqual(resolved.items[0].revision, 2)
        self.assertEqual(unchanged.items, resolved.items)
        self.assertEqual(unchanged.revision, 2)

    def test_duplicate_groups_and_rejected_question_target(self):
        from discovery.state import TargetRef

        def propose(state):
            evidence = state["user_message"].id
            return Proposal(
                {
                    "operations": [
                        add("duplicate", "Daily", evidence),
                        add("duplicate", "Hourly", evidence),
                        add("other", "Weekly", evidence),
                    ]
                },
                Action("Which day?", "Which day?", TargetRef("add_op", "duplicate")),
            )

        result = build_b(propose=propose).turn("s", "Weekly schedule")
        self.assertEqual([item.content for item in result.snapshot.items], ["Weekly"])
        self.assertEqual(
            [entry.reason for entry in result.rejected_operations],
            ["conflicting_operation", "conflicting_operation"],
        )
        self.assertEqual(result.action_warning, "invalid_action_target")
        (question,) = result.snapshot.question_events
        self.assertEqual(question.text, "Which day?")
        self.assertIsNone(question.target_item_id)
        self.assertEqual(question.message_id, result.snapshot.messages[-1].id)

    def test_stop_message_cannot_be_used_as_requirement_evidence(self):
        def propose(state):
            user, assistant = state["base"].messages
            return Proposal(
                {
                    "operations": [
                        add("unsupported", "Daily", user.id),
                        add(
                            "assistant-control",
                            "Weekly",
                            assistant.id,
                            source="ai",
                            stance="proposed",
                            stance_evidence_ids=[],
                        ),
                    ]
                },
                Action("Discussed"),
            )

        graph = build_b(propose=propose)
        graph.turn("s", "Stop asking.")
        resumed = graph.turn("s", "Resume with a new topic.")
        self.assertEqual(
            [error.reason for error in resumed.rejected_operations],
            ["invalid_evidence", "invalid_evidence"],
        )
        self.assertEqual(resumed.snapshot.items, ())

    def test_edited_fact_cannot_inherit_stale_verification_or_drop_its_owner(self):
        def propose(state):
            current = state["user_message"].id
            if not state["base"].items:
                operation = add(
                    "initial",
                    "Daily API access",
                    current,
                    verification="reported_verified",
                    verification_owner="rd",
                    verification_evidence_ids=[current],
                )
            else:
                item = state["base"].items[0]
                dropping_owner = state["user_message"].text == "Drop verification"
                operation = {
                    "op": "revise_item",
                    "op_id": "revision",
                    "item_id": item.id,
                    "changes": {
                        "content": "Hourly API access",
                        "evidence_ids": [current],
                        "stance": "adopted",
                        "stance_evidence_ids": [current],
                        "verification": "not_applicable"
                        if dropping_owner
                        else "reported_verified",
                        "verification_owner": None if dropping_owner else "rd",
                        "verification_evidence_ids": ()
                        if dropping_owner
                        else item.verification_evidence_ids,
                    },
                    "reason": "Preference changed",
                }
            return Proposal({"operations": [operation]}, Action("Discussed"))

        graph = build_b(propose=propose)
        before = graph.turn("s", "Use daily access. RD reports it was verified.")
        after = graph.turn("s", "I choose hourly access instead.")
        self.assertEqual(after.snapshot.items, before.snapshot.items)
        self.assertEqual(after.rejected_operations[0].reason, "no_new_support")
        dropped = graph.turn("s", "Drop verification")
        self.assertEqual(dropped.snapshot.items, before.snapshot.items)
        self.assertEqual(
            dropped.rejected_operations[0].reason, "verification_owner_required"
        )

    def test_reject_preserves_identity_and_original_proposition(self):
        def propose(state):
            current = state["user_message"].id
            if not state["base"].items:
                operation = add("initial", "Daily summary", current)
            else:
                item = state["base"].items[0]
                operation = {
                    "op": "reject_item",
                    "op_id": "reject",
                    "item_id": item.id,
                    "evidence_ids": [current],
                    "reason": "User explicitly rejected the summary",
                }
            return Proposal({"operations": [operation]}, Action("Discussed"))

        graph = build_b(propose=propose)
        initial = graph.turn("s", "Use a daily summary").snapshot.items[0]
        result = graph.turn("s", "I reject the daily summary.")
        rejected = result.snapshot.items[0]
        self.assertEqual(rejected.id, initial.id)
        self.assertEqual(rejected.content, initial.content)
        self.assertEqual(rejected.evidence_ids, initial.evidence_ids)
        self.assertEqual(rejected.stance, "rejected")
        self.assertEqual(rejected.revision, 2)
        self.assertEqual(result.applied_operations[0].kind, "reject")
