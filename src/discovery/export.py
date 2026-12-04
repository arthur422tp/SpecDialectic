"""Render an exploration draft from committed state."""

import re
from html import escape

from .domain import RequirementItem
from .state import Snapshot


STATUS_LABELS = {
    "exploring": "Exploration in progress",
    "paused": "Paused",
    "awaiting_confirmation": "Awaiting requester confirmation",
    "completed": "Confirmed by requester",
}

SECTIONS = (
    ("problem", "Problem"),
    ("objective", "Objectives"),
    ("requirement", "Requirements, scope and acceptance"),
    ("constraint", "Constraints and exclusions"),
    ("context", "Context and data"),
    ("assumption", "Assumptions"),
    ("decision", "Decisions and alternatives"),
    ("open_question", "Open questions"),
)


def plain(text: str) -> str:
    text = escape(" ".join(text.split()), quote=False)
    return re.sub(r"([\\`*_\[\]~!|])", r"\\\1", text)


def render_transcript(snapshot: Snapshot) -> str:
    lines = ["# Discovery transcript", ""]
    for message in snapshot.messages:
        if not message.is_control:
            role = "Requester" if message.role == "user" else "Assistant"
            lines.extend((f"## {role}", "", plain(message.text), ""))
    return "\n".join(lines)


def render_draft(snapshot: Snapshot) -> str:
    lines = [
        "# Requirement exploration draft", "",
        f"Draft revision: {snapshot.revision}  ",
        f"Discussion status: {STATUS_LABELS[snapshot.status]}", "",
    ]
    cited = set()
    for category, title in SECTIONS:
        lines.extend((f"## {title}", ""))
        items = [
            item for item in snapshot.items
            if isinstance(item, RequirementItem) and item.category == category
        ]
        if not items:
            lines.extend(("Unknown. No entry recorded.", ""))
            continue
        for item in items:
            lines.append(f"- {plain(item.content)}")
            stance = item.stance.replace("_", " ")
            if item.stance != "not_applicable":
                lines.append(f"  - Decision state: {stance}")
            if item.verification != "not_applicable" or item.category == "open_question":
                verification = (
                    "Reported verified" if item.verification == "reported_verified"
                    else "Unverified"
                )
                owner = (item.verification_owner or "unknown").upper()
                if item.verification_owner_label:
                    owner = plain(item.verification_owner_label)
                lines.append(f"  - Verification: {verification}. Owner: {owner}.")
            if item.decision_reason:
                lines.append(f"  - Requester's reason: {plain(item.decision_reason)}")
            elif item.category == "decision":
                lines.append("  - Requester's reason: unknown.")
            for label, ids in (
                ("Source", item.evidence_ids),
                ("Decision evidence", item.stance_evidence_ids),
                ("Verification evidence", item.verification_evidence_ids),
                ("Reason evidence", item.decision_reason_evidence_ids),
            ):
                if ids:
                    cited.update(ids)
                    references = ", ".join(f"`{plain(ref)}`" for ref in ids)
                    lines.append(f"  - {label}: {references}")
        lines.append("")

    notes = [item for item in snapshot.items if isinstance(item, str)]
    if notes:
        lines.extend(("## Notes", "", *(f"- {plain(item)}" for item in notes), ""))
    if cited:
        lines.extend(("## Source messages", ""))
        for message in snapshot.messages:
            if message.id in cited:
                lines.append(f"- `{plain(message.id)}` ({message.role}): {plain(message.text)}")
        lines.append("")
    return "\n".join(lines)
