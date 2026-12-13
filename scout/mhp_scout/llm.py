"""Scout's thin wrapper over mhp_llm (the shared, provider-agnostic layer).
Structured answers come back through an ordinary function tool ("submit"), which every
provider supports; no provider-only features are used."""
import json
import re

from . import mhp_llm
from .costs import CostMeter


class BadModelOutput(Exception):
    pass


def json_call(meter: CostMeter, step: str, model: str, system: str, user: str, schema: dict,
              max_tokens: int = 12000, effort: str | None = None, context: str | None = None) -> dict:
    """`context`: optional text that repeats across several calls (e.g. the question and sub-questions for
    every page). It goes first in the message with its own cache marker; `user` (what changes) goes last."""
    tool = {"name": "submit", "description": "Submit your answer in the required structure.",
            "input_schema": schema}
    sys = system + "\n\nGive your answer by calling the submit tool exactly once. Do not answer in plain text."
    required = schema.get("required", [])
    ok = lambda d: isinstance(d, dict) and all(k in d for k in required)
    def msg(text: str) -> list[dict]:
        if not context:
            return [{"role": "user", "content": text}]
        return [{"role": "user", "content": [
            {"type": "text", "text": context, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": text}]}]

    messages = msg(user)
    for attempt in range(2):
        r = mhp_llm.chat(model, system=sys, messages=messages, tools=[tool], max_tokens=max_tokens,
                         cache="5m", effort=effort)   # fixed system + tool first, user text last
        meter.record_model(step, r.usage)
        for call in r.tool_calls:
            if call["name"] == "submit" and ok(call["input"]):
                return call["input"]
        m = re.search(r"\{.*\}", r.text or "", re.S)       # some models answer in text anyway
        if m:
            try:
                d = json.loads(m.group(0))
                if ok(d):
                    return d
            except json.JSONDecodeError:
                pass
        if r.stop_reason == "max_tokens":
            raise BadModelOutput(f"{step}: output cut off at max_tokens")
        messages = msg(user + "\n\nReminder: call the submit tool with your answer.")
    raise BadModelOutput(f"{step}: model did not return the required structure")
