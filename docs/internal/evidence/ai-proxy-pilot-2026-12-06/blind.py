import json
from pathlib import Path
from random import Random

root = Path(__file__).parent
keys = [(arm, case) for arm in ("a", "b", "br") for case in ("stock", "booking")]
Random(20261206).shuffle(keys)
packets = []
mapping = {}
for index, (arm, case) in enumerate(keys, 1):
    state = json.loads((root / f"{arm}-{case}.json").read_text())
    messages = []
    for message in state["snapshot"]["messages"]:
        if message["is_control"]:
            continue
        content = message["text"]
        if message["role"] == "assistant":
            content = content.split("\n\nSaved draft (revision ", 1)[0]
            content = content.removesuffix("\n\nPlease confirm this draft, or continue the discussion.")
        messages.append({"role": message["role"], "text": content})
    code = f"P{index}"
    packets.append({"id": code, "dialogue": messages})
    mapping[code] = {"arm": arm, "case": case}
(root / "blind-packets.json").write_text(json.dumps(packets, ensure_ascii=False, indent=2))
(root / "blind-mapping.json").write_text(json.dumps(mapping, indent=2))
