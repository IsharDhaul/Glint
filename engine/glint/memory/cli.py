"""`glint fund thesis TICKER` and `glint fund lessons [list|approve|retire|reflect]` (WT-67).

Paper only. The session every lesson is judged on is the fund's clock: the latest session in the
current build (or `--db`). Nothing here moves money, and only `reflect` can call a model.
"""

import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from glint.api.build import build_db_path, connect_read_only, read_pointer
from glint.contracts.config import load_agents
from glint.contracts.enums import LessonStatus, ReflectionMode
from glint.core.paths import Paths
from glint.core.settings import get_settings
from glint.fund import store
from glint.fund.clock import SystemClock
from glint.fund.prices import PriceBook
from glint.llm import format as fmt
from glint.llm.gateway import make_batch_transport, open_gateway
from glint.memory import lessons as ls
from glint.memory import reflection, theses
from glint.memory.read import lessons_response
from glint.user.db import UserDatabase, new_id

console = Console()

lessons_app = typer.Typer(
    help="Lessons from matured decisions: proposed by the weekly reflection, active only once you"
    " approve them (WT-67). Paper only.",
    no_args_is_help=False,
)

DbOption = Annotated[Path | None, typer.Option(help="A build file instead of the current build")]


@dataclass
class _Ctx:
    user_db: UserDatabase
    owner_id: str
    fund: store.FundRecord
    prices: PriceBook
    session: date


@contextmanager
def _open(db: Path | None) -> Generator[_Ctx]:
    paths = Paths.from_settings()
    if db is not None:
        cur = connect_read_only(db)
        row = cur.execute("SELECT value FROM build_meta WHERE key = 'build_id'").fetchone()
        build_id = str(row[0]) if row else db.stem
    else:
        pointer = read_pointer(paths)
        if pointer is None:
            console.print("[red]error:[/red] no build yet: run `glint refresh`")
            raise typer.Exit(1)
        cur = connect_read_only(build_db_path(pointer, paths))
        build_id = pointer.build_id
    try:
        prices = PriceBook.from_build(cur, build_id)
        if not prices.calendar:
            console.print(f"[red]error:[/red] build {build_id} has no {prices.benchmark} bars")
            raise typer.Exit(1)
        user_db = UserDatabase(paths.user_db)
        owner = user_db.ensure().id
        with closing(user_db.connect()) as con:
            f = store.current(con, owner)
        if f is None:
            console.print("No fund yet: start one with `glint fund init`.")
            raise typer.Exit(1)
        session = SystemClock(prices.calendar).session()
        yield _Ctx(user_db, owner, f, prices, session)
    finally:
        cur.close()


# --- glint fund thesis ---------------------------------------------------------------------------


def _cik(con: sqlite3.Connection, owner_id: str, fund_id: str, ticker: str) -> str | None:
    row = con.execute(
        "SELECT cik FROM proposals WHERE owner_id = ? AND fund_id = ? AND upper(ticker) = ?"
        " ORDER BY created_at DESC LIMIT 1",
        (owner_id, fund_id, ticker.upper()),
    ).fetchone()
    return None if row is None else str(row["cik"])


def _frac(x: float | None) -> str:
    return "—" if x is None else fmt.format_frac(x)


def thesis(
    ticker: Annotated[str, typer.Argument(help="The company's ticker")],
    *,
    all_versions: Annotated[
        bool, typer.Option("--all", help="Every version, newest first")
    ] = False,
) -> None:
    """The fund's thesis on a company, version by version (WT-67): the latest, or every version
    with --all. Read only."""
    db = UserDatabase(Paths.from_settings().user_db)
    owner = db.ensure().id
    with closing(db.connect()) as con:
        f = store.current(con, owner)
        if f is None:
            console.print("No fund yet: start one with `glint fund init`.")
            raise typer.Exit(1)
        cik = _cik(con, owner, f.id, ticker)
        found = [] if cik is None else theses.versions(con, owner, f.id, cik)
    if not found:
        why = "the fund has never debated it" if cik is None else "no analyst answer on it has"
        console.print(
            f"No thesis on {ticker.upper()}: {why}"
            + (" passed grounding since theses were recorded (WT-67)." if cik else ".")
        )
        return
    console.print(f"[bold]{ticker.upper()}[/bold] · {len(found)} version(s) · newest first")
    for v in found if all_versions else found[:1]:
        origin = theses.ORIGIN_WORDS[v.origin]
        console.print(
            f"\n[bold]Version {v.version}[/bold] · {origin} · session {v.session or '—'}"
            f" · {v.action.value} · debate {v.debate_id}"
        )
        carried = f" [dim](carried from version {v.thesis_from_version})[/dim]"
        console.print(
            f"  Thesis: {v.thesis or '— (none recorded)'}"
            + (carried if v.thesis_from_version is not None else "")
        )
        console.print(
            f"  p_thesis {_frac(v.p_thesis)} · upside {_frac(v.upside)} · downside"
            f" {_frac(v.downside)} · horizon {v.review_horizon_days or '—'} days"
            "  [dim](the analyst's choices, not facts)[/dim]"
        )
        for k in v.kill_criteria:
            console.print(f"  Kill: {theses.criterion_words(k)}")
        for u in v.key_unknowns:
            console.print(f"  Unknown: {u.question} [dim](resolved by {u.resolved_by})[/dim]")
        if v.cited_claims or v.cited_evidence:
            console.print(f"  Cites: {', '.join([*v.cited_claims, *v.cited_evidence])}")
        console.print(f"  [dim]{v.model} · prompt {v.prompt_version} · build {v.build_id}[/dim]")


# --- glint fund lessons --------------------------------------------------------------------------


def _show(ctx: _Ctx) -> None:
    cfg = load_agents().lessons
    with closing(ctx.user_db.connect()) as con:
        r = lessons_response(con, ctx.owner_id, ctx.fund, ctx.session, cfg, build_id=None)
    console.print(
        f"[bold]Lessons[/bold] · session {ctx.session} · {r.matured_decisions} matured"
        f" decision(s) · {len(r.active)} active (at most {cfg.max_active or '—'})"
    )
    if r.last_reflection is not None:
        x = r.last_reflection
        console.print(
            f"Last reflection: {x.session} · {x.mode.value} · {x.status.value} · {x.note}"
        )
        for d in x.dropped:
            console.print(f"   [dim]dropped: {d.text} ({d.reason})[/dim]")
    if r.empty_reason:
        console.print(f"Nothing proposed: {r.empty_reason}")
    for title, items in (("Proposed", r.proposed), ("Active", r.active), ("Past", r.past)):
        if not items:
            continue
        console.print(f"\n[bold]{title}[/bold]")
        for x in items:
            left = f" · expires {x.expires_on} ({x.days_left} days left)" if x.days_left else ""
            if x.status in (LessonStatus.EXPIRED, LessonStatus.RETIRED):
                left = f" · {x.status.value}"
            console.print(f"  {x.id}{left}\n    {x.text}")
            cites = ", ".join(f"{d.ticker} {d.action.value} {d.session or ''}".strip()
                              for d in x.decisions)  # fmt: skip
            console.print(f"    [dim]cites: {cites}[/dim]")


@lessons_app.callback(invoke_without_command=True)
def lessons_main(typer_ctx: typer.Context, db: DbOption = None) -> None:
    """The lessons queue (the same as `glint fund lessons list`)."""
    if typer_ctx.invoked_subcommand is None:
        with _open(db) as ctx:
            _expire(ctx)
            _show(ctx)


def _expire(ctx: _Ctx) -> None:
    with closing(ctx.user_db.connect()) as con, con:
        gone = ls.expire(con, ctx.owner_id, ctx.fund.id, ctx.session)
    for lid in gone:
        console.print(f"[dim]expired: {lid}[/dim]")


@lessons_app.command(name="list")
def list_cmd(db: DbOption = None) -> None:
    """Proposed, active and past lessons, and the last reflection."""
    with _open(db) as ctx:
        _expire(ctx)
        _show(ctx)


def _lesson(ctx: _Ctx, lesson_id: str) -> ls.StoredLesson:
    """The lesson, if it is one of the current fund's; otherwise say so and stop."""
    with closing(ctx.user_db.connect()) as con:
        try:
            x = ls.get(con, ctx.owner_id, lesson_id)
        except ls.LessonError as exc:
            console.print(f"[red]error:[/red] {exc.message}")
            raise typer.Exit(1) from exc
    if x.fund_id != ctx.fund.id:
        console.print(
            f"[red]error:[/red] lesson {lesson_id} belongs to an earlier fund, not this one"
        )
        raise typer.Exit(1)
    return x


@lessons_app.command()
def approve(
    lesson_id: Annotated[str, typer.Argument(help="The lesson's id, from `list`")],
    reason: Annotated[str | None, typer.Option(help="Why, in your words")] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Don't ask to confirm")] = False,
    db: DbOption = None,
) -> None:
    """Approve a lesson: it enters the analyst's and the PM's inputs until it expires."""
    cfg = load_agents().lessons
    with _open(db) as ctx:
        _expire(ctx)
        x = _lesson(ctx, lesson_id)
        console.print(f"{x.text}")
        if not yes and not typer.confirm(
            f"Approve it for {cfg.expiry_days or '—'} days? It reaches every analyst and PM prompt"
        ):
            raise typer.Exit(1)
        try:
            with closing(ctx.user_db.connect()) as con, con:
                until = ls.approve(con, ctx.owner_id, lesson_id, actor=ctx.owner_id,
                                   session=ctx.session, cfg=cfg, reason=reason)  # fmt: skip
        except ls.LessonError as exc:
            console.print(f"[red]refused:[/red] {exc.message}")
            raise typer.Exit(1) from exc
        console.print(f"Approved: active until {until} (the first day it is no longer active).")


@lessons_app.command()
def retire(
    lesson_id: Annotated[str, typer.Argument(help="The lesson's id, from `list`")],
    reason: Annotated[str | None, typer.Option(help="Why, in your words")] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Don't ask to confirm")] = False,
    db: DbOption = None,
) -> None:
    """Retire a lesson for good: it never reaches a prompt again."""
    with _open(db) as ctx:
        x = _lesson(ctx, lesson_id)
        console.print(f"{x.text}")
        if not yes and not typer.confirm("Retire it for good?"):
            raise typer.Exit(1)
        try:
            with closing(ctx.user_db.connect()) as con, con:
                ls.retire(con, ctx.owner_id, lesson_id, actor=ctx.owner_id,
                          session=ctx.session, reason=reason)  # fmt: skip
        except ls.LessonError as exc:
            console.print(f"[red]refused:[/red] {exc.message}")
            raise typer.Exit(1) from exc
        console.print("Retired.")


@lessons_app.command()
def reflect(
    batch: Annotated[
        bool,
        typer.Option(
            "--batch",
            help="The scheduled run: only when lessons.every_days have passed since the last"
            " reflection, sent as a Message Batch at half price (asked live past batch.deadline)",
        ),
    ] = False,
    db: DbOption = None,
) -> None:
    """Reflect on the fund's matured decisions and propose lessons for you to approve.

    One model call (Opus 5.5, about $0.03; half that batched), none when too few decisions have
    matured or the ladder holds it."""
    config = load_agents()
    settings = get_settings()
    with _open(db) as ctx:
        _expire(ctx)
        if batch:
            with closing(ctx.user_db.connect()) as con:
                if not reflection.due(con, ctx.owner_id, ctx.fund.id, ctx.session, config.lessons):
                    console.print(
                        f"Not due: a reflection ran less than {config.lessons.every_days or '—'}"
                        " days ago on the fund's clock (lessons.every_days)."
                    )
                    return
        gateway = open_gateway(settings, user_db=ctx.user_db)
        transport = make_batch_transport(gateway.cfg, None) if batch else None
        out = reflection.reflect(
            user_db=ctx.user_db, gateway=gateway, config=config, fund_id=ctx.fund.id,
            session=ctx.session, build_id=ctx.prices.build_id,
            mode=ReflectionMode.BATCH if batch else ReflectionMode.LIVE,
            run_id=new_id(), batch=transport,
        )  # fmt: skip
    x = out.reflection
    console.print(f"[bold]Reflection[/bold] · {x.session} · {x.mode.value} · {x.status.value}")
    console.print(f"  {x.note}")
    for n in out.notes:
        console.print(f"  [dim]note: {n}[/dim]")
    for d in x.dropped:
        console.print(f"  dropped: {d.text} [dim]({d.reason})[/dim]")
    if x.cost_usd is not None:
        console.print(f"  model {x.model} · prompt {x.prompt_version} · cost ${x.cost_usd:.4f}")
    if out.lesson_ids:
        console.print(
            "Proposed, waiting for you: `glint fund lessons list`, then approve or retire."
        )
