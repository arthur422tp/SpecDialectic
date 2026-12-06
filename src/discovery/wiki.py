"""Read-only session projections and OKF bundles for scoped knowledge."""

import io
import json
from zipfile import ZIP_DEFLATED, ZipFile

from .export import plain, render_draft


def okf_bundle(title, concepts):
    output = io.BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        index = ['---', 'okf_version: "0.3"', f"title: {json.dumps(title, ensure_ascii=False)}",
                 '---', '', '# 知識庫', '']
        for filename, (kind, label, body) in concepts.items():
            index.append(f"- [{plain(label)}]({filename})")
            metadata = f"type: {json.dumps(kind)}\ntitle: {json.dumps(label, ensure_ascii=False)}"
            archive.writestr(filename, f"---\n{metadata}\n---\n\n{body}\n")
        archive.writestr("index.md", "\n".join(index) + "\n")
    return output.getvalue()


def session_wiki(snapshot, handoff):
    sections = [
        ("已採納", [entry.content for entry in snapshot.items if entry.stance == "adopted"]),
        ("待決定", [entry.content for entry in snapshot.items if entry.stance in ("proposed", "exploring")]),
        ("待驗證", [entry.content for entry in snapshot.items if entry.category == "open_question"
                    or entry.verification == "unverified"]),
        ("目標與背景", [entry.content for entry in snapshot.items if entry.category in ("problem", "objective", "context")
                       and entry.stance == "not_applicable" and entry.verification != "unverified"]),
    ]
    preview = "\n\n".join(
        title + "\n" + "\n".join(f"• {item}" for item in items)
        for title, items in sections if items
    )
    concepts = {"discovery.md": ("Discovery Draft", "需求與證據", render_draft(snapshot))}
    if handoff and handoff["reply"]:
        reply = handoff["reply"]
        preview += ("\n\n" if preview else "") + f"RD 回覆（送審版本 {handoff['submitted_revision']}）\n{reply}"
        disposition = {"accepted": "已採納", "returned": "已退回"}.get(handoff["decision"], "尚待需求方決定")
        concepts["rd-review.md"] = ("Technical Review", "RD 回覆", (
            f"送審版本 {handoff['submitted_revision']} · {disposition}\n\n"
            f"{plain(reply)}"
        ))
    return preview, concepts
