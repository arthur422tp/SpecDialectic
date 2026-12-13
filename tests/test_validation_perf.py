"""Performance and correctness for domain patch validation hot paths."""

from time import perf_counter
from unittest import TestCase

from discovery.domain import RequirementItem
from discovery.state import Message, Snapshot
from discovery.validation import validate_domain_patch


def _item(index: int, *, content: str | None = None) -> RequirementItem:
    return RequirementItem(
        id=f"item-{index}",
        category="context",
        content=content or f"unique content {index}",
        source="ai",
        evidence_ids=("m0",),
        stance="not_applicable",
    )


def _state(items, operations):
    message = Message(id="m0", role="user", text="seed", sequence=0)
    return {
        "raw_patch": {"operations": operations},
        "base": Snapshot(items=tuple(items), messages=(message,), revision=1),
        "user_message": Message(id="m1", role="user", text="turn", sequence=1),
    }


class ValidationPerfTests(TestCase):
    def test_large_unique_add_batch_rejects_duplicates_and_stays_fast(self):
        n = 400
        items = [_item(i) for i in range(n)]
        # One true duplicate of item-0 plus many unique adds.
        operations = [
            {
                "op": "add_item",
                "op_id": "dup",
                "item": {
                    "category": "context",
                    "content": "unique content 0",
                    "source": "ai",
                    "evidence_ids": ["m1"],
                },
            },
            *[
                {
                    "op": "add_item",
                    "op_id": f"add-{i}",
                    "item": {
                        "category": "context",
                        "content": f"brand new {i}",
                        "source": "ai",
                        "evidence_ids": ["m1"],
                    },
                }
                for i in range(200)
            ],
        ]
        started = perf_counter()
        preview = validate_domain_patch(_state(items, operations))
        elapsed = perf_counter() - started
        self.assertEqual(preview.rejected_operations[0].reason, "duplicate_item")
        self.assertGreaterEqual(len(preview.applied_operations), 200)
        # Soft budget: catches accidental O(n²) regressions without tying to host load.
        self.assertLess(elapsed, 2.0)

    def test_revise_frees_old_content_signature(self):
        item = _item(0, content="Old title")
        other = _item(1, content="Other")
        operations = [
            {
                "op": "revise_item",
                "op_id": "move",
                "item_id": item.id,
                "changes": {
                    "content": "Moved title",
                    "evidence_ids": ["m1"],
                },
                "reason": "rename",
            },
            {
                "op": "add_item",
                "op_id": "reuse-old",
                "item": {
                    "category": "context",
                    "content": "Old title",
                    "source": "ai",
                    "evidence_ids": ["m1"],
                },
            },
        ]
        preview = validate_domain_patch(_state([item, other], operations))
        reasons = [entry.reason for entry in preview.rejected_operations]
        self.assertNotIn("duplicate_item", reasons)
        self.assertEqual({op.op_id for op in preview.applied_operations}, {"move", "reuse-old"})

    def test_corrupt_base_duplicate_still_blocks_readd_after_owner_moves(self):
        """If base already has two same signatures, moving one must not free the key."""
        first = _item(0, content="Same")
        second = _item(1, content="Same")
        operations = [
            {
                "op": "revise_item",
                "op_id": "move",
                "item_id": second.id,
                "changes": {"content": "Moved", "evidence_ids": ["m1"]},
                "reason": "rename",
            },
            {
                "op": "add_item",
                "op_id": "reuse",
                "item": {
                    "category": "context",
                    "content": "Same",
                    "source": "ai",
                    "evidence_ids": ["m1"],
                },
            },
        ]
        preview = validate_domain_patch(_state([first, second], operations))
        by_op = {entry.op_id: entry.reason for entry in preview.rejected_operations}
        self.assertEqual(by_op.get("reuse"), "duplicate_item")
        self.assertIn("move", {op.op_id for op in preview.applied_operations})
