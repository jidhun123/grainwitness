"""Optional offline round trip with google-adk==2.17.1."""

from pathlib import Path

from google.adk.events import Event

from grainwitness import load
from gw_trace import assess

root = Path(__file__).parent
event = Event.model_validate_json((root / "event.json").read_text())
calls = event.get_function_calls()
case = load(root / "orders.json")
if len(calls) != 1 or calls[0].args["sql"] != case["candidate"]:
    raise ValueError("unexpected call")
result = assess(case, event.model_dump(mode="json", by_alias=True, exclude_none=True))
if result["outcome"] != "fail" or result["evidence"]["rows"] != 3:
    raise ValueError(result)
print("Verified ADK event and three-row counterexample")
