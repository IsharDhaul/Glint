# WT-78 · nebula-page-blocks

| Wave | Size | Needs merged | Worktree | Branch | Ports |
|---|---|---|---|---|---|
| 16 | M | CONTRACT: answer blocks | `wt78-nebula-page-blocks` | `worktree-wt78-nebula-page-blocks` | mock web 3078 |

**Build with:** Opus 5.5, effort high. **Runtime model spend:** none (mock mode).

**Goal.** `/nebula` draws an answer as its blocks, in order, and makes plain where each part came from: Glint's figures stay linked to their sources as now, a `web` block shows the pages it rests on, and a `general` block says it is general knowledge. Lists, tables, code and bold read as Claude's do, drawn by a small renderer of Glint's own.

**Owns.** `web/src/components/nebula/chat/Thread.tsx` (the answer card's body and the reply's cost line), a new `web/src/components/nebula/chat/AnswerBlocks.tsx`, a new `web/src/lib/nebula/markdown.ts` (the subset parser) and `web/src/lib/nebula/blocks.ts` (blocks from an answer, v1 answers included), their tests, `web/e2e/nebula-chat.spec.ts` (new cases only), the MSW handler for the new mock chats if one is needed, `docs/decisions/WT-78.md`.

**Reads / must not touch.** `docs/nebula/OPEN-CHAT.md` (§2 "How it looks", D4), `docs/design/DUNE.md` and `docs/design/MOTION.md` (no new token, duration or curve), WT-72's and WT-75's decisions for the thread. Must not touch: `web/package.json` or the lockfile (no new dependency, D4), the composer, pickers and chat list (`Session.tsx`, `Pickers.tsx`, `ChatList.tsx`, `ui/PromptBar.tsx`), `web/mocks/nebula.json` (the exporter writes it), generated types, the engine.

**Steps**

1. **Blocks** (`lib/nebula/blocks.ts`). An answer's blocks in order; an answer stored before wave 16 (only `text`) becomes one `glint` block, so old chats look exactly as they do today (test against a v1 fixture).
2. **Markdown subset** (`lib/nebula/markdown.ts`, pure, no dependency). Paragraphs, bullet and numbered lists (one level of nesting), pipe tables (header row, alignment), fenced code (monospace, no highlighting, a copy button), bold. Anything else (a heading, a link, an image, HTML) is shown as the plain text it is, never as HTML: React text nodes only, no `dangerouslySetInnerHTML`. Figure links inside `glint` text keep working inside list items and table cells.
3. **The blocks on the page** (`AnswerBlocks.tsx`). `glint`: unlabelled, figures linked as now. `general`: a thin "General knowledge" label above. `web`: a thin "From the web" label above and URL chips under it (the site's name and the page title from the step's `sources`, opening in a new tab with `rel="noopener noreferrer"`). Labels in the label style DUNE.md already has; nothing louder than a figure. Consecutive blocks of one source share one label.
4. **Optional parts.** "What I don't know", "Questions this raises" and the actions show only when they have something. Today's "Nebula listed nothing" goes away for a simple answer, and stays for a research answer (one with a `glint` block) where the empty list is itself information.
5. **Steps.** A web search step reads "Searching the web for …" with the number of sources found; its sources list under it when opened, like any step's result.
6. **Cost line.** "· 2 web searches" after the cost when `web_searches` is above zero ("1 web search" for one).
7. **Tests.** Component tests for each block kind, the subset (including every refused construct rendered as text), the v1 answer, the cost line. E2E on mock mode over the contract's three illustrative chats: labels, chips, a table, a code block, the cost line; keyboard, an axe check on `/nebula` with the blocks showing, and phone width.

**Done when**

- [ ] A v1 answer renders as today (component test against a stored fixture).
- [ ] Lists, tables, code and bold render; a heading, link, image or `<script>` renders as plain text (tests).
- [ ] `general` and `web` blocks carry their labels; `glint` blocks don't; URL chips open in a new tab with `noopener` (tests).
- [ ] The cost line says "2 web searches" on the mixed chat (e2e).
- [ ] No new dependency; `web/package.json` unchanged.
- [ ] a11y and phone-width e2e pass on `/nebula`.

**Tests.** As in step 7. `make check` and `make e2e`.

**Demo.** `NEXT_PUBLIC_GLINT_MOCK=1 PORT=3078 make dev-web`, then open the three "Illustrative: …" chats on `/nebula`.

**Decisions to record** (`docs/decisions/WT-78.md`). The subset's exact grammar and what it refuses. How chips name a site. When the empty "What I don't know" shows.

**Gotchas.** Model text is untrusted: never build HTML from it, and never make a URL clickable unless it is one of the step's `sources`. Tables on a phone scroll inside their block, never the page. The illustrative chats are labelled in their titles; keep that label visible (principle 13).

**Paste-in prompt**

```
Follow the standard prompt in docs/worktrees/README.md §8.10 for WT-78 (nebula-page-blocks).
Your brief: docs/worktrees/WT-78-nebula-page-blocks.md. Read docs/nebula/OPEN-CHAT.md (§2, D4) and docs/design/DUNE.md first.
Build with Opus 5.5 at high effort. Needs CONTRACT: answer blocks merged; rebase on main first. Mock mode on port 3078.
An in-house markdown subset, no new dependency, no HTML from model text. Old answers look as they do today.
Never merge; open the PR and stop.
```
