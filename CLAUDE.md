# Glint

Fundamentals-first US stock screener. Python engine (uv, DuckDB, polars, FastAPI) + Next.js UI.
Full spec: docs/SPEC.md · Worktree rules: docs/worktrees/README.md · Status: docs/STATUS.md
**Start here:** PLAN.md is the working plan after v0.1.0 (waves 5–10: research, pitches, a paper fund run by agents); each worktree's brief is in docs/worktrees/. After the Lamplight UI (WT-40 to WT-51): WT-52 to WT-56, rows in docs/STATUS.md.

## Principles (never break)
1. **If a number matters, it comes from the source document.** SEC XBRL filings are tier 1. Market prices are a labelled tier 2. AI never supplies numbers.
2. **State your definition.** Every metric carries its formula, inputs (XBRL tags), period basis (TTM/FY/MRQ) and unit. The UI shows them.
3. **Never fabricate.** A missing value is `null` with a **reason code**: "—" in the UI means *missing*, "n/m" means *not meaningful*. No estimates, no fills, no silent zeros.
4. **Compute it yourself.** Glint never imports vendor-computed ratios.
5. **Research asks questions; the fund makes calls.** Flags, research pages and reports describe and ask, with the evidence attached. Only the paper fund's agents decide, inside a written mandate, and every decision is logged with its reasons and its outcome.
6. **Universe honesty.** Glint always shows what's excluded and why. It never implies the screen covers companies it doesn't.
7. **Comparability before cleverness.** If two companies' numbers aren't comparable (sector, currency, accounting standard), Glint says so instead of ranking them side by side.
8. **Thresholds live in config, never in code.** That covers `config/thresholds.yaml`, `config/metrics.yaml` and `config/presets/`.
9. **Never lose user data.** Pipeline rebuilds can't touch anything in the user database, which lives in a separate database file.
10. **Code computes; the model writes.** Every number comes from a filing, a price or a calculation in code. A model writes prose, and it chooses assumptions, sizes and conviction within ranges set in config. Those choices are labelled as choices, never shown as facts. Any number in a model's prose must appear in its inputs or in its own structured answer. Otherwise the answer is retried once and then replaced by the plain view.
11. **Limits are code.** The mandate is enforced by a pure function, at proposal time and again at decision time. No agent, prompt or setting overrides it.
12. **The ledger is append-only.** Fund records are never updated or deleted; corrections are new rows. Every decision stores the agent, model, prompt version, inputs (build id, accessions) and grounding result.
13. **Fiction is labelled and stays fictional.** Fictional transcripts are about fictional companies, are labelled wherever they appear, and can never be attached to a real company. Illustrative content anywhere in the UI is labelled.
14. **Paper only.** Nothing in Glint can move real money. A broker other than the paper broker needs the real-money gate in PLAN.md §9.4.

## Commands
| Command | What it does | Status |
|---|---|---|
| make setup | uv sync + npm ci | live |
| make check | lint + typecheck + tests (engine + web) | live |
| make contracts | regenerate OpenAPI, JSON Schema, TS types | live |
| make test | tests only (engine + web) | live |
| make perf | timing budgets (`perf` marker; CI runs them, `make check` doesn't) | live |
| make e2e | Playwright against mock mode (`npx playwright install chromium` once) | live |
| make docs | regenerate docs/metrics.md | live |
| make dev-api | API with reload on `${GLINT_API_PORT:-8000}` | live |
| make dev-web | UI on `${PORT:-3000}` (`NEXT_PUBLIC_GLINT_MOCK=1` for mock mode) | live |
| make fixtures | = glint fixtures sec (network; needs GLINT_SEC_USER_AGENT in .env) | live |
| make synthetic | = glint fixtures synthetic | live |
| make dev | API + web together (ports from env, then .env; one Ctrl-C stops both) | live |
| glint fixtures sec | real trimmed SEC fixtures for Appendix D → engine/tests/fixtures/sec | live |
| glint fixtures sec-text | real filings (AAPL 10-K/10-Q, TSM, ASML, NTR 40-F), trimmed without changing their text → engine/tests/fixtures/sec-text (network) | live |
| glint fixtures synthetic [--n 6000] [--seed 7] | synthetic build + data/current.json + web/mocks | live |
| glint ingest sec [--no-download] [--force-extract] [--covers-only] | download + extract SEC bulk files, fetch cover-page share classes of new 10-K/10-Qs (raw/sec-covers), build companies.parquet; --covers-only: just the covers | live |
| glint universe --summary / glint universe TICKER / --up-c-candidates | universe counts / one company / multi-class covers the Up-C logic leaves alone (review list) | live |
| glint ingest prices [--backfill N] | daily bars | live |
| glint price TICKER | bars + price stats | live |
| glint financials TICKER [--basis fy\|q\|ttm\|mrq] [--periods N] [--sources] / --coverage [--write DB] [--facts-dir DIR] | normalized series / universe coverage | live |
| glint screen PRESET-OR-FILE [--synthetic] [--explain] [--show N] | run a screen in the terminal (funnel, results, near misses; --explain prints SQL + params) | live |
| glint metrics TICKER [--category c] [--explain id] [--db PATH] | metrics from a build, by category; --explain: formula, inputs (value, period, tag, accession), result | live |
| glint audit [--db PATH] [--top N] [--extremes N] | §4.6 rules, per-metric distributions, P0 null rates (default universe) | live |
| glint refresh [--no-download] [--skip-prices] [--only/--from STAGE] [--dry-run] | full pipeline, build-then-swap; report in data/reports/<build_id>.md | live |
| make schedule-install / schedule-remove | optional launchd job: glint refresh at 09:15 London | live |
| glint serve [--port] [--no-reload] | API (uvicorn, reload on) on `GLINT_API_PORT` | live |
| glint smoke [--expectations FILE] | presets, Appendix D lookups, search cases on the current build; exit 1 on failure | live |
| glint user backup | dated copy of data/user.sqlite in ~/GlintData/backups/ (SQLite backup API) | live |
| glint llm usage / glint llm record SUITE | month-to-date model spend against the budget / record model answers for a test suite (costs money) | live |
| glint text TICKER [--10q] [--accession A] [--json] [--all] | latest annual report (or 10-Q) as sections and verbatim excerpts with offsets: business one-liner, risk headings, customers at 10%+, dated expiries, keyword counts; fetched once into raw/sec-text, cached per extractor version | live |
| glint valuation TICKER [--dcf growth=8 discount=9 terminal=3 years=10] [--no-comps] [--db PATH] | DCF inputs with sources, DCF and reverse DCF (percent; config defaults for any left out), comps | live |
| glint research TICKER [--no-llm] | a sourced research report (plain view without a model) | live |
| glint calls synth [--seed 7] [--out DIR] / glint calls read CALL_ID [--from DIR] [--no-save] | fictional transcripts (12 companies × 8 calls, true labels beside each) in raw/calls/fictional, name-checked against the build / a stress read: rates per 1,000 management words by section, Q&A − prepared, percentile against the company's own earlier calls, evidence spans; saved to user.sqlite | live |
| glint calls eval [--seed 7] [--only generator\|hard] [--limit N] [--no-save] | question classifier (fast model) on every fictional question plus evals/calls/hard_cases.yaml: precision and recall per label, misses, cost; writes evals/calls/runs/<time>.json and saves each call's labels for the stress read (raw/calls/classified). Costs money (~$0.07) | live |
| glint pitch TICKER [--long\|--short] [--no-llm] [--pptx FILE] | a pitch from the latest stored research report: figures and sizing per slide, and a model's words on five sections (thesis, variant view, catalysts, risks, what would change our mind; about $0.04), each checked so every figure is the report's; a section that fails says why and keeps its figures. --no-llm: the plain pitch. Optional PowerPoint deck | live |
| glint fund init [--capital N] / nav [--tail N] / ledger [--tail N] / replay [--scenario FILE] | the paper fund: start it at the build's last session; NAV against SPY with positions and risk; the hash-chained ledger; process every unprocessed session and audit the invariants (--scenario: a throwaway fund, never data/user.sqlite) | live |
| glint fund run | one agent-room run over the fund's saved screens | live |
| glint fund review [--dry-run] | review each holding that is due (a week since the last look, a filing no look has read, a 2σ close, an exit trigger or the drawdown brake coming near), at most `reviews.max_per_session` a session: hold by default, and a trade needs evidence newer than the last look and stops at your decision (about $0.06 a hold); --dry-run lists what is due and why, with no model call and nothing written | live |
| glint fund thesis TICKER [--all] / glint fund lessons [list \| approve ID \| retire ID \| reflect [--batch]] [--reason R] [--yes] | the fund's thesis on a company, one version per grounded analyst answer (a review's hold carries the last one forward); only the latest reaches a debate or review / lessons from matured decisions (a 30-day outcome review): `reflect` asks Opus once (about $0.03, none when fewer than 3 have matured or the ladder holds it), code keeps a lesson only if it cites at least 3 matured decisions; nothing reaches a prompt until you approve it (with a confirm), an approval lasts 90 days, at most 10 active; a lesson is advice for the analyst and the PM, never a limit; `reflect --batch` is the weekly run (every 7 days on the fund's clock, batched, live past `batch.deadline`) | live |
| make eval-agents | agent eval set (manual, costs money) | live |
| make eval-nebula | Nebula's chat eval set: twenty questions on the frozen Adobe world and the synthetic build, four scores (manual, costs money, about $0.50) | live |
| glint evidence TICKER --since DATE [--json] [--no-llm] / glint evidence eval [--limit N] | filings since a date as evidence items by id (accession + offsets), each with the session it is available from: 10-K/10-Q/8-K (items 2.02, 7.01, 8.01), the 8-K press release, risk headings added or removed against the previous 10-K, guidance sentences quoted verbatim with the fast model's label (a choice; about $0.002 a release) / score the labels on 20 real releases labelled by Claude, not yet reviewed by a person (evals/evidence; costs money) | live |
| glint nebula ask "QUESTION" [--model ID] [--effort LEVEL] [--chat ID] / glint nebula chats | ask Nebula in a saved chat: each step as it is stored (the read-only tool it called and what came back), then the answer with its cited figures and their accessions, or why there is none; a reply stops at `budget.run_usd` (about $0.02 to $0.07 on Sonnet 5.5 at medium) and costs nothing without a key / list the saved chats | live |

## Conventions
- Percentages are fractions everywhere (0.15). pp stored as fractions. Multiples are x.
- One gateway per source: SEC → core/http.py; prices → PriceProvider. No other network calls.
- Pure core (periods, metrics, DSL, ranking) with unit tests; I/O at the edges.
- Tests: real trimmed fixtures + synthetic build; never network, never real data dirs.
- Generated files (contracts/*.json, web/src/lib/api/types.ts, docs/metrics.md) are never hand-edited.
- Each worktree edits only the paths it owns (docs/worktrees/README.md §8.4).
- Decisions: one dated line in docs/decisions/WT-NN.md for every non-obvious choice.
- Never merge a PR unless `gh pr checks <n>` shows every check passing and `mergeStateStatus` is CLEAN. The repo is public; a ruleset on `main` also requires a PR and the engine, web and contracts checks, and blocks force pushes and deletion.

## Gotchas
- companyfacts fy/fp describe the filing, not the period — use start/end.
- Q4 is never filed: Q4 = FY − 9M YTD.
- Capex/dividends/buybacks are positive outflows in XBRL.
- `Liabilities` often untagged; `LongTermDebt` may include the current portion.
- DuckDB: one writer per file; API is read-only; builds swap via data/current.json.
- User data is data/user.sqlite (WAL, forward-only migrations in engine/glint/user/migrations/); every user row has owner_id; insert-only tables reject UPDATE/DELETE by trigger.
- Only engine/glint/llm/ imports the Anthropic SDK; tests replay recordings (a missing recording fails).
- Free Massive plan: 5 calls/min, end-of-day, never "today".
- Tests: build Settings with `tests.conftest.make_settings(...)` (ignores env and .env); use the `db_dir` fixture for code that reads global settings.
- Web pins TypeScript 5.x: openapi-typescript and typescript-eslint don't support TS 7 yet.
- SEC: User-Agent with contact required; ≤ 8 req/s; bulk files for the universe.

## Lessons loop
Mistakes become rules so the same one never happens twice. Lessons live in LESSONS.md, loaded at the end of this file.
- **When.** Straight after Ishar corrects you, a check or test fails because of something you assumed, you undo your own change, or you find your work broke a principle above. Fix the problem first, then write the lesson in the same session without being asked.
- **How.** Append one line to LESSONS.md: `- YYYY-MM-DD · area · rule (why: what went wrong)`. Write the rule as an instruction for next time, specific enough to act on ("Run `make contracts` after changing an API model", not "be careful with contracts"). Tell Ishar in one sentence what you added.
- **Check first.** Read LESSONS.md before adding. If a line already covers it, sharpen that line instead of adding another. If a mistake repeats despite a lesson, the lesson was too weak: rewrite it, and add a test or a check in code where the rule can be enforced.
- **Leave out.** One-offs that can't recur, general coding advice, anything already in this file or the docs, secrets.
- **Promote.** A lesson that has held or come up twice moves into Conventions or Gotchas here and is deleted from LESSONS.md. Never edit Principles; they change only when Ishar says so. Keep LESSONS.md under 40 lines by merging and promoting.
- **Automatic.** This runs in the background: never ask whether to add a lesson, and never stop the task to do it. `.claude/settings.json` lets you edit LESSONS.md without a permission prompt, and a hook (`.claude/hooks/lessons-nudge.sh`) adds a reminder to your context when Ishar's message reads like a correction. The hook is a nudge, not a judge: also write a lesson for the other triggers above, which it can't see.
- **Worktrees.** LESSONS.md is the one shared file any worktree may append to (an exception to docs/worktrees/README.md §8.4). Commit the line with your PR; on a conflict keep both sides' lines.

@LESSONS.md
