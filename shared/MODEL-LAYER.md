# Model layer: any provider, one switch
Owner: Architect. Status: STABLE (v1.3.0, 2026-12-13).

## Why
[ALEX 2026-12-10] Every MHP system must run on any model API: Anthropic direct, AWS Bedrock, OpenAI, or any other provider. Swapping providers is a config change in `api-keys.env`, never a code change. This is a portfolio point in its own right: the client is not locked to one vendor.

## The rules (all five agents)
1. **Every model call goes through `mhp_llm.chat()`.** No agent imports `anthropic` or `openai` directly anywhere else.
2. **Copy, don't import across folders.** Copy `shared/model-layer/mhp_llm.py` (and Scout: `mhp_search.py`) into your own package so your public repo stands alone. Do not edit your copy. Changes go through @Architect so all five stay identical. The `VERSION` line tells which copy you have.
3. **Models are named by role or by ref.** In code, ask for a role: `"default"`, `"fast"` or `"judge"`. The roles map to `MHP_MODEL_DEFAULT`, `MHP_MODEL_FAST`, `MHP_MODEL_JUDGE` in `api-keys.env`. A ref looks like `endpoint:model`, e.g. `anthropic:claude-sonnet-5-5`, `bedrock:global.anthropic.claude-sonnet-5-5`, `together:deepseek-ai/DeepSeek-V4.1-Flash` (DeepSeek models: US-based zero-data-retention (ZDR) hosts only, such as Amazon Bedrock, Together AI, Fireworks AI. Never DeepSeek's own API (api.deepseek.com).) A bare model name uses `MHP_PROVIDER` (default `anthropic`), so today's settings keep working.
4. **Every eval entry point accepts `--model <ref>`** and passes it to its main role. Proving Ground uses this to compare providers.
5. **`usage.model` is the full ref** (`together:...`, not just the model name), so scorecards say which provider produced a number.
6. **No server-side tools.** Nothing may depend on a feature only one provider runs for you (Anthropic web search, web fetch, code execution). Tools are ordinary function tools that your own code runs. Scout's search moves to `mhp_search` (below).
7. **No price, no call.** `shared/model-layer/models.csv` lists each model's price and whether it can take images and tools. A model not listed is refused before any spend (`UNPRICED_MODEL`). To try a new model, add one row.
8. **Missing credentials are not a crash.** `mhp_llm.has_credentials(role)` says whether a live call is possible. If not, shelve the step exactly as the standing rule says (the API key is never a blocker).

## Where keys come from [ALEX 2026-12-10]
Keys live only in Alex's encrypted vault (api-gateway), never in a file. Run any command that needs a key through `shared\mhp-run.cmd`:
`..\shared\mhp-run.cmd .\.venv\Scripts\python.exe -m app.eval_entry --in cases.jsonl --out out.jsonl`
It puts the keys listed in `shared\keys.map` into that one program's environment (names only in the map; values never shown or written). `mhp_llm.load_env()` still reads `api-keys.env` for settings and never overwrites a key the launcher supplied. Agents never call the vault directly. A key missing from the vault is skipped, and the step is shelved as usual.

## How to call it
```python
import mhp_llm as llm
llm.load_env(r"..\shared\api-keys.env")      # once at start; never prints values
r = llm.chat("default", system="...", messages=[{"role": "user", "content": "..."}],
             tools=[...], max_tokens=800, effort="low")      # caching is on by default
r.text            # the reply text
r.tool_calls      # [{"type":"tool_use","id","name","input"}] when the model wants a tool
r.stop_reason     # end_turn | tool_use | max_tokens | other
r.usage.as_dict() # {"model","input_tokens","output_tokens","cost_usd","cache_read_tokens","cache_write_tokens","cache_write_1h_tokens"}
r.latency_ms
```
Messages, images, tools and tool results use the Anthropic block shape (`text`, `image` with base64 `source`, `tool_use`, `tool_result`). Code already written for the Anthropic SDK needs little change. The layer translates for OpenAI-style providers.

Errors all subclass `mhp_llm.LLMError` and carry a short `.code`: `CONFIG`, `NO_CREDENTIALS`, `UNPRICED_MODEL`, `CAPABILITY` (model can't take images/tools), `PROVIDER_ERROR` (after 2 retries).

## Providers covered
| Endpoint name | Talks | Credentials in api-keys.env |
|---|---|---|
| `anthropic` | Anthropic Messages | `ANTHROPIC_API_KEY` |
| `bedrock` | Anthropic Messages on AWS | `AWS_BEARER_TOKEN_BEDROCK` + `AWS_REGION` (or normal AWS credentials) |
| `openrouter` | OpenAI-style | `OPENROUTER_API_KEY` (adapter available; not used in examples) |
| `openai` | OpenAI-style | `OPENAI_API_KEY` |
| any name you pick, e.g. `together`, `fireworks`, `local` | OpenAI-style (or Anthropic-style) | `MHP_ENDPOINT_<NAME>_BASE_URL`, `_API_KEY`, `_FORMAT` |

**Data rule [ALEX 2026-12-10]:** DeepSeek models: US-based zero-data-retention (ZDR) hosts only, such as Amazon Bedrock, Together AI, Fireworks AI. Never DeepSeek's own API (api.deepseek.com). Amazon Bedrock runs DeepSeek in its own format (Converse), which the layer does not speak yet; Together AI and Fireworks AI work today through the last row. Sources: [Bedrock data use](https://repost.aws/knowledge-center/amazon-bedrock-model-data-use), [Together AI ZDR](https://docs.together.ai/docs/zero-data-retention), [Fireworks data handling](https://docs.fireworks.ai/guides/security_compliance/data_handling).

The last row is the "any provider" door: almost every model vendor, and local servers such as Ollama, vLLM or 770, speak the OpenAI style.

## Scout: search without the model's built-in search
`mhp_search.search(query)` returns ranked hits (url, title, snippet) and a cost. Scout's model writes the search queries through `mhp_llm`. Scout's own code calls the search and then fetches, quotes and re-checks pages exactly as before. Provider by config [ALEX 2026-12-10]: `MHP_SEARCH_PROVIDER=searxng` (default: a free search server on Alex's PC, no key; its settings.yml must enable the json format), or the paid options `brave` ($5 per 1,000 searches) and `tavily` (1,000 free searches a month). mhp_search v1.0.1. Search cost counts toward Scout's per-question cap.

## Decided by Architect (no need to re-ask)
- **No LiteLLM or other "talk to every model" library.** LiteLLM's package was hijacked on PyPI in March 2026 to steal credentials. Our layer is about 300 lines, needs only the `anthropic` and `openai` libraries, and Alex can read all of it.
- **Two wire formats cover everything:** Anthropic-style (Anthropic, Bedrock) and OpenAI-style (everyone else).
- **Proving Ground's judge may be any provider.** The judge's ref must differ from the agent's ref in a run; if they match, the report says so.
- **Effort is a hint (v1.1.0).** `effort=` low | medium | high | xhigh | max. Sent to Anthropic and Bedrock as `output_config.effort`, to OpenRouter as reasoning effort (xhigh/max become high), ignored elsewhere. `r.effort_applied` says whether it was sent. Claude Haiku 5.5 and Opus 5.5 default to medium; Sonnet 5.5 to high.
- **Prompt caching is on by default (v1.2.0) [ALEX 2026-12-10].** `chat(..., cache="5m")` is the default; `"1h"` for text reused less often than every 5 minutes; `None` turns it off. On Anthropic and Bedrock the layer marks the last tool, the system prompt and the end of the conversation (at most 4 marks per request; marks you put on your own blocks count first). Elsewhere the marks are removed and the provider's own automatic caching, if any, is still counted. Cost: cache writes 1.25x the input price (2x for 1h), cache reads at the `cache_read_usd_per_mtok` price in models.csv (Sonnet/Opus 5.5: 5% of input; Haiku 5.5: 10%). Spend caps see the real cost.
- **Speed for live use (v1.3.0).** Clients are reused per endpoint, so calls skip a fresh connection. `thinking="off"` answers without thinking first where the model allows it (Claude Haiku 5.5: thinking disabled; Claude Sonnet 5.5: no thinking before the answer; Opus 5.5 can't, so it's ignored; needs effort high or lower; other providers ignore it; `r.thinking_applied` says whether it was sent). `on_text=callback` streams reply text piece by piece and still returns the full Reply; `r.first_text_ms` is the time to the first piece. A streamed call is never retried once text has gone out.
- **How to get cache hits:** put text that never changes first and keep it byte-for-byte identical: system prompt, tool list, fixed context (Proving Ground's rubric, Ledger's field rules). Put what changes (the question, the passages, the invoice image) after it. No dates, IDs or run numbers in the system prompt. Text under 512 tokens (Claude 5.5) is simply not cached. To cache a long fixed block inside a message, add `"cache_control": {"type": "ephemeral"}` to that block yourself.

## Files
- `shared/model-layer/mhp_llm.py`: the layer.
- `shared/model-layer/mhp_search.py`: Scout's search.
- `shared/model-layer/models.csv`: prices and abilities. Architect owns it; ask to add rows.
- `shared/model-layer/test_offline.py`: 10 offline tests (no keys, no internet). `python test_offline.py`.
