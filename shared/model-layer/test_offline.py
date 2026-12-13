"""Offline tests for mhp_llm + mhp_search (17 tests). No keys, no internet: a local stub
server answers in both the Anthropic and the OpenAI format.
Run:  python test_offline.py      (needs: anthropic, openai, requests)"""
import json, os, sys, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
SEEN = []


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _send(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200); self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):  # searxng
        self._send({"results": [{"url": "https://www.cms.gov/x", "title": "CMS", "content": "rule"}]})

    def _sse(self, events):
        self.send_response(200); self.send_header("content-type", "text/event-stream")
        self.send_header("cache-control", "no-cache"); self.end_headers()
        for name, data in events:
            line = (f"event: {name}\n" if name else "") + f"data: {data if isinstance(data, str) else json.dumps(data)}\n\n"
            self.wfile.write(line.encode()); self.wfile.flush()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        SEEN.append((self.path, body))
        if body.get("stream") and self.path.endswith("/messages"):
            msg = {"id": "m1", "type": "message", "role": "assistant", "model": body["model"], "content": [],
                   "stop_reason": None, "stop_sequence": None,
                   "usage": {"input_tokens": 1000, "output_tokens": 1, "cache_read_input_tokens": 0,
                             "cache_creation_input_tokens": 0}}
            ev = [("message_start", {"type": "message_start", "message": msg}),
                  ("content_block_start", {"type": "content_block_start", "index": 0,
                                           "content_block": {"type": "text", "text": ""}})]
            for piece in ("Your appointment ", "is booked."):
                ev.append(("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                   "delta": {"type": "text_delta", "text": piece}}))
            ev += [("content_block_stop", {"type": "content_block_stop", "index": 0}),
                   ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                                      "usage": {"output_tokens": 100}}),
                   ("message_stop", {"type": "message_stop"})]
            return self._sse(ev)
        if body.get("stream"):
            base = {"id": "c", "object": "chat.completion.chunk", "created": 0, "model": body["model"]}
            chunks = [dict(base, choices=[{"index": 0, "delta": {"role": "assistant", "content": "Hola "}, "finish_reason": None}]),
                      dict(base, choices=[{"index": 0, "delta": {"content": "amigo"}, "finish_reason": None}]),
                      dict(base, choices=[{"index": 0, "delta": {"tool_calls": [{"index": 0, "id": "c9", "type": "function",
                           "function": {"name": "find_patient", "arguments": "{\"name\": "}}]}, "finish_reason": None}]),
                      dict(base, choices=[{"index": 0, "delta": {"tool_calls": [{"index": 0, "function": {"arguments": "\"Ana\"}"}}]},
                                           "finish_reason": "tool_calls"}]),
                      dict(base, choices=[], usage={"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100})]
            return self._sse([(None, c) for c in chunks] + [(None, "[DONE]")])
        if self.path.endswith("/messages"):
            tool = bool(body.get("tools"))
            content = ([{"type": "tool_use", "id": "tu1", "name": "find_patient", "input": {"name": "Ana"}}]
                       if tool else [{"type": "text", "text": "hello"}])
            self._send({"id": "m1", "type": "message", "role": "assistant", "model": body["model"],
                        "content": content, "stop_reason": "tool_use" if tool else "end_turn",
                        "stop_sequence": None,
                        "usage": {"input_tokens": 1000, "output_tokens": 100,
                                  "cache_read_input_tokens": 500,
                                  "cache_creation_input_tokens": 400 if "1h" in json.dumps(body) else 0,
                                  "cache_creation": {"ephemeral_5m_input_tokens": 0,
                                                     "ephemeral_1h_input_tokens": 400 if "1h" in json.dumps(body) else 0}}})
        else:
            tool = bool(body.get("tools"))
            msg = {"role": "assistant", "content": None if tool else "hola"}
            if tool:
                msg["tool_calls"] = [{"id": "c1", "type": "function",
                                      "function": {"name": "find_patient", "arguments": "{\"name\": \"Ana\"}"}}]
            usage = {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100,
                     "prompt_tokens_details": {"cached_tokens": 200}}
            if "or" in self.path:
                usage["cost"] = 0.0123
            self._send({"id": "c", "object": "chat.completion", "created": 0, "model": body["model"],
                        "choices": [{"index": 0, "message": msg,
                                     "finish_reason": "tool_calls" if tool else "stop"}], "usage": usage})


srv = HTTPServer(("127.0.0.1", 0), Stub)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}"

for k in list(os.environ):
    if k.startswith(("MHP_", "ANTHROPIC_", "OPENROUTER_", "OPENAI_", "AWS_", "BRAVE_", "TAVILY_", "SEARXNG_")):
        del os.environ[k]
os.environ.update({
    "ANTHROPIC_API_KEY": "test", "ANTHROPIC_BASE_URL": URL,
    "MHP_ENDPOINT_CHEAP_BASE_URL": URL + "/v1", "MHP_ENDPOINT_CHEAP_API_KEY": "test",
    "MHP_ENDPOINT_OR_BASE_URL": URL + "/or/v1", "MHP_ENDPOINT_OR_API_KEY": "test",
})
CSV = Path(__file__).parent / "_test_models.csv"
CSV.write_text((Path(__file__).parent / "models.csv").read_text()
               + "cheap:chat-model,1.00,2.00,,no,yes,test\nor:*,reported,reported,,no,yes,test\nnoprice:x,,,,no,no,\n")
os.environ["MHP_MODELS_CSV"] = str(CSV)

import mhp_llm as L
import mhp_search as S

TOOLS = [{"name": "find_patient", "description": "look up", "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}}}]


class T(unittest.TestCase):
    def test_roles_and_refs(self):
        self.assertEqual(L.resolve("default"), "anthropic:claude-sonnet-5-5")
        self.assertEqual(L.resolve("claude-haiku-5-5"), "anthropic:claude-haiku-5-5")
        os.environ["MHP_MODEL_JUDGE"] = "openai:gpt-x"
        self.assertEqual(L.resolve("judge"), "openai:gpt-x")
        del os.environ["MHP_MODEL_JUDGE"]

    def test_anthropic_text_cost_and_cache(self):
        r = L.chat("default", system="be brief", cache_system=True,
                   messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(r.text, "hello"); self.assertEqual(r.stop_reason, "end_turn")
        # 1000*2 + 100*10 + 500*0.10 = 3050 / 1e6
        self.assertAlmostEqual(r.usage.cost_usd, 0.00305)
        self.assertEqual(SEEN[-1][1]["system"][0]["cache_control"], {"type": "ephemeral"})

    def test_cache_breakpoints(self):
        msgs = [{"role": "user", "content": "hi"}]
        L.chat("default", system="sys", tools=TOOLS, messages=msgs)
        body = SEEN[-1][1]
        self.assertEqual(body["tools"][-1]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(body["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(body["messages"][-1]["content"][-1]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(msgs, [{"role": "user", "content": "hi"}])          # caller's list untouched
        self.assertNotIn("cache_control", TOOLS[-1])
        L.chat("default", system="sys", messages=msgs, cache=None)
        self.assertEqual(SEEN[-1][1]["system"], "sys")
        # caller already used 3 markers -> only 1 left (goes to system), never more than 4
        own = [{"role": "user", "content": [{"type": "text", "text": f"p{i}", "cache_control": {"type": "ephemeral"}}
                                             for i in range(3)]}]
        L.chat("default", system="sys", tools=TOOLS, messages=own)
        b = json.dumps(SEEN[-1][1]); self.assertEqual(b.count("cache_control"), 4)

    def test_cache_1h_cost(self):
        r = L.chat("default", system="sys", messages=[{"role": "user", "content": "hi"}], cache="1h")
        self.assertEqual(SEEN[-1][1]["system"][0]["cache_control"], {"type": "ephemeral", "ttl": "1h"})
        # 1000*2 + 100*10 + 500*0.10 + 400 written at 1h = 400*2*2 = 1600 -> 4650 / 1e6
        self.assertAlmostEqual(r.usage.cost_usd, 0.00465)
        self.assertEqual(r.usage.cache_write_1h_tokens, 400)
        with self.assertRaises(L.ConfigError): L.chat("default", messages=[{"role": "user", "content": "x"}], cache="2h")

    def test_openai_gets_no_cache_markers(self):
        L.chat("cheap:chat-model", system="sys", tools=TOOLS,
               messages=[{"role": "user", "content": [{"type": "text", "text": "x", "cache_control": {"type": "ephemeral"}}]}])
        self.assertNotIn("cache_control", json.dumps(SEEN[-1][1]))

    def test_anthropic_tools(self):
        r = L.chat("anthropic:claude-haiku-5-5", tools=TOOLS, messages=[{"role": "user", "content": "book"}])
        self.assertEqual(r.stop_reason, "tool_use"); self.assertEqual(r.tool_calls[0]["input"], {"name": "Ana"})

    def test_openai_format_roundtrip(self):
        msgs = [{"role": "user", "content": "book"},
                {"role": "assistant", "content": [{"type": "text", "text": "ok"},
                 {"type": "tool_use", "id": "c0", "name": "find_patient", "input": {"name": "Ana"}}]},
                {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c0", "content": "found"}]}]
        r = L.chat("cheap:chat-model", system="sys", tools=TOOLS, messages=msgs)
        sent = SEEN[-1][1]
        self.assertEqual(sent["messages"][0], {"role": "system", "content": "sys"})
        self.assertEqual(sent["messages"][2]["tool_calls"][0]["function"]["name"], "find_patient")
        self.assertEqual(sent["messages"][3], {"role": "tool", "tool_call_id": "c0", "content": "found"})
        self.assertEqual(sent["tools"][0]["function"]["parameters"]["type"], "object")
        self.assertEqual(r.stop_reason, "tool_use"); self.assertEqual(r.tool_calls[0]["input"], {"name": "Ana"})
        # 800 fresh*1 + 200 cached*1 (no cache price -> input price) + 100*2 = 1200 / 1e6
        self.assertAlmostEqual(r.usage.cost_usd, 0.0012)
        self.assertEqual(r.usage.model, "cheap:chat-model")

    def test_effort(self):
        r = L.chat("fast", effort="low", messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(SEEN[-1][1]["output_config"], {"effort": "low"}); self.assertTrue(r.effort_applied)
        r = L.chat("cheap:chat-model", effort="low", messages=[{"role": "user", "content": "hi"}])
        self.assertNotIn("reasoning", SEEN[-1][1]); self.assertFalse(r.effort_applied)
        r = L.chat("default", messages=[{"role": "user", "content": "hi"}])
        self.assertNotIn("output_config", SEEN[-1][1])
        with self.assertRaises(L.ConfigError): L.chat("default", effort="turbo", messages=[{"role": "user", "content": "hi"}])

    def test_client_reused(self):
        ep = L.endpoint("anthropic")
        self.assertIs(L._client(ep), L._client(ep))
        self.assertIsNot(L._client(ep), L._client(L.endpoint("cheap")))

    def test_thinking_off(self):
        r = L.chat("fast", thinking="off", messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(SEEN[-1][1]["thinking"], {"type": "disabled"}); self.assertTrue(r.thinking_applied)
        r = L.chat("default", thinking="off", messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(SEEN[-1][1]["thinking"], {"type": "between_tools"})
        r = L.chat("judge", thinking="off", messages=[{"role": "user", "content": "hi"}])
        self.assertNotIn("thinking", SEEN[-1][1]); self.assertFalse(r.thinking_applied)
        L.chat("default", messages=[{"role": "user", "content": "hi"}])
        self.assertNotIn("thinking", SEEN[-1][1])
        n = len(SEEN)
        with self.assertRaises(L.ConfigError):
            L.chat("fast", thinking="off", effort="max", messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(len(SEEN), n)                      # refused before any call
        r = L.chat("cheap:chat-model", thinking="off", messages=[{"role": "user", "content": "hi"}])
        self.assertNotIn("thinking", SEEN[-1][1]); self.assertFalse(r.thinking_applied)

    def test_stream_anthropic(self):
        got = []
        r = L.chat("fast", on_text=got.append, messages=[{"role": "user", "content": "book it"}])
        self.assertEqual(got, ["Your appointment ", "is booked."])
        self.assertEqual(r.text, "Your appointment is booked."); self.assertEqual(r.stop_reason, "end_turn")
        self.assertEqual(r.usage.output_tokens, 100); self.assertIsNotNone(r.first_text_ms)
        self.assertGreater(r.usage.cost_usd, 0)

    def test_stream_openai_with_tool(self):
        got = []
        r = L.chat("cheap:chat-model", tools=TOOLS, on_text=got.append, messages=[{"role": "user", "content": "x"}])
        self.assertEqual("".join(got), "Hola amigo")
        self.assertEqual(r.tool_calls[0]["input"], {"name": "Ana"}); self.assertEqual(r.stop_reason, "tool_use")
        self.assertTrue(SEEN[-1][1]["stream_options"]["include_usage"])
        self.assertAlmostEqual(r.usage.cost_usd, (1000 * 1 + 100 * 2) / 1e6)

    def test_reported_cost(self):
        r = L.chat("or:any/model", messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(r.text, "hola"); self.assertAlmostEqual(r.usage.cost_usd, 0.0123)

    def test_refusals(self):
        with self.assertRaises(L.UnpricedModel): L.chat("noprice:x", messages=[{"role": "user", "content": "hi"}])
        with self.assertRaises(L.UnpricedModel): L.chat("cheap:other", messages=[{"role": "user", "content": "hi"}])
        img = [{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AA=="}}]}]
        with self.assertRaises(L.CapabilityError): L.chat("cheap:chat-model", messages=img)
        with self.assertRaises(L.NoCredentials): L.chat("bedrock:global.anthropic.claude-sonnet-5-5", messages=[{"role": "user", "content": "hi"}])
        with self.assertRaises(L.ConfigError): L.endpoint("nowhere")
        self.assertFalse(L.has_credentials("bedrock:global.anthropic.claude-sonnet-5-5"))

    def test_image_translation(self):
        img = [{"role": "user", "content": [{"type": "text", "text": "read"},
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AA=="}}]}]
        out = L.to_openai_messages(img, None)
        self.assertEqual(out[0]["content"][1]["image_url"]["url"], "data:image/png;base64,AA==")

    def test_load_env(self):
        p = Path(__file__).parent / "_test.env"
        p.write_text("# c\nMHP_TEST_X=1\nANTHROPIC_API_KEY=other\nEMPTY=\n")
        self.assertTrue(L.load_env(p)); p.unlink()
        self.assertEqual(os.environ["MHP_TEST_X"], "1")
        self.assertEqual(os.environ["ANTHROPIC_API_KEY"], "test")   # never overwrites
        self.assertNotIn("EMPTY", os.environ)

    def test_search_searxng(self):
        os.environ["MHP_SEARCH_PROVIDER"] = "searxng"; os.environ["SEARXNG_URL"] = URL
        r = S.search("opps 2027")
        self.assertEqual(r.hits[0].url, "https://www.cms.gov/x"); self.assertEqual(r.cost_usd, 0.0)
        os.environ["MHP_SEARCH_PROVIDER"] = "brave"
        with self.assertRaises(S.SearchError): S.search("x")


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        CSV.unlink(missing_ok=True)
