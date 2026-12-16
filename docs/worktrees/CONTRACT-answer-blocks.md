# CONTRACT · answer blocks (wave 16)

| Wave | Size | Needs merged | Worktree | Branch | Ports |
|---|---|---|---|---|---|
| 16 | S | — | `contract-answer-blocks` | `worktree-contract-answer-blocks` | api 8016 / web 3016 |

**Build with:** Opus 5.5, effort high. **Runtime model spend:** none.

**Goal.** The shapes wave 16 builds against, and nothing else (README §8.6): an answer made of blocks tagged `glint`, `web` or `general`; web sources on a tool result; the `chat.web` config block; the `chat` grounding surface; and mock chats in the new shape, so WT-78 can build the page while WT-76 and WT-77 build the engine.

**Owns.** `engine/glint/contracts/{nebula,enums,config}.py`, `contracts/*.json` and `web/src/lib/api/types.ts` (by `make contracts` only), the `chat.web` block in `config/llm.yaml`, `engine/glint/nebula/mock.py` (the three illustrative chats), `web/mocks/nebula.json` (by the exporter only), the WT-00 stubs and tests that break, `docs/decisions/CONTRACTS.md`.

**Reads / must not touch.** `docs/nebula/OPEN-CHAT.md` (§2 and §3 are this PR's spec) and `docs/nebula/CHAT.md`. Must not touch: `nebula/loop.py`, `nebula/prompts/`, `llm/grounding.py`, `llm/client.py` (76 and 77 fill them), any web component (78's). No migration: answers live in `conversation_items.payload_json`, so `USER_SCHEMA_VERSION` stays 6.

**Steps**

1. **Answer blocks** (`contracts/nebula.py`, `contracts/enums.py`).
   - `AnswerSource` (StrEnum): `glint`, `web`, `general`.
   - `AnswerBlock`: `source`, `text` (the markdown subset, OPEN-CHAT.md D4), `cites: list[str]` (figure and excerpt ids; `glint` blocks), `urls: list[str]` (`web` blocks).
   - `ChatAnswer` gains `blocks: list[AnswerBlock]` (default empty). `text` stays: for a new answer it is the blocks' text joined by blank lines, for the CLI and search; an answer stored before wave 16 has only `text`, and a reader treats it as one `glint` block. `choices`, `unknowns`, `questions` and `actions` default to empty lists (a simple answer leaves them out).
   - `ChatWebSource`: `url`, `title`, `page_age: str | None`. `ChatToolResult` gains `sources: list[ChatWebSource]` (default empty): a web search or fetch is a step like any tool, and its sources are what a `web` block's URLs must come from.
   - `ConversationItem` gains `web_searches: int | None`: set on a reply's last item (answer or plain), for the cost line.
   - `LlmSurface.CHAT = "chat"`: per-block rules (76 implements; until then nothing uses it).
2. **Config** (`contracts/config.py`, `config/llm.yaml`). `LlmChatWeb` under `chat.web`: `enabled: true`, `max_searches: 5` (per reply, D1), `fetch: true` (a URL the person pastes), `usd_per_search: 0.01` (reserved per search against the run and monthly caps), `off_at: reduce` (the ladder step that turns web search off first), `blocked_domains: []`. Validation: `max_searches` 0–10, `off_at` a `LadderStep`. A comment cites OPEN-CHAT.md D1 and Anthropic's pricing page with the date read.
3. **Mock** (`nebula/mock.py`). Three chats built in code (no model), each titled "Illustrative: …" (principle 13), written into `web/mocks/nebula.json` by `glint fixtures synthetic` beside the recorded ones:
   - a definition ("What is ROIC?"): one `general` block with a list and a bold term;
   - a news question: two `web` blocks with `https://example.com/...` URLs and a search step with its `sources` (never a real site's name or page, since these are made up);
   - a mixed one: a `glint` block citing a synthetic company's figure, a `general` block with a small table, a `web` block; `web_searches: 2` on the answer.
   76 and 77 replace them with recorded chats later.
4. **Contracts.** `make contracts`; fix the stubs and tests that break; one line in `docs/decisions/CONTRACTS.md`.

**Done when**

- [ ] An answer stored before wave 16 (a fixture from `nebula_chat_suite`) parses and reads as one `glint` block (test).
- [ ] An answer with blocks round-trips through `ConversationItem` and the API's JSON (test).
- [ ] `chat.web` validates; a bad `off_at` or `max_searches: 11` is refused at load (tests).
- [ ] `web/mocks/nebula.json` has the three illustrative chats, each titled "Illustrative: …", with example.com URLs only (test).
- [ ] `make contracts` leaves no diff; `make check` green.

**Tests.** Contract round-trips; the v1 answer fixture; config validation; the mock exporter's output.

**Demo.** `uv run glint fixtures synthetic && jq '.conversations[] | .title' web/mocks/nebula.json`

**Decisions to record** (`docs/decisions/CONTRACTS.md`). Blocks beside `text`, not instead of it, and why. Where web sources live (on the tool result). `usd_per_search` and the date the price was read.

**Gotchas.** The model writes `NebulaAnswer` (in `nebula/loop.py`), not `ChatAnswer`; that schema is part of the cached prefix and of every recording's key. Leave it alone: 76 changes it, with a new prompt version. This PR changes only what is stored and served. `extra="forbid"` on `_Model`: new fields need defaults or every stored item fails to load.

**Paste-in prompt**

```
Follow the standard prompt in docs/worktrees/README.md §8.10 for CONTRACT: answer blocks (wave 16).
Your brief: docs/worktrees/CONTRACT-answer-blocks.md. Read docs/nebula/OPEN-CHAT.md first; §2 and §3 are your spec.
Build with Opus 5.5 at high effort. Contract only (README §8.6): shapes, config, the mock's three illustrative chats.
No migration, no loop, prompt, grounding or web change. Open the PR titled "CONTRACT: answer blocks" and stop for Ishar's go.
```
