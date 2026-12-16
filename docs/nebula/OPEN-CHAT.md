# Nebula as an open chatbot (wave 16)

Agreed with Ishar on 16 Dec 2026. Reviewed against `main` at `28d2c94` (#227). This file decides; the briefs carry the steps: the CONTRACT (answer blocks), WT-76, WT-77 and WT-78. Read it with `docs/nebula/CHAT.md` (wave 15, which it extends) and `docs/nebula/NEBULA.md`.

Wave 15 built Nebula's chat as a research surface over the build, on purpose. Wave 16 lets it answer anything a person would ask Claude, while keeping Glint's promise about figures: **a company's figures come from Glint or the web, never from memory.**

## 1. Why Nebula can't answer "anything" today

| # | Where | What it does to a general question |
|---|---|---|
| 1 | `nebula/prompts/chat.md` v1 | Scope is "US-listed companies… from what Glint holds"; what the model knows "never counts as a source" |
| 2 | `llm/grounding.check`, research surface | Every digit in the prose must appear in a tool result. "Explain P/E with an example", "what's 15% of 200", "when did the Fed last cut" all fail |
| 3 | Same, ticker rule | Any 2–5 letter capitalised word not printed by a tool or in `NOT_TICKERS` fails the answer (FOMC, NASDAQ, NATO, HTML…) |
| 4 | `loop.py` retry, then plain view | Two failures → no prose at all, only tool cards. A general question ends as "no answer" |
| 5 | `ChatAnswer` schema and brief | Plain prose only (no lists, tables, code); `unknowns` and `questions` always filled. "Hi" gets a research memo |
| 6 | No web | No news, no current events, nothing after the build |

The verdict-phrase rule (principle 5) is a seventh limit, but it is a product rule, not a bug, and it stays (D3).

## 2. The design: one answer, three labelled sources

Each answer becomes a list of **blocks**, each tagged with where it came from. The page shows the tag; grounding applies per tag.

| Source | What it is | Check | How it looks |
|---|---|---|---|
| `glint` | Figures and excerpts from Glint's tools | Today's grounding, unchanged (figures, tickers, cites) | Figures linked to their source, as now; no label |
| `web` | What a web search or fetch in this reply found | Every figure appears in a search or fetch result of this reply; at least one URL per block, and each URL is one this reply fetched or found | A thin "From the web" label; source chips under the block |
| `general` | What Nebula knows: definitions, arithmetic, explanations, code, small talk | No figure or ticker check; the verdict rule still applies; **no company figure** (revenue, margin, price, share count… of a named company) | A quiet "General knowledge" label |

Every block, whatever its source, is checked for verdict phrases (D3).

## 3. Decisions

| # | Question | Decision |
|---|---|---|
| D1 | Web search on by default, or a toggle? | **On, capped at 5 searches a reply** (`chat.web.max_searches`). About a cent a search. The spend ladder turns it off first (at `reduce`), before any other chat work |
| D2 | Stream words for `general` blocks? | **No.** Steps stream; the answer arrives whole and checked (CHAT.md C1 stands) |
| D3 | Verdict rule in chat? | **Kept** on every block. Nebula explains both sides and offers the agent room, where calls are made and logged (CHAT.md C2 stands) |
| D4 | Markdown | **An in-house subset**, no new dependency: bullet and numbered lists, tables, fenced code, bold. No headings, links, images or raw HTML |
| D5 | Default model | Sonnet 5.5 at Medium stays (CHAT.md C4); Opus 5.5 for long or hard chats, by the picker. Ishar didn't change it, so the recommendation stands |

What CHAT.md said and still holds: C1 (steps stream, answers arrive checked), C2 (no verdicts), C3 (tools read-only; anything that spends or writes is a card), C4, C12 (one reply is one run). What changes: §4's brief (WT-76 writes v2) and §4's rule "what the model knows never counts as a source", which now holds for company figures only.

## 4. Worktrees

At most three at once; one web worktree at a time. No new dependency. Build with Opus 5.5 throughout (Ishar, 13 Dec: keep Fable use low).

| WT | Name | Needs merged | Size | Owns, in short | Build with |
|---|---|---|---|---|---|
| — | CONTRACT: answer blocks | — | S | `ChatAnswer.blocks`, `chat.web` config, `LlmSurface.CHAT`, the mock's new shape | Opus 5.5, high |
| 76 | nebula-open-brief ★ | the contract | M | `chat.md` v2, per-block grounding, optional fields, the markdown subset check, the `nebula_general` eval set | Opus 5.5, xhigh |
| 77 | nebula-web | the contract, 76 | M | Server `web_search` and `web_fetch` in `converse()`, per-search cost and the ladder, replay of server-tool blocks, `web` block checks, recordings | Opus 5.5, xhigh |
| 78 | nebula-page-blocks | the contract | M | `/nebula` draws blocks, source labels, URL chips, the in-house markdown renderer, "2 web searches" in the cost line | Opus 5.5, high |

```
CONTRACT: answer blocks
   ├── WT-76 open brief ★ ──▶ WT-77 web
   └── WT-78 page blocks (mock mode)
```

- **76 with 78.** Engine and web share no file. 78 builds against the contract's mock chats.
- **77 after 76.** Both edit the loop; 77's `web` check slots into 76's per-block grounding.
- **WT-79 and WT-80** are the statement-health and scenarios work (renumbered from WT-70 and WT-71, which wave 15 used). Their plan isn't in the repo yet; they don't overlap wave 16.

| Overlap | Rule |
|---|---|
| 76 edits `llm/grounding.py` (WT-21's) | It adds the `chat` surface. `research`, `fund` and `tool` answers are checked exactly as today, and a test says so |
| 77 edits `llm/client.py` (`converse()`, WT-70's) | A request for any other purpose is byte-identical, and the existing recordings replay unchanged |
| 78 edits `Thread.tsx` (WT-72's, then WT-75's) | Steps, the plain view and the cost line keep their shape; only the answer's body changes |

## 5. Cost

Build: about $3–5 of recordings and evals, inside the $100 monthly budget. Running: a general answer with no tools costs less than today's average reply; a web answer adds about $0.01–0.05 (Anthropic charges $10 per 1,000 searches plus the result tokens; WT-77 confirms the price on Anthropic's pricing page and records it).

## 6. Risks

- **Search results may not be readable text.** Anthropic's web search returns its result content encrypted, for passing back to the model; the readable text arrives as citations, and citations may not combine with structured output (`output_config.format`). WT-77's first step settles what text a `web` block can be checked against (for example: cited text from the search round, or `web_fetch` page text) before writing the check. If no readable source text exists, a `web` block carries no figures, only words and URLs, and the decision is recorded.
- **A "general" block that sneaks in a company figure.** The check can't know every company's numbers. It rejects a digit next to a company name or ticker in a `general` block, and the eval set measures how often a figure from memory gets through (pass bar: none).
- **Prompt drift.** v2 widens the brief; the 20 research questions must still pass as before (18/20 grounded first time or better).
- **Cost of open chat.** Small talk must answer in a line without tools; the eval set counts tool calls on questions that need none.
