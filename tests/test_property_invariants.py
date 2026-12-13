"""Property tests for domain invariants and historical bug regressions.

Each Hypothesis case encodes either:
- an implicit invariant from DOMAIN_MODEL / validation, or
- a past fix (see commit SHAs in comments) that must keep failing closed.
"""

from unittest import TestCase

from hypothesis import given, settings
from hypothesis import strategies as st

from discovery.domain import RequirementItem
from discovery.platform_db import password_hash, verify_password
from discovery.session_persistence import (
    STATE_SCHEMA_VERSION,
    UnsupportedStateSchema,
    require_state_schema,
)
from discovery.state import Message, Snapshot
from discovery.validation import OperationError, check_fields, validate_domain_patch


def _message(seq: int = 1, *, role: str = "user", control: bool = False) -> Message:
    return Message(
        id=f"m{seq}",
        role=role,
        text=f"text-{seq}",
        sequence=seq,
        is_control=control,
    )


def _item(
    item_id: str,
    *,
    category: str = "context",
    content: str = "body",
    source: str = "ai",
    evidence: tuple[str, ...] = ("m1",),
    stance: str = "not_applicable",
    stance_evidence: tuple[str, ...] = (),
    verification: str = "not_applicable",
    verification_evidence: tuple[str, ...] = (),
    verification_owner: str | None = None,
    revision: int = 1,
    stance_hw: int = 0,
    verification_hw: int = 0,
) -> RequirementItem:
    return RequirementItem(
        id=item_id,
        category=category,
        content=content,
        source=source,
        evidence_ids=evidence,
        stance=stance,
        stance_evidence_ids=stance_evidence,
        verification=verification,
        verification_evidence_ids=verification_evidence,
        verification_owner=verification_owner,
        revision=revision,
        stance_high_water=stance_hw,
        verification_high_water=verification_hw,
    )


class SchemaGatePropertyTests(TestCase):
    """fix:3af743d — unsupported schema versions return clear errors."""

    @given(st.integers(max_value=STATE_SCHEMA_VERSION - 1))
    @settings(max_examples=40)
    def test_too_old_schema_is_rejected(self, version):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": version})
        self.assertEqual(ctx.exception.code, "too_old")

    @given(st.integers(min_value=STATE_SCHEMA_VERSION + 1, max_value=STATE_SCHEMA_VERSION + 50))
    @settings(max_examples=40)
    def test_too_new_schema_is_rejected(self, version):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": version})
        self.assertEqual(ctx.exception.code, "too_new")

    @given(st.one_of(st.none(), st.text(min_size=0, max_size=8), st.floats(allow_nan=False)))
    @settings(max_examples=40)
    def test_non_int_schema_is_invalid(self, version):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": version})
        self.assertEqual(ctx.exception.code, "invalid")


class PasswordHashPropertyTests(TestCase):
    """fix:ffa34db — malformed PHC hashes fail closed."""

    @given(st.text(min_size=8, max_size=24), st.text(min_size=8, max_size=24))
    @settings(max_examples=25, deadline=None)
    def test_round_trip_accepts_only_matching_password(self, password, other):
        digest = password_hash(password)
        self.assertTrue(verify_password(password, digest))
        if other != password:
            self.assertFalse(verify_password(other, digest))

    @given(st.text(min_size=1, max_size=40).filter(lambda value: not value.startswith("$")))
    @settings(max_examples=30)
    def test_malformed_digest_never_verifies(self, digest):
        self.assertFalse(verify_password("any-password-12", digest))


class DomainInvariantPropertyTests(TestCase):
    """Executable formalization of DOMAIN_MODEL status invariants."""

    @given(
        st.sampled_from(["requirement", "constraint", "decision"]),
        st.just("not_applicable"),
    )
    @settings(max_examples=20)
    def test_stance_category_requires_applicable_stance(self, category, stance):
        item = _item(
            "x",
            category=category,
            content="Need X",
            source="human",
            evidence=("m1",),
            stance=stance,
        )
        messages = {"m1": _message(1)}
        with self.assertRaises(OperationError) as ctx:
            check_fields(item, messages)
        self.assertEqual(ctx.exception.detail, "category_stance_mismatch")

    @given(st.sampled_from(["problem", "objective", "context", "open_question", "assumption"]))
    @settings(max_examples=20)
    def test_non_stance_category_forbids_human_stance(self, category):
        item = _item(
            "x",
            category=category,
            content="Need X",
            source="human",
            evidence=("m1",),
            stance="adopted",
            stance_evidence=("m1",),
        )
        messages = {"m1": _message(1)}
        with self.assertRaises(OperationError) as ctx:
            check_fields(item, messages)
        self.assertEqual(ctx.exception.detail, "category_stance_mismatch")

    @given(st.text(min_size=1, max_size=40))
    @settings(max_examples=40)
    def test_duplicate_canonical_content_rejected(self, content):
        from unicodedata import normalize

        # Same proposition with NFC + surrounding whitespace must collide.
        left = content
        right = f"  {normalize('NFD', content)}  "
        base = [
            _item("a", content=left),
            _item("b", content="other"),
        ]
        operations = [{
            "op": "add_item",
            "op_id": "dup",
            "item": {
                "category": "context",
                "content": right,
                "source": "ai",
                "evidence_ids": ["m2"],
            },
        }]
        preview = validate_domain_patch({
            "raw_patch": {"operations": operations},
            "base": Snapshot(items=tuple(base), messages=(_message(1),), revision=1),
            "user_message": _message(2),
        })
        self.assertEqual(preview.rejected_operations[0].reason, "duplicate_item")

    def test_duplicate_nfc_cafe_example(self):
        preview = validate_domain_patch({
            "raw_patch": {"operations": [{
                "op": "add_item",
                "op_id": "dup",
                "item": {
                    "category": "context",
                    "content": "cafe\u0301",
                    "source": "ai",
                    "evidence_ids": ["m2"],
                },
            }]},
            "base": Snapshot(
                items=(_item("a", content="café"),),
                messages=(_message(1),),
                revision=1,
            ),
            "user_message": _message(2),
        })
        self.assertEqual(preview.rejected_operations[0].reason, "duplicate_item")

    @given(st.integers(min_value=2, max_value=8))
    @settings(max_examples=20)
    def test_conflicting_op_ids_reject_entire_group(self, count):
        operations = [
            {
                "op": "add_item",
                "op_id": "same",
                "item": {
                    "category": "context",
                    "content": f"row-{index}",
                    "source": "ai",
                    "evidence_ids": ["m1"],
                },
            }
            for index in range(count)
        ]
        preview = validate_domain_patch({
            "raw_patch": {"operations": operations},
            "base": Snapshot(items=(), messages=(), revision=0),
            "user_message": _message(1),
        })
        self.assertEqual(len(preview.rejected_operations), count)
        self.assertTrue(all(entry.reason == "conflicting_operation" for entry in preview.rejected_operations))
        self.assertEqual(preview.applied_operations, ())

    def test_control_messages_are_not_valid_evidence(self):
        """Regression: stop/control utterances cannot back requirements."""
        control = _message(1, control=True)
        preview = validate_domain_patch({
            "raw_patch": {"operations": [{
                "op": "add_item",
                "op_id": "bad",
                "item": {
                    "category": "context",
                    "content": "Should fail",
                    "source": "human",
                    "evidence_ids": [control.id],
                },
            }]},
            "base": Snapshot(items=(), messages=(control,), revision=0),
            "user_message": _message(2),
        })
        self.assertEqual(preview.rejected_operations[0].reason, "invalid_evidence")

    def test_verification_na_forbids_owner(self):
        item = _item(
            "x",
            category="context",
            content="Need X",
            source="ai",
            evidence=("m1",),
            verification="not_applicable",
            verification_owner="rd",
        )
        with self.assertRaises(OperationError) as ctx:
            check_fields(item, {"m1": _message(1)})
        self.assertEqual(ctx.exception.detail, "verification_owner_mismatch")

    def test_reported_verified_requires_evidence(self):
        item = _item(
            "x",
            category="context",
            content="Need X",
            source="human",
            evidence=("m1",),
            verification="reported_verified",
            verification_owner="rd",
            verification_evidence=(),
        )
        with self.assertRaises(OperationError) as ctx:
            check_fields(item, {"m1": _message(1)})
        self.assertEqual(ctx.exception.detail, "verification_evidence_mismatch")


class HighWaterInvariantTests(TestCase):
    """Invariant: human stance / reported verification need newer evidence support."""

    def test_stale_stance_evidence_cannot_reaffirm_adoption(self):
        item = _item(
            "a",
            category="decision",
            content="Daily",
            source="human",
            evidence=("m1",),
            stance="adopted",
            stance_evidence=("m1",),
            stance_hw=5,
        )
        preview = validate_domain_patch({
            "raw_patch": {"operations": [{
                "op": "revise_item",
                "op_id": "stale",
                "item_id": "a",
                "changes": {
                    "content": "Hourly",
                    "evidence_ids": ["m2"],
                    "stance": "adopted",
                    "stance_evidence_ids": ["m2"],
                    "verification": "not_applicable",
                    "verification_evidence_ids": [],
                    "verification_owner": None,
                },
                "reason": "change",
            }]},
            "base": Snapshot(
                items=(item,),
                messages=(_message(1), _message(2)),
                revision=1,
            ),
            "user_message": _message(2),
        })
        # m2.sequence is 2 <= stance_high_water 5
        self.assertEqual(preview.rejected_operations[0].reason, "no_new_support")
