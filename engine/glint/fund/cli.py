"""`glint fund`: the paper fund (WT-26). Paper only (principle 14). `run` is WT-33's.

glint fund init [--capital 1000000] [--name ...]   start the fund at the build's last session
glint fund replay                                  process every session up to the build's
                                                   last, then audit every invariant
glint fund replay --scenario FILE [--out DB]       a throwaway fund from a scenario file
glint fund nav [--tail N]                          NAV per session against SPY, and risk
glint fund ledger [--tail N]                       ledger events, and whether the chain verifies
glint fund scorecard [--json]                      against SPY and shadow books (WT-63)
"""

import sqlite3
import tempfile
from datetime import date
from pathlib import Path
from typing import cast

import duckdb
import typer
from rich.console import Console
from rich.table import Table

from glint.agents import cli as agents_cli
from glint.agents.store import LIMIT_CHECKER, ROOM_ERROR
from glint.api.build import build_db_path, connect_read_only, read_pointer
from glint.core.paths import Paths
from glint.fund import book as books
from glint.fund import broker, engine, ledger, risk, store
from glint.fund import replay as replays
from glint.fund.audit import AuditResult
from glint.fund.engine import SessionResult
from glint.fund.prices import PriceBook
from glint.fund.views import nav_points
from glint.memory import cli as memory_cli
from glint.scorecard import cli as scorecard_cli
from glint.user.db import UserDatabase

app = typer.Typer(help="Paper fund (WT-26; run: WT-33). Paper only.", no_args_is_help=True)
console = Console()


def _build(db: Path | None) -> tuple[duckdb.DuckDBPyConnection, PriceBook]:
    if db is not None:
        con = connect_read_only(db)
        row = con.execute("SELECT value FROM build_meta WHERE key = 'build_id'").fetchone()
        return con, PriceBook.from_build(con, str(row[0]) if row else db.stem)
    paths = Paths.from_settings()
    pointer = read_pointer(paths)
    if pointer is None:
        console.print(
            "[red]error:[/red] no build yet: run `glint fixtures synthetic` or `glint refresh`"
        )
        raise typer.Exit(1)
    con = connect_read_only(build_db_path(pointer, paths))
    prices = PriceBook.from_build(con, pointer.build_id)
    if not prices.calendar:
        console.print(f"[red]error:[/red] build {pointer.build_id} has no {prices.benchmark} bars")
        raise typer.Exit(1)
    return con, prices


def _user() -> tuple[sqlite3.Connection, str]:
    db = UserDatabase(Paths.from_settings().user_db)
    owner = db.ensure()
    return db.connect(), owner.id


def _fund(con: sqlite3.Connection, owner_id: str) -> store.FundRecord:
    f = store.current(con, owner_id)
    if f is None:
        console.print("No fund yet: start one with `glint fund init`.")
        raise typer.Exit(1)
    return f


def _money(x: float | None) -> str:
    return "—" if x is None else f"{x:,.2f}"


def _pct(x: float | None, places: int = 2) -> str:
    return "—" if x is None else f"{x:+.{places}%}"


@app.command()
def init(
    capital: float | None = typer.Option(None, help="Starting capital in USD (config default)"),
    name: str = typer.Option(store.DEFAULT_NAME, help="The fund's name"),
    db: Path | None = typer.Option(None, help="Build DuckDB file (default: current build)"),
) -> None:
    """Start the paper fund at the build's last session, with the default mandate."""
    _, prices = _build(db)
    con, owner = _user()
    try:
        f = engine.open_fund(con, owner, prices, capital=capital, name=name)
    except store.FundExistsError as exc:
        console.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(1) from exc
    console.print(
        f"Started [bold]{f.name}[/bold] (paper only) with {_money(f.starting_capital)} USD"
        f" on {f.inception}, mandate v1 from config/mandate.yaml, human mode."
    )
    console.print(
        f"fund {f.id} · build {prices.build_id} · user db {Paths.from_settings().user_db}"
    )


def _sessions_table(rows: list[SessionResult]) -> Table:
    t = Table(title="Sessions processed (price return only)")
    for c in ("session", "cash", "positions", "NAV", "SPY", "drawdown", "fills", "rejected"):
        t.add_column(c, justify="right")
    for r in rows:
        t.add_row(
            r.session.isoformat(),
            _money(r.cash),
            _money(r.positions_value),
            _money(r.nav),
            _money(r.spy_close),
            _pct(r.drawdown),
            str(r.fills),
            str(r.rejections),
        )
    return t


def _print_audit(a: AuditResult) -> None:
    status = "[green]verified[/green]" if a.chain.ok else f"[red]BROKEN[/red] ({a.chain.reason})"
    console.print(f"hash chain: {status} over {a.chain.checked} events")
    console.print(
        f"invariants: {a.sessions} sessions, {a.fills} fills checked —"
        + (" [green]all hold[/green]" if a.ok else f" [red]{len(a.violations)} violations[/red]")
    )
    for v in a.violations:
        console.print(f"  [red]✗[/red] {v}")


@app.command()
def replay(
    scenario: Path | None = typer.Option(None, help="Scenario YAML: replay a throwaway fund"),
    out: Path | None = typer.Option(None, help="With --scenario: write its user.sqlite here"),
    through: str | None = typer.Option(None, help="Last session to process (default: build's)"),
    db: Path | None = typer.Option(None, help="Build DuckDB file (default: current build)"),
) -> None:
    """Process the fund over past sessions with the replay clock, then audit every invariant."""
    _, prices = _build(db)
    end = date.fromisoformat(through) if through else None
    if scenario is not None:
        sc = replays.load_scenario(scenario)
        if end is not None:
            sc = sc.model_copy(update={"end": end})
        target = out or Path(tempfile.mkdtemp(prefix="glint-replay-")) / "user.sqlite"
        con, run = replays.run_scenario(prices, sc, target)
        console.print(f"scenario {scenario.name} → {target} (never data/user.sqlite)")
        for o, ack in run.acks:
            if not ack.accepted:
                console.print(
                    f"  rejected: after {o.after} {o.side} {o.quantity:g} {o.ticker}: {ack.reason}"
                )
    else:
        con, owner = _user()
        f = _fund(con, owner)
        run = replays.replay_fund(con, owner, f.id, prices, end)
    console.print(_sessions_table(run.sessions))
    if not run.sessions:
        console.print("Nothing to process: every session in the build is already in the ledger.")
    assert run.audit is not None
    _print_audit(run.audit)
    if not run.audit.ok:
        raise typer.Exit(1)


@app.command()
def nav(
    tail: int = typer.Option(20, help="Sessions to show"),
    db: Path | None = typer.Option(None, help="Build DuckDB file (default: current build)"),
) -> None:
    """NAV per session against SPY (price return only), positions and risk."""
    _, prices = _build(db)
    con, owner = _user()
    f = _fund(con, owner)
    pts = nav_points(con, owner, f.id)
    if not pts:
        console.print("No NAV yet: run `glint fund replay`.")
        raise typer.Exit(0)
    first_spy = pts[0].spy_close
    t = Table(title=f"{f.name} · NAV against SPY (price return only)")
    for c in ("session", "NAV", "cash", "fund return", "SPY", "SPY return", "drawdown"):
        t.add_column(c, justify="right")
    for p in pts[-tail:]:
        spy_ret = p.spy_close / first_spy - 1 if p.spy_close and first_spy else None
        t.add_row(
            p.session.isoformat(),
            _money(p.nav),
            _money(p.cash),
            _pct(p.nav / f.starting_capital - 1),
            _money(p.spy_close),
            _pct(spy_ret),
            _pct(p.drawdown),
        )
    console.print(t)
    last = pts[-1].session
    b = books.book_at(con, owner, f.id, f.starting_capital, last)
    positions = broker.positions_view(b, prices, last)
    if positions:
        pt = Table(title=f"Positions at the {last} close")
        for c in ("ticker", "sector", "shares", "close", "value", "weight", "cost"):
            pt.add_column(c, justify="right")
        for p in positions:
            flag = " (frozen)" if p.frozen else ""
            pt.add_row(
                p.ticker + flag,
                p.sector.value if p.sector else "—",
                f"{p.quantity:,.4g}",
                _money(p.close),
                _money(p.value),
                _pct(p.weight, 1).lstrip("+"),
                _money(p.cost_basis),
            )
        console.print(pt)
    r = risk.report(pts, positions, b.cash)
    console.print(
        f"cash {_pct(r.cash_weight, 1).lstrip('+')} · drawdown {_pct(r.drawdown)} (worst"
        f" {_pct(r.max_drawdown)}) · volatility {_pct(r.volatility, 1).lstrip('+')}"
        f" · beta {'—' if r.beta is None else f'{r.beta:.2f}'} over {r.returns_used} daily returns"
    )
    for k, note in r.notes.items():
        console.print(f"  {k}: — {note.message}")
    if r.by_sector:
        console.print("sectors: " + ", ".join(f"{s} {w:.1%}" for s, w in r.by_sector.items()))


@app.command(name="ledger")
def ledger_cmd(tail: int = typer.Option(20, help="Events to show (from the end)")) -> None:
    """Ledger events, newest last, and whether the hash chain verifies."""
    con, owner = _user()
    f = _fund(con, owner)
    t = Table(title=f"{f.name} · ledger (append-only, hash-chained)")
    for c in ("seq", "session", "event", "detail", "hash"):
        t.add_column(c)
    for e in ledger.events(con, owner, f.id, tail=tail):
        t.add_row(
            str(e.seq),
            e.session.isoformat() if e.session else "—",
            e.event_type.value,
            _detail(e.event_type.value, e.payload),
            e.hash[:12],
        )
    console.print(t)
    check = ledger.verify_fund(con, owner, f.id)
    if check.ok:
        console.print(f"hash chain: [green]verified[/green] over {check.checked} events")
    else:
        console.print(f"hash chain: [red]BROKEN[/red] at seq {check.first_bad_seq}: {check.reason}")
        raise typer.Exit(1)


def _num(v: object, spec: str) -> str:
    return format(v, spec) if isinstance(v, (int, float)) else "—"


def _detail(kind: str, p: dict[str, object]) -> str:
    side, ticker = p.get("side"), p.get("ticker")
    match kind:
        case "fill":
            return (
                f"{side} {_num(p['quantity'], 'g')} {ticker} @ {_num(p['price'], ',.4f')}"
                f" (close {_num(p['close'], ',.4f')})"
            )
        case "order":
            return f"{side} {_num(p['quantity'], 'g')} {ticker} → close of {p['fills_at_close_of']}"
        case "order_rejected":
            return f"{side} {ticker}: {p['reason']}"
        case "nav":
            return (
                f"NAV {_num(p['nav'], ',.2f')} · cash {_num(p['cash'], ',.2f')}"
                f" · SPY {_num(p['benchmark_close'], ',.2f')} · dd {_num(p['drawdown'], '+.2%')}"
            )
        case "split_adjustment":
            return (
                f"{ticker} {_num(p['split_from'], 'g')}→{_num(p['split_to'], 'g')}:"
                f" {_num(p['quantity_before'], 'g')} → {_num(p['quantity_after'], 'g')} shares"
            )
        case "ticker_frozen" | "mode_change":
            return str(p.get("message", ""))
        case "fund_init":
            return f"{p['name']} · {_num(p['starting_capital'], ',.0f')} USD · paper only"
        case "mandate_version":
            return f"mandate v{p['version']}"
        case "outcome_review":
            return (
                f"{ticker} {p['horizon_days']}d: {_num(p['price_return'], '+.2%')}"
                f" vs SPY {_num(p['spy_price_return'], '+.2%')}"
            )
        case "proposal":
            filings = _count(p.get("accessions"))
            return (
                f"{p.get('action')} {ticker} ({p.get('direction')}) · held"
                f" {_num(p.get('opening_size'), '.1%')} · report {_short(p.get('report_id'))}"
                f" · {filings} filing{'' if filings == 1 else 's'}"
            )
        case "limit_check":
            n = _count(p.get("failed"))
            verdict = "passed" if p.get("passed") else f"{n} limit{'' if n == 1 else 's'} failed"
            return (
                f"{p.get('stage')}: {verdict} · largest {_num(p.get('max_size'), '.1%')}"
                f" · mandate v{p.get('mandate_version')}"
            )
        case "decision":
            size = p.get("size")
            at = f" at {_num(size, '.1%')}" if size is not None else ""
            actor = (
                "the limit checker"
                if p.get("actor") == LIMIT_CHECKER
                else "the room (stopped on an error)"
                if p.get("actor") == ROOM_ERROR
                else "you"
                if p.get("mode") == "human"
                else "the PM (autonomous)"
            )
            n = _count(p.get("turns"))
            cost = p.get("cost_usd")
            spent = f"${cost:,.4f}" if isinstance(cost, (int, float)) else "—"
            return (
                f"{p.get('outcome')} {ticker}{at} · by {actor} · {n} turn{'' if n == 1 else 's'}"
                f" · model {spent}"
            )
        case "no_action":  # WT-64: a debate that ended with no action
            prob = p.get("p_thesis")
            by = (
                "the analyst"
                if not p.get("forced")
                else "code (no p_thesis to compare)"
                if prob is None
                else "code (p_thesis below the threshold)"
            )
            at = f" · p_thesis {_num(prob, '.1%')} (its estimate)" if prob is not None else ""
            n = _count(p.get("turns"))
            cost = p.get("cost_usd")
            spent = f"${cost:,.4f}" if isinstance(cost, (int, float)) else "—"
            return (
                f"{ticker} · {p.get('reason')} · by {by}{at} · {n} turn{'' if n == 1 else 's'}"
                f" · model {spent}"
            )
        case "review":  # WT-66: the analyst's answer in a holding review
            if not p.get("hold"):
                said = f"{p.get('answer')} proposed"
            elif not p.get("forced"):
                said = f"hold ({p.get('reason')})"
            else:
                said = f"hold ({p.get('reason')}, by code: the analyst answered {p.get('answer')})"
            prob = p.get("p_thesis")
            at = f" · p_thesis {_num(prob, '.1%')} (its estimate)" if prob is not None else ""
            shown = _count(p.get("evidence_shown"))
            cost = p.get("cost_usd")
            spent = f"${cost:,.4f}" if isinstance(cost, (int, float)) else "—"
            return (
                f"{ticker} · {said}{at} · {shown} new filing{'' if shown == 1 else 's'} shown"
                f" · model {spent}"
            )
        case _:
            return ""


def _count(items: object) -> int:
    return len(cast("list[object]", items)) if isinstance(items, list) else 0


def _short(ref: object) -> str:
    return ref[:8] if isinstance(ref, str) and ref else "—"


app.add_typer(agents_cli.run_app, name="run")
app.add_typer(agents_cli.review_app, name="review")  # WT-66
app.add_typer(scorecard_cli.app, name="scorecard")  # WT-63
app.command(name="thesis")(memory_cli.thesis)  # WT-67
app.add_typer(memory_cli.lessons_app, name="lessons")  # WT-67
