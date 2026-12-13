# WT-75 · nebula-lets-invest

| Wave | Size | Needs merged | Worktree | Branch | Ports |
|---|---|---|---|---|---|
| 15 | M | WT-74 | `.claude/worktrees/wt75-nebula-lets-invest` | `worktree-wt75-nebula-lets-invest` | mock web 3175 |

**Goal.** Nebula's new chat looks and reads like Claude's (Ishar's screenshot, 13 Dec 2026): Nebula's mark beside **Let's invest**, one boxed composer saying "How can I help you today?", the model and effort as plain words under it, and little else. Three artifact-style cards across the top give the state of things at a glance: the stock last viewed, the fund against SPY, the fund's latest call. Quiet controls show an outline only under the pointer, as Claude's do.

**Owns.** `web/src/components/nebula/chat/{NebulaMark,Overview}.tsx`, `web/src/lib/nebula/overview.ts`, `web/src/lib/lastCompany.ts` (and their tests), `web/public/sky/mark.jpg`, `docs/decisions/WT-75.md`. Edits: the new chat in `Session.tsx`; the composer's shape in `ui/PromptBar.tsx` (shared with Home, so Home's bar changes with it); the pickers in `Pickers.tsx`; ChatList's controls; Home's bar width and pickers slot in `home/AskBar.tsx`; one recording call in `company/CompanyView.tsx`; a `plus` icon; the `ghost` utility and the mark's keyframes in `app/globals.css`; `--text-greeting` in `app/tokens.css`; a fifth step and `--only` in `web/scripts/grade-sky.py`; `web/public/sky/CREDITS.md`; DUNE.md D13; MOTION.md §9b; CHAT.md C5; the e2e tests that pinned the old page (nebula-chat, home's bar width).

**Steps**

1. **The mark.** The Southern Ring (Webb NIRCam, images.nasa.gov `southern_ring_nebula`), cropped to the ring, graded to Dune with the soft edge, 256 px. It turns in 120 s and its glow breathes; faster while a message is on its way; still under reduced motion; on its own disc on a light theme.
2. **The composer.** 672 px on both pages, an 18 px radius, 16 px text. Inside: the text, a quiet "+" (Add a filing) and the send button. Under it: the pickers as plain words. The cost line appears once there are words to send (or when no reply can be sent at all).
3. **The page.** The cards on top, then the mark and "Let's invest" in the wordmark serif, then the composer, a little above the middle. No lead, no chips. The mock-mode "Illustrative" label stays.
4. **The cards.** Stock: the company last opened in this browser (page or drawer), its last 63 closes as a line, the change first to last. Fund: NAV and SPY rebased, the return since the start. Call: the newest debate that ended in a decision or no action, in the ledger's words. Each is a link; each says what is missing and why.
5. **Quiet controls.** The `ghost` utility (outline and faint fill on hover or while open) on the pickers, "+", New chat; chat rows outline on hover.

**Done when**

- [x] `/nebula` at 1440 and 1710 matches the screenshot's proportions: greeting about 40 px, composer 672 × 100, cards three across.
- [x] The words typed on Home still arrive in the composer with nothing sent; the bar is the same width on both pages (home.spec, nebula-arrival.spec).
- [x] The new chat has three card links, "Let's invest", the still placeholder and no chips, and opening it writes nothing (nebula-chat.spec).
- [x] At 390 px the cards swipe and nothing scrolls sideways; axe passes (nebula-chat.spec).
- [ ] Ishar has looked at it in the browser and on a phone.
