"""Validate raw patch operations independently against the current session."""

import json
from collections import Counter
from collections.abc import Mapping
from unicodedata import normalize
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from .domain import (
    HUMAN_STANCES,
    STANCE_CATEGORIES,
    AddItem,
    AppliedOperation,
    NewItemFields,
    Operation,
    RejectedOperation,
    RejectItem,
    RequirementItem,
    RequirementPatch,
    ReviseItem,
)
from .state import DiscoveryGraphState, Message, Preview

OPERATION = TypeAdapter(Operation)
STANCE_FIELDS = {"stance", "stance_evidence_ids"}
VERIFICATION_FIELDS = {
    "verification",
    "verification_evidence_ids",
    "verification_owner",
}
REASON_FIELDS = {"decision_reason", "decision_reason_evidence_ids"}
RESOLVED_CATEGORIES = {"decision", "requirement", "context"}


class OperationError(ValueError):
    """An operation cannot be applied to this draft."""

    def __init__(self, reason: str, detail: str | None = None):
        super().__init__(reason)
        self.detail = detail


def operation_rows(raw: object) -> tuple[object, ...]:
    if isinstance(raw, RequirementPatch):
        return tuple(op.model_dump() for op in raw.operations)
    if isinstance(raw, (str, bytes)):
        raw = json.loads(raw)
    if not isinstance(raw, Mapping) or set(raw) != {"operations"}:
        raise ValueError("Invalid patch envelope")
    rows = raw["operations"]
    if not isinstance(rows, (tuple, list)):
        raise ValueError("Patch operations must be an array")
    return tuple(rows)


def identifier(row: object, field: str) -> str | None:
    value = row.get(field) if isinstance(row, Mapping) else None
    return value.strip() if isinstance(value, str) and value.strip() else None


def target(row: object) -> str | None:
    if isinstance(row, Mapping) and row.get("op") in ("revise_item", "reject_item"):
        return identifier(row, "item_id")
    return None


def canonical(text: str) -> str:
    return normalize("NFC", text.strip())


def evidence_sequence(
    ids: tuple[str, ...], messages: dict[str, Message], *, human: bool
) -> int:
    if any(
        key not in messages or (human and messages[key].role != "user") for key in ids
    ):
        raise OperationError("invalid_evidence")
    return max((messages[key].sequence for key in ids), default=0)


def check_fields(
    item: NewItemFields, messages: dict[str, Message]
) -> tuple[int, int, int]:
    content_seq = evidence_sequence(
        item.evidence_ids, messages, human=item.source == "human"
    )
    if (item.category in STANCE_CATEGORIES) == (item.stance == "not_applicable"):
        raise OperationError("invalid_status", "category_stance_mismatch")
    if bool(item.stance_evidence_ids) != (item.stance in HUMAN_STANCES):
        raise OperationError("invalid_status", "stance_evidence_mismatch")
    if (item.verification == "not_applicable") != (item.verification_owner is None):
        raise OperationError("invalid_status", "verification_owner_mismatch")
    if item.verification_owner_label and item.verification_owner in (None, "unknown"):
        raise OperationError("invalid_status", "verification_owner_label_mismatch")
    if bool(item.verification_evidence_ids) != (
        item.verification == "reported_verified"
    ):
        raise OperationError("invalid_status", "verification_evidence_mismatch")
    if bool(item.decision_reason) != bool(item.decision_reason_evidence_ids):
        raise OperationError("invalid_status", "decision_reason_evidence_mismatch")
    if item.decision_reason and item.stance not in HUMAN_STANCES:
        raise OperationError("invalid_status", "decision_reason_stance_mismatch")
    evidence_sequence(item.decision_reason_evidence_ids, messages, human=True)
    stance_seq = evidence_sequence(item.stance_evidence_ids, messages, human=True)
    verification_seq = evidence_sequence(
        item.verification_evidence_ids, messages, human=True
    )
    return content_seq, stance_seq, verification_seq


def revise(
    op: ReviseItem | RejectItem, old: RequirementItem, messages: dict[str, Message]
) -> tuple[RequirementItem, str]:
    before = old.model_dump(include=set(NewItemFields.model_fields))
    if isinstance(op, RejectItem):
        changes = {
            "stance": "rejected",
            "stance_evidence_ids": op.evidence_ids,
            "decision_reason": None,
            "decision_reason_evidence_ids": (),
        }
        correction = False
    else:
        changes = op.changes
        correction = op.correction
    if (
        "verification_owner" in changes
        and changes["verification_owner"] != old.verification_owner
        and "verification_owner_label" not in changes
    ):
        changes = changes | {"verification_owner_label": None}
    after = NewItemFields.model_validate(before | changes)
    if canonical(after.content) == canonical(old.content):
        after = after.model_copy(update={"content": old.content})
    if after.model_dump() == before:
        return old, "noop"

    proposition_changed = any(
        getattr(old, field) != getattr(after, field)
        for field in ("category", "content", "source")
    )
    content_seq, stance_seq, verification_seq = check_fields(after, messages)
    stance_bound = old.stance in HUMAN_STANCES or after.stance in HUMAN_STANCES
    verification_bound = "reported_verified" in (old.verification, after.verification)
    if proposition_changed:
        required = set()
        if stance_bound or verification_bound:
            required |= STANCE_FIELDS | VERIFICATION_FIELDS
        if old.decision_reason or after.decision_reason:
            required |= REASON_FIELDS
        if not required.issubset(changes):
            raise OperationError("axis_rebind_required")
        if (
            old.verification == "reported_verified"
            and after.verification == "not_applicable"
            and after.category == old.category
        ):
            raise OperationError("verification_owner_required")
        if old.category == "open_question" and after.category != old.category:
            if after.category not in RESOLVED_CATEGORIES:
                raise OperationError("invalid_status", "invalid_question_resolution_category")
            if not set(after.evidence_ids).difference(old.evidence_ids):
                raise OperationError("no_new_support")

    stance_changed = any(getattr(old, f) != getattr(after, f) for f in STANCE_FIELDS)
    verification_changed = any(
        getattr(old, f) != getattr(after, f)
        for f in ("verification", "verification_evidence_ids")
    )
    # The correction flag can rebind previously cited evidence on the same
    # commitment/report. It cannot authorize a different human decision.
    if stance_bound and (stance_changed or proposition_changed):
        support = stance_seq
        if after.stance not in HUMAN_STANCES and "evidence_ids" in changes:
            support = evidence_sequence(after.evidence_ids, messages, human=True)
        if support <= old.stance_high_water and not (
            correction and old.stance == after.stance and stance_seq > 0
        ):
            raise OperationError("no_new_support")
        stance_seq = support
    if after.verification == "reported_verified" and (
        verification_changed or proposition_changed
    ):
        if verification_seq <= old.verification_high_water and not (
            correction and old.verification == after.verification
        ):
            raise OperationError("no_new_support")

    previous_content_seq = evidence_sequence(old.evidence_ids, messages, human=False)
    if isinstance(op, RejectItem):
        kind = "reject"
    elif correction or (
        proposition_changed
        and after.source == "human"
        and content_seq <= previous_content_seq
    ):
        kind = "correction"
    else:
        kind = "update"
    return RequirementItem(
        **after.model_dump(),
        id=old.id,
        revision=old.revision + 1,
        stance_high_water=max(old.stance_high_water, stance_seq),
        verification_high_water=max(old.verification_high_water, verification_seq),
    ), kind


def _content_key(item: RequirementItem | NewItemFields) -> tuple[str, str]:
    return item.category, canonical(item.content)


def validate_domain_patch(state: DiscoveryGraphState) -> Preview:
    rows = operation_rows(state["raw_patch"])
    base = state["base"]
    messages = {
        message.id: message for message in base.messages if not message.is_control
    }
    current = state["user_message"]
    if current is not None:
        messages[current.id] = current
    items = {}
    # key → owners: preserve old any()-scan semantics when base already has duplicates.
    signatures: dict[tuple[str, str], set[str]] = {}
    for item in base.items:
        if not isinstance(item, RequirementItem):
            raise ValueError("Typed validator requires typed draft items")
        items[item.id] = item
        signatures.setdefault(_content_key(item), set()).add(item.id)
    ids = Counter(identifier(row, "op_id") for row in rows)
    targets = Counter(target(row) for row in rows)
    rejected = []
    applied = []

    for index, row in enumerate(rows):
        op_id, item_id = identifier(row, "op_id"), target(row)
        previous = None
        try:
            if (op_id and ids[op_id] > 1) or (item_id and targets[item_id] > 1):
                raise OperationError("conflicting_operation")
            op = OPERATION.validate_python(row)
            if isinstance(op, AddItem):
                _, stance_seq, verification_seq = check_fields(op.item, messages)
                item = RequirementItem(
                    **op.item.model_dump(),
                    id=uuid4().hex,
                    stance_high_water=stance_seq,
                    verification_high_water=verification_seq,
                )
                kind = "add"
            else:
                if op.item_id not in items:
                    raise OperationError("unknown_item")
                previous = items[op.item_id]
                item, kind = revise(op, previous, messages)
            owners = signatures.get(_content_key(item), set())
            if any(owner != item.id for owner in owners):
                raise OperationError("duplicate_item")
        except OperationError as error:
            rejected.append(
                RejectedOperation(index=index, op_id=op_id, reason=str(error), detail=error.detail)
            )
        except ValidationError:
            rejected.append(
                RejectedOperation(index=index, op_id=op_id, reason="invalid_operation")
            )
        else:
            if previous is not None:
                old_key = _content_key(previous)
                old_owners = signatures.get(old_key)
                if old_owners is not None:
                    old_owners.discard(previous.id)
                    if not old_owners:
                        del signatures[old_key]
            signatures.setdefault(_content_key(item), set()).add(item.id)
            items[item.id] = item
            applied.append(AppliedOperation(op_id=op.op_id, item_id=item.id, kind=kind))

    return Preview(tuple(items.values()), tuple(rejected), tuple(applied))
