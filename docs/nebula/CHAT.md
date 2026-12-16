# Nebula chat: its own page, a model behind it, and the arrival from Home

Agreed with Ishar on 11 Dec 2026. This file decides; the briefs (WT-70 to WT-73, wave 15) carry the steps. **Wave 16 extends it:** `docs/nebula/OPEN-CHAT.md` opens the chat to any question, in blocks tagged by source; C1, C2, C3, C4 and C12 stand, and §4's brief is replaced by v2 (WT-76). Read it with `docs/nebula/NEBULA.md` (the fund's agents), `docs/design/DUNE.md` and `docs/design/MOTION.md`.

Until now Home's prompt bar routed a sentence to a page by rules and called no model (WT-59). From wave 15, Nebula has a page of its own, `/nebula`, laid out like a chat: a composer, earlier chats on the left, a model that answers. Typing in Home's bar carries you there.

## 1. What Ishar decided

| # | Decision |
|---|---|
| A1 | Nebula answers with a model. The monthly budget is $100 (PR from main, `docs/decisions/WT-21.md`). |
| A2 | Chats are saved in `data/user.sqlite`, through the API. |
| A3 | Spark is retired. Nebula is the only product name. |
| A4 | The composer has two pickers, labelled as Anthropic labels them: the model (Haiku 5.5, Sonnet 5.5, Opus 5.5) and the effort (Low, Medium, High, Extra high, Max). |
| A5 | Nebula is given Glint's context and a set of analysis frameworks (§4). |
| A6 | Typing in Home's bar starts a transition to `/nebula` (§6). |

## 2. Decisions

| # | Decision | Why |
|---|---|---|
| C1 | **Steps stream; the answer arrives whole, after grounding.** While Nebula works, the thread shows each step ("Reading ADBE's metrics", "Running Quality compounders"). The prose appears once it has passed the figure check. No token-by-token text. | Principle 10 and PLAN.md D21 stay as written: text that might fail the check never reaches the screen. |
| C2 | **The chat is research, not the fund.** It describes, cites and asks. No buy or sell call, no price target, no "undervalued": the research surface's `verdict_phrases` apply. A question about a trade gets the evidence and a card that opens the agent room with the ticker filled in. | Principle 5. |
| C3 | **Tools are read-only and cost nothing.** Anything that spends money or writes (generate a report, make a pitch, start a debate, fetch a filing from the SEC) is a card the person clicks, with its cost. | Principles 9 and 12; no spend the person did not see. |
| C4 | **Default: Sonnet 5.5 at Medium**, set in `config/llm.yaml`; the last choice is remembered. A reply stops at `run_usd`, and says its model, effort, cost and build under it. | NEBULA.md N8 keeps Sonnet as the default. Anthropic's guidance for Sonnet 5.5 on multistep tool use starts at medium. |
| C5 | **An example chip fills the composer; Enter sends.** Travelling to `/nebula` sends nothing. Since WT-75, `/nebula` has no chips (Home keeps its four): the box says "How can I help you today?". | A click must not spend money unseen. |
| C6 | **The rule router stays as the free path.** Under the composer it still says where a request could open with no model ("Or open Adobe's research report"). With no API key, or the budget spent, that is Nebula's plain view. | `web/src/lib/ask.ts` already does it, and Glint runs without a key. |
| C7 | **A deleted chat is hidden, not erased** (`deleted_at`). Its items are insert-only. | Principle 9. |
| C8 | **A chat's title is its first message**, cut to length. | No model call for a label. |
| C9 | **No drag gesture in v1.** On narrow screens the chat list folds behind a button, as the agent room's list does. | No new dependency for one list. |
| C10 | **The arrival is the one scripted move over 64 px** (MOTION.md §1 rule 1): the person is typing, so they are driving it. It has its own section, MOTION.md §9a, and uses existing tokens only. | A new duration or curve would need its own sign-off. |
| C11 | **Models are shown by Anthropic's names**, in the composer and under each reply. This replaces DUNE.md §1's "names only". | A4. |
| C12 | **One reply is one run.** The run cap (`run_usd`) applies to a reply's tool loop, not to a whole chat. | A cap per chat would end long chats; a cap per reply bounds each one. |

## 3. How it works

```
Home bar ──first character──▶ /nebula (the same bar)                    web
                                  │ POST a message
                                  ▼
            api/routers/nebula.py ── job runner ── nebula/loop.py       engine
                                  │                    │
              conversation_items (insert-only) ◀── Gateway.converse() ── Anthropic
                                  │                    │  history, tools (auto), effort
              events: step, answer, status             ▼
                                  │            nebula/tools/* (read-only, in-process)
                                  ▼
                        thread: steps as they finish, then the grounded answer
```

- **Storage.** `conversations` (title, model, effort, `deleted_at`) and insert-only `conversation_items`: one row per user message, tool call, tool result, answer or plain view, in order. An item keeps what the page shows (`payload_json`) and the API's own blocks (`api_json`), so the history sent to the model is replayed unchanged.
- **Gateway.** `converse()` sits beside `complete()`. It takes the caller's messages, tools with `tool_choice: auto` and `strict: true` (a forced tool choice is a 400 on Sonnet 5.5 and Opus 5.5), `output_config.effort`, and a model from the allowed list. The final answer comes back under `output_config.format`, so grounding walks it as it walks every other answer. Each round reserves against the caps. Existing purposes send exactly the request they send today, so no recording changes.
- **Loop.** At most `chat.max_tool_rounds` rounds. Tool calls made together are answered together. Then `grounding.check` runs on the answer against every tool result in the chat and the person's own words, with the research surface's rules. One retry carrying the reasons, then the plain view: the tool results as cards, and why there is no prose.
- **Events.** `GET /api/nebula/conversations/{id}/events`, the agent room's pattern: one server-sent event per stored item, never a token.

## 4. Nebula's brief

The system prompt is `engine/glint/nebula/prompts/chat.md`, versioned like every prompt. Its fixed text is the cached prefix. What changes (build id, as-of dates, universe counts, the fund's summary) goes in a `<context>` block after it. It is written as a brief with reasons, not a checklist.

1. **Where it is.** Glint, what the build holds, who it works for, and what it cannot see: no news, no live prices, no call transcripts.
2. **Rules that bind it.** A figure is written exactly as a tool printed it, or not at all. Missing is said as missing, with its reason code. A metric that matters carries its formula and period basis. Say when two companies are not comparable (sector, currency, IFRS against US GAAP). Say what the universe leaves out. No verdicts (C2). Its own assumptions and filters are labelled as choices.
3. **Frameworks, chosen by the question:**
   - **Claim, evidence, what would change it.** Every answer ends with what Nebula does not know and the question it raises.
   - **Business quality.** Returns on capital against growth, DuPont, incremental margins. A claim about a moat is tied to a figure or a filing excerpt that would show it.
   - **Earnings quality.** Cash conversion, accruals, stock compensation, working capital, one-offs, capital allocation.
   - **Survival.** Net debt to EBITDA, interest coverage, leases.
   - **Valuation as expectations.** Reverse DCF first ("what growth does the price imply?"), then the company's history and comparable peers. Never a target.
   - **Outside view first.** Sector distributions and percentiles before the company's own story.
   - **Variant view.** The strongest case each way, a pre-mortem, and kill criteria as metrics someone could observe (WT-64's fields).
   - **Screens.** The hypothesis a filter tests, the funnel, near misses, who had no data to test.
   - **Three voices kept apart.** What the filing says, what code computed, what Nebula infers.
   - **Portfolio context.** Mandate limits and concentration, described and never decided.
4. **Method.** Find the company first, check the as-of dates, make independent calls together, stop when the question is answered.
5. **Answer shape.** The answer first, then the evidence, "What I don't know", "Questions this raises", and next steps as cards.

**Tools** (`engine/glint/nebula/tools/`). Each has a pydantic input and a result formatted with `glint.llm.format`, with figures in the existing `Claim` and `MetricInput` shapes.

| Tool | Calls |
|---|---|
| `find_company` | `SearchIndex.search` |
| `company_snapshot`, `metric_history` | the company route's readers (`api/routers/companies.py`) |
| `explain_metric` | `metrics.trace.recompute` and `metrics.explain.explain` |
| `metric_catalog` | the build's registry |
| `financials` | the build's `financials` table, with tag, accession and period |
| `prices` | the price route's SQL, and the momentum metrics |
| `list_presets`, `run_screen` | `screen.presets.load_presets`, `screen.engine.run_screen`. A screen Nebula writes is shown with its filters, labelled a choice, and opens in the screener |
| `filing_text` | `filingtext.service.cached_filing_text`: offline. "Not fetched" is a null reason and a card |
| `valuation`, `comps` | `valuation.service.build_dcf` on the config's defaults (reverse DCF included) and `valuation.comps.build_comps`. Nothing is stored |
| `stored_research`, `stored_pitch` | `research.store.latest_report`, `pitch.service.list_pitches` |
| `fund_state`, `mandate`, `ledger` | `fund.views`, `fund.mandate`, `fund.ledger.events`, on a read-only connection |
| `build_meta` | `api.routers.meta.meta_from_connection` |

Not tools: generating a report, making a pitch, starting a debate, fetching a filing, evidence since a date. Each is a card (C3).

## 5. The worktrees

At most three at once; one web worktree at a time. No new dependency. Model spend to build: about $5 of recordings and evals.

| WT | Name | Needs merged | Size | Build with |
|---|---|---|---|---|
| — | CONTRACT: conversations (migration 0005, API models, router stubs, the `chat` block) | — | S | Opus 5.5, high |
| 70 | nebula-chat-gateway | the contract | M | Fable 5.2, high |
| 71 | nebula-chat-engine ★ | the contract, 70 | L | Fable 5.2, high |
| 72 | nebula-page ★ | the contract | L | Opus 5.5, high |
| 73 | nebula-arrival | 72 | M | Opus 5.5, high |

```
CONTRACT: conversations
   ├── WT-70 gateway ──▶ WT-71 engine ★
   └── WT-72 page ★ (mock mode) ──▶ WT-73 arrival
```

- **70 with 72.** The gateway and the web share no file. 72 builds against the mock, so it does not wait for 71.
- **Not 72 with 73.** Both are web worktrees, and 73 moves the bar 72 builds.
- **71 after 70.** The loop calls `converse()`.

| Overlap | Rule |
|---|---|
| 70 edits `engine/glint/llm/` (WT-21's, last changed by WT-68) | Grounding rules do not change. A request for an existing purpose is byte-identical, and a test says so |
| 72 edits `ui/PromptBar.tsx` and Home's model card (WT-59's) | The bar keeps its form, label and status line. The chip becomes the two pickers |
| 73 edits `components/sky/` (WT-58's) | It adds one effect and one rule in `SkyPage`. The loop's budgets (MOTION.md §11) hold |
| 73 rewrites part of `e2e/home.spec.ts` (WT-59's) | The four examples now arrive at `/nebula` with the text in the composer; the routes they used to open are the free path's tests |

## 6. The arrival

MOTION.md §9a has the timeline. In short: the Home bar and the Nebula composer are the same component at the same size, so the bar glides to its new place while its text stays live. Home's content fades. In the sky, the dust turns once round the bar like a galaxy's arms and closes to a ring on its edge, and the star field turns a few degrees with it. The greeting and the chat list arrive just after. A second arrival in the same session is the glide and the crossfade alone. Under reduced motion the route changes at once.

What must hold: typing is never blocked, and no keystroke is lost between the two pages.

## 7. What replaces what

- WT-59's "the prompt bar routes; it does not chat" is superseded on `/nebula`. The router itself stays (C6).
- DUNE.md D5 named the fast model Spark. D11 retires the name; D12 gives Nebula its page.
- `POST /api/nl-screen` (WT-13, deferred) stays a stub. Nebula's `run_screen` covers "a sentence into a screen" inside a chat, with the filters shown.

## 8. Risks

- **Phones.** Moving focus between two inputs may drop the on-screen keyboard on iOS. If it does, phones travel on send, not on the first character.
- **Changing model mid-chat.** One model's thinking blocks are not read by another. History is replayed unchanged and the API drops what it cannot read. WT-70 confirms this against Anthropic's migration guide before writing the loop.
- **Cost.** A long chat resends its history. The prefix is cached per model, and past a size set in config the bar asks for a new chat.
- **Expectation.** Claude and ChatGPT stream words. Here the steps stream and the words arrive checked (C1).
