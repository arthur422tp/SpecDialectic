"""P0a semantic items and the typed proposal format."""

from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1)
]
ItemCategory = Literal[
    "problem",
    "objective",
    "requirement",
    "constraint",
    "assumption",
    "decision",
    "open_question",
    "context",
]
Stance = Literal["not_applicable", "exploring", "proposed", "adopted", "rejected"]
STANCE_CATEGORIES = frozenset({"requirement", "constraint", "decision"})
HUMAN_STANCES = frozenset({"adopted", "rejected"})
Verification = Literal["not_applicable", "unverified", "reported_verified"]
VerificationOwner = Literal["pm", "rd", "external", "unknown"]


class DomainType(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class NewItemFields(DomainType):
    model_config = ConfigDict(json_schema_extra={
        "allOf": [{
            "if": {"properties": {"category": {"enum": sorted(STANCE_CATEGORIES)}}},
            "then": {
                "properties": {"stance": {"enum": [
                    stance for stance in get_args(Stance) if stance != "not_applicable"
                ]}},
                "required": ["stance"],
            },
            "else": {"properties": {"stance": {"const": "not_applicable"}}},
        }, {
            "if": {
                "properties": {"stance": {"enum": sorted(HUMAN_STANCES)}},
                "required": ["stance"],
            },
            "then": {
                "properties": {"stance_evidence_ids": {"minItems": 1}},
                "required": ["stance_evidence_ids"],
            },
            "else": {"properties": {"stance_evidence_ids": {"maxItems": 0}}},
        }],
    })

    category: ItemCategory
    content: Text
    source: Literal["human", "ai"]
    evidence_ids: Annotated[tuple[Text, ...], Field(min_length=1)]
    stance: Stance = "not_applicable"
    stance_evidence_ids: tuple[Text, ...] = ()
    verification: Verification = "not_applicable"
    verification_evidence_ids: tuple[Text, ...] = ()
    verification_owner: VerificationOwner | None = None
    verification_owner_label: Text | None = None
    decision_reason: Text | None = None
    decision_reason_evidence_ids: tuple[Text, ...] = ()


class RequirementItem(NewItemFields):
    id: str
    revision: int = 1
    stance_high_water: int = 0
    verification_high_water: int = 0


class AddItem(DomainType):
    op: Literal["add_item"]
    op_id: Text
    item: NewItemFields


class ReviseItem(DomainType):
    op: Literal["revise_item"]
    op_id: Text
    item_id: Text
    # Validate supplied fields against the complete post-image after merging.
    changes: dict[str, object]
    reason: Text
    correction: bool = False


class RejectItem(DomainType):
    op: Literal["reject_item"]
    op_id: Text
    item_id: Text
    evidence_ids: Annotated[tuple[Text, ...], Field(min_length=1)]
    reason: Text


Operation = Annotated[AddItem | ReviseItem | RejectItem, Field(discriminator="op")]


class RequirementPatch(DomainType):
    operations: tuple[Operation, ...]


class RejectedOperation(DomainType):
    index: int
    op_id: str | None
    reason: str
    detail: str | None = None


class AppliedOperation(DomainType):
    op_id: str
    item_id: str
    kind: Literal["add", "update", "correction", "reject", "noop"]
