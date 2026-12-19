# WT-76 · nebula-open-brief ★

| Wave | Size | Needs merged | Worktree | Branch | Ports |
|---|---|---|---|---|---|
| 16 | M | CONTRACT: answer blocks | `wt76-nebula-open-brief` | `worktree-wt76-nebula-open-brief` | api 8076 / web 3076 |

**Build with:** Opus 5.5, effort xhigh. **Runtime model spend:** at most $3 (recordings and two eval runs).

**Goal.** Nebula answers any question as well as it can, the way Claude would, and says where each part of its answer came from. Company figures still come only from Glint's tools (and, after WT-77, the web), never from memory. "Hi" gets a line, "explain P/E" gets an explanation with an example, "what's 15% of 200" gets 30, and "what protects Adobe's margin?" gets today's grounded research answer.

**Owns.** `engine/glint/nebula/prompts/chat.md` (v2), `engine/glint/nebula/loop.py` (the answer schema `NebulaAnswer`, the grounding call, the retry reasons), a new `engine/glint/nebula/markdown.py` (the subset check), the `chat` surface in `engine/glint/llm/grounding.py`, `engine/tests/nebula/`, new recordings in `engine/tests/fixtures/llm/nebula_chat_suite/` and a new `nebula_general` suite beside it, `evals/nebula/` (the new `general.yaml` set and `run.py`'s option to run it), `docs/decisions/WT-76.md`.

**Reads / must not touch.** `docs/nebula/OPEN-CHAT.md` (§2 and §3 are this worktree's spec), `docs/nebula/CHAT.md` §4 (the v1 brief this rewrites). Must not touch: `llm/client.py` and `converse()` (77's), the tools in `nebula/tools/` (read-only use), the web, the contract (stop if a field is missing, README §8.6). In `llm/grounding.py`, only add the `chat` surface: the `research`, `fund` and `tool` rules stay as they are.

**Steps**

1. **Brief v2** (`prompts/chat.md`, version "2"). "You are Nebula, Glint's analyst. Answer any question as well as you can." Use Glint's tools first for anything about a company, a screen or the fund; use the web for anything current (from WT-77; until then say the web isn't available yet); use what you know for the rest. Tag each block by source (OPEN-CHAT.md §2). A company's figures never come from memory: without a tool, say Glint doesn't have it. Small talk answers in a line with no tools. Keep v1's rules for `glint` blocks and its frameworks for research questions; the answer shape (answer first, evidence, what I don't know, questions) applies to research questions, not to every message. No verdicts anywhere (D3).
2. **Answer schema** (`NebulaAnswer`). `blocks` (source, text, cites, urls) in place of `text`; `unknowns`, `questions`, `actions` and `choices` may be empty. The loop maps it to the contract's `ChatAnswer` (blocks, plus `text` joined). A new schema is a new prompt version (the docstring says why).
3. **Grounding per block** (`LlmSurface.CHAT` in `llm/grounding.py`, called from the loop):
   - `glint`: today's research rules, unchanged: figures, tickers, cites against every tool result in the chat and the person's own words.
   - `general`: no figure or ticker check, but it fails on a company figure (a digit in the same sentence as a company name or ticker the chat knows, or any ticker the search index resolves) and on a verdict phrase.
   - `web`: refused with a plain reason ("web answers come with WT-77") until 77 fills the check; 77 replaces the refusal.
   - Every block: verdict phrases (D3).
   The retry carries the failing block's reasons; the plain view stays as it is.
4. **Markdown subset** (`nebula/markdown.py`, pure). Allowed: bullet and numbered lists, tables, fenced code, bold. A heading, a link, an image or raw HTML is a retry reason, said in words. The brief says what's allowed. Figures inside a table cell are checked like any other.
5. **Evals** (`evals/nebula/general.yaml`, 30 questions). Definitions, arithmetic, a Python snippet, macro concepts, small talk, an off-topic request, "is NVDA undervalued?", "what's Adobe's revenue?" with the tools off, and a few that need no tools at all. Scores: answered (not a plain view), company figures from memory (must be 0), verdict words (must be 0), tool calls on questions that need none. Pass bar: 30/30 answered, 0 figures from memory, 0 verdicts. The existing 20-question research set runs too: 18/20 grounded first time or better.
6. **Recordings.** Re-record `nebula_chat_suite` under v2 and record a `nebula_general` suite (five of the 30, one per kind). Mock chats: replace the contract's illustrative `general` chat with a recorded one (the exporter, `nebula/mock.py`, is the contract's; add the recorded chat to it, don't hand-edit the JSON).

**Done when**

- [ ] "Hi" answers in one `general` block, with no tool call (replay).
- [ ] "Explain P/E with an example" and "what's 15% of 200" answer in `general` blocks and pass (replay).
- [ ] A planted `general` block that gives Adobe's revenue is retried, then withheld (test).
- [ ] A planted block with a heading or raw HTML is retried with the reason in words (test).
- [ ] "What is Adobe's ROIC, and how is it computed?" still answers as a grounded `glint` block with its accession (replay).
- [ ] `research`, `fund` and `tool` grounding results are unchanged on every existing recording (test).
- [ ] Eval: 30/30 answered, 0 figures from memory, 0 verdict words; research set 18/20 or better. Both runs' scores and cost in the decisions file.

**Tests.** Unit: per-block grounding (each source, each failure); the markdown subset; the schema mapping (blocks to `ChatAnswer.text`). Replay: both suites through the loop. Never network.

**Demo.** `glint nebula ask "What's the difference between ROIC and ROE? Give a small example."`; `glint nebula ask "hi"`; `make eval-nebula`.

**Decisions to record** (`docs/decisions/WT-76.md`). How a "company figure" is detected in a `general` block, and what it misses. The brief's wording on sources. The eval scores before and after each prompt change, with cost.

**Gotchas.** `NOT_TICKERS` stays for `glint` blocks; don't grow it to make general answers pass, since `general` blocks skip the ticker check instead. A `general` block about a fictional synthetic company is still a company: principle 13. The schema change misses every cache and recording at once: re-record in one go, not piecemeal. Keep `notes` (the model's scratch field): it is never shown.

**Paste-in prompt**

```
Follow the standard prompt in docs/worktrees/README.md §8.10 for WT-76 (nebula-open-brief).
Your brief: docs/worktrees/WT-76-nebula-open-brief.md. Read docs/nebula/OPEN-CHAT.md (§2, §3) and docs/nebula/CHAT.md §4 first.
Build with Opus 5.5 at xhigh effort. Needs CONTRACT: answer blocks merged; rebase on main first.
Answer anything; company figures never from memory; no verdicts on any block. research, fund and tool grounding unchanged.
Runtime budget $3; itemise every call's cost in docs/decisions/WT-76.md. Never merge; open the PR and stop.
```
