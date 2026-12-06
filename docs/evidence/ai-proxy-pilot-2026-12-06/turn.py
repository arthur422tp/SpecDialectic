import argparse
import json
import os
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import TypeAdapter

from discovery.evaluation import LunaBudget
from discovery.llm import ChatCompletionsModel
from discovery.runner import ARM_BUILDERS, turn_fields
from discovery.state import Session

parser = argparse.ArgumentParser()
parser.add_argument("arm", choices=ARM_BUILDERS)
parser.add_argument("case", choices=("stock", "booking"))
parser.add_argument("text")
args = parser.parse_args()
root = Path(__file__).parent
adapter = TypeAdapter(Session)
prefix = root / f"{args.arm}-{args.case}"
state = prefix.with_suffix(".json")
fs = root / f"{args.arm}-cost.json"
endpoint = os.environ["DISCOVERY_MODEL_ENDPOINT"]
assert urlsplit(endpoint).netloc == "api.openai.com"
assert os.environ["DISCOVERY_MODEL_NAME"] == "gpt-6-luna"
provider = ChatCompletionsModel(endpoint, "gpt-6-luna", api_key=os.environ["DISCOVERY_MODEL_API_KEY"],
                                timeout=45, max_completion_tokens=LunaBudget.OUTPUT_LIMIT)
budget = LunaBudget(provider.complete, Decimal(".33"))
if fs.exists():
    budget.reserved = Decimal(fs.read_text())

def complete(prompt, context):
    def audit(event, **fields):
        with prefix.with_suffix(".provider.jsonl").open("a") as out:
            print(json.dumps({"event": event, **fields}), file=out)
    try:
        return budget(prompt, context, audit=audit)
    finally:
        fs.write_text(str(budget.reserved))

graph = ARM_BUILDERS[args.arm](complete)
key = f"{args.arm}-{args.case}"
if state.exists():
    graph.restore_session(key, adapter.validate_json(state.read_bytes()))
before = graph.export_snapshot(key)
if args.text == "/confirm":
    graph.confirm(key, before.recommendation)
    state.write_bytes(adapter.dump_json(graph.export_session(key)))
    print("Draft confirmed.")
else:
    result = graph.turn(key, command="stop") if args.text == "/stop" else graph.turn(key, args.text)
    state.write_bytes(adapter.dump_json(graph.export_session(key)))
    with prefix.with_suffix(".turns.jsonl").open("a") as out:
        print(json.dumps(turn_fields(before, result), ensure_ascii=False), file=out)
    print(result.response.split("\n\nSaved draft")[0])
    print("STATUS:", result.snapshot.status, "ERROR:", result.error)
