# Dune: design direction after Lamplight

Decided with Ishar on 8 Dec 2026. This replaces `HANDOFF.md` §2 (tokens), §4 (the forest system) and the forest copy.
Layouts, routes and components from WT-40 to WT-51 stay unless a brief below changes them.

**Reference.** The mock canvas: https://claude.ai/artifact/TGEhwMrBA9Zytsa2E67jWD (12 artboards; the artboards win over this text where they differ).
Motion has its own spec: `docs/design/MOTION.md`.

## 1. Positioning

Glint is a tool for analysts. The home page is a prompt: you ask, the agent answers with sourced work.

- Headline: **Your own Analyst**
- Line above it: **Nebula, Glint's own Agentic Hedge Fund**
- Lead: Nebula screens 7,955 SEC filers, writes the research and builds the pitch. Every figure links to its source.
- The agent is **Nebula**. It is the only product name (D11). Where a model is shown, it is shown by Anthropic's own name (Haiku 5.5, Sonnet 5.5, Opus 5.5), and effort by Anthropic's levels (Low, Medium, High, Extra high, Max). Which model does which job still lives in `config/`.
- Nebula has its own page, `/nebula` (D12): a composer, the thread, earlier chats on the left. Typing in Home's bar takes you there.

## 2. Decisions (8 Dec 2026)

| # | Decision | Why |
|---|---|---|
| D1 | Night sky replaces the forest. No stock photos of places. | The forest read as generated, and the metaphors made people translate. |
| D2 | Palette is Dune: espresso ground, sand ink, copper accent. | Chosen from four options; warm and quiet on dense pages. |
| D3 | The sky is real telescope photography, graded to the palette, at about 16% strength. | "Hyper realistic", but never louder than the content. |
| D4 | Motion is calm. Stars follow the cursor; the sky moves with scroll; home exhibits grow under the cursor. | See `MOTION.md`. |
| D5 | The agent is named Nebula; the fast model Spark (the Spark name was retired by D11). | A light word, like Glint. |
| D6 | Remove "Educational tool. Not investment advice." and "Paper money only" from the product UI and the deck. | Ishar's call. Provenance labels stay (D7). |
| D7 | "Illustrative sample", "Fictional company" and "Synthetic build" labels stay everywhere. | Principles 3 and 13 are not wording. |
| D8 | The call reader is hidden: no nav link, no home section, routes off behind a flag. Engine and API stay. | A feature for later. |
| D9 | The agent room is laid out like an agent session: one transcript, tool rows, a plan beside it, the decision where the composer would be. | It is a session; it should read like one. |
| D10 | Titles and main figures are larger; captions and labels smaller. | Hierarchy was flat. |
| D11 | (11 Dec 2026) Spark is retired. Nebula is the only product name; models and effort are shown by Anthropic's names. Replaces the Spark half of D5 and §1's "names only". | Ishar's call: one name to learn, and the model you pick is the model you see. |
| D12 | (11 Dec 2026) Nebula has its own page, `/nebula`, laid out like a chat, with a model behind it. Home's bar carries you there as you type. | See `docs/nebula/CHAT.md`; the arrival is `MOTION.md` §9a. |
| D13 | (13 Dec 2026) Nebula's new chat is laid out like Claude's: three cards across the top (the stock last viewed, the fund against SPY, the fund's latest call), Nebula's mark (the Southern Ring, graded) beside **Let's invest** in the wordmark serif, one boxed composer saying "How can I help you today?", the model and effort as plain words under it. No example chips, no lead. Quiet controls show an outline only under the pointer (the `ghost` utility). The composer is 672 px on Home and `/nebula`. | Ishar's call, from a screenshot of Claude's new chat; WT-75. |

D6 changes a line in `CLAUDE.md` and in the engine's CLI output. WT-57 does that edit and nothing else in those files.

## 3. Tokens

Role names are unchanged; only values move. All colours go through `web/src/app/tokens.css`. No raw colours in components.

| Role | Value | Notes |
|---|---|---|
| ground | `#110E0B` | page |
| surface (card) | `#1B1611` at 86% over the sky | |
| raised | `#251E17` at 90% | |
| well | `#0A0806` | tables, code, chart beds |
| ink | `#EDE3CF` | titles, values |
| body | `#C4B8A2` | |
| muted | `#978B79` | captions; 4.5:1 on ground and on card |
| accent | `#C98A52` | one primary action per view; links |
| accent-soft | `#D8B48A` | hover, labels, constellation lines |
| highlight | `#F0C987` | focus ring, the one selected thing |
| hairline | ink at 10% / strong 34% | |
| up | `#7FB6EE` | never the accent |
| down | `#E5605A` | red, so it cannot be confused with copper |
| paper (pitch slide) | `#EDE3CF` ground, `#1C1611` ink, `#7A4E2A` and `#C98A52` bars | the deck uses the same four |

Text on accent is `#1B1611`. Check every pair with the contrast test that WT-40 added.

## 4. Type

| Role | Face | Size at 1440 |
|---|---|---|
| Wordmark | Cormorant Garamond 700 (unchanged) | 34 |
| Display (h1, scene titles, stats) | Schibsted Grotesk 600, tracking -0.035em | home h1 `clamp(60px, 9.6cqw, 140px)`; page h1 `clamp(44px, 6.6cqw, 96px)`; scene title `clamp(44px, 5.2cqw, 74px)`; stat `clamp(56px, 7.4cqw, 108px)` |
| Body | Atkinson Hyperlegible Next (unchanged) | 15/22; lead 23/34; scene body 20/31 |
| Numbers | IBM Plex Sans, tabular (unchanged) | |
| Caption | body face | 11/15 |

Fraunces goes. Sizes are container-relative (`cqw`), so a narrow pane scales the type, not the window.

## 5. Copy

- Say what the thing is. "Saved screens", not "The paths you have walked".
- No metaphor for a label. No forest, river or weather words anywhere.
- Short. A lead is one sentence or two.
- Example prompts are full requests: "Find quality compounders under 20x earnings", "Pitch Adobe long, ten slides".
- Titles per page are in the artboards. Copy changes ride with the page's brief.

## 6. Sky assets

Four public images, graded once and committed under `web/public/sky/`:

| File | Source (images.nasa.gov id) | Credit |
|---|---|---|
| `cliffs.jpg` | `carina_nebula` (Webb NIRCam, Cosmic Cliffs) | NASA, ESA, CSA, STScI |
| `orion.jpg` | `PIA01322` (Spitzer and Hubble, Orion) | NASA/JPL-Caltech/STScI |
| `lagoon.jpg` | `GSFC_20171208_Archive_e000671` (Hubble, Lagoon) | NASA, ESA |
| `cluster.jpg` | `GSFC_20171208_Archive_e000191` (Hubble, globular cluster) | NASA, ESA |

- `docs/design/dune/grade-sky.py` is the script that graded them for the mocks (luminance to a copper and sand ramp, bright stars kept white, soft irregular edge to black). WT-57 moves it to `web/scripts/` and commits its output.
- The footer carries one line: "Sky: NASA, ESA, CSA, STScI, JPL-Caltech". Confirm each image's usage terms before merging WT-57 and record them in `docs/decisions/WT-57.md`.
- A Higgsfield loop of the Cosmic Cliffs (a slow fly-through) is an optional upgrade for the home hero. It needs the Higgsfield connector signed in. If made, it sits behind the same mask at the same strength, pauses off screen, and never plays under reduced motion.

## 7. Worktrees

| WT | Name | Needs | Size |
|---|---|---|---|
| 57 | dune-design-system | — | L |
| 58 | sky-engine | 57 | L |
| 59 | home-nebula | 57, 58 | L |
| 60 | agent-room-session | 57 | L |
| 61 | hide-calls | — | S |
| 62 | dune-rollout | 57, 58 | L |

Order: 57 and 61 first (61 is independent), then 58 and 60 together, then 59, then 62. At most three in flight.

Wave 15 (WT-70 to WT-73) builds Nebula's page and the arrival: `docs/nebula/CHAT.md`.

Done means what `HANDOFF.md` §7 says, plus: 60 frames a second on the home page on a 2020 laptop; reduced motion shows final states with a still sky; nothing in the product UI says "not investment advice".
