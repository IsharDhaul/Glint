"""The API's and the CLI's views of theses and lessons (contracts/memory.py). Reads never write:
an approval past its `expires_on` reads as expired whether or not its row exists yet."""

import sqlite3
from datetime import date

from glint.contracts.config import LessonsConfig
from glint.contracts.enums import LedgerEventType, LessonStatus, ProposalAction
from glint.contracts.memory import (
    Lesson,
    LessonDecision,
    LessonsResponse,
    LessonsSettings,
    ThesisResponse,
)
from glint.fund import store
from glint.memory import lessons as ls
from glint.memory import reflection, theses
from glint.scorecard import read as score_read


def thesis_response(
    con: sqlite3.Connection,
    owner_id: str,
    fund: store.FundRecord | None,
    ticker: str,
    *,
    build_id: str | None,
) -> ThesisResponse:
    t = ticker.upper()
    if fund is None:
        return ThesisResponse(
            build_id=build_id, ticker=t, cik=None, versions=[], note="No fund yet."
        )
    row = con.execute(
        "SELECT cik FROM proposals WHERE owner_id = ? AND fund_id = ? AND upper(ticker) = ?"
        " ORDER BY created_at DESC LIMIT 1",
        (owner_id, fund.id, t),
    ).fetchone()
    if row is None:
        return ThesisResponse(
            build_id=build_id, ticker=t, cik=None, versions=[],
            note=f"The fund has never debated {t}.",
        )  # fmt: skip
    found = theses.versions(con, owner_id, fund.id, str(row["cik"]))
    note = (
        None
        if found
        else f"No analyst answer on {t} has passed grounding since theses were recorded."
    )
    return ThesisResponse(
        build_id=build_id, ticker=t, cik=str(row["cik"]), versions=found, note=note
    )


def _decisions(
    con: sqlite3.Connection, owner_id: str, ids: tuple[str, ...]
) -> list[LessonDecision]:
    out: list[LessonDecision] = []
    for did in ids:
        r = con.execute(
            "SELECT d.id, d.proposal_id, p.ticker, p.action, e.session, e.seq"
            " FROM decisions d JOIN proposals p ON p.id = d.proposal_id AND p.owner_id = d.owner_id"
            " LEFT JOIN ledger_events e ON e.owner_id = d.owner_id AND e.event_type = ?"
            "   AND e.ref_kind = 'decision' AND e.ref_id = d.id"
            " WHERE d.owner_id = ? AND d.id = ?",
            (LedgerEventType.DECISION.value, owner_id, did),
        ).fetchone()
        if r is None:  # code keeps only lessons whose ids exist; a missing one is a bug
            continue
        out.append(
            LessonDecision(
                decision_id=r["id"],
                debate_id=r["proposal_id"],
                ticker=r["ticker"],
                action=ProposalAction(r["action"]),
                session=None if r["session"] is None else date.fromisoformat(r["session"]),
                ledger_seq=None if r["seq"] is None else int(r["seq"]),
            )
        )
    return out


def lesson_view(
    con: sqlite3.Connection, owner_id: str, x: ls.StoredLesson, session: date
) -> Lesson:
    status = x.status(session)
    until = x.expires_on() if status is LessonStatus.ACTIVE else None
    return Lesson(
        id=x.id,
        status=status,
        text=x.text,
        when=x.when,
        did=x.did,
        turned_out=x.turned_out,
        decisions=_decisions(con, owner_id, x.decision_ids),
        reflection_id=x.reflection_id,
        proposed_at=x.created_at,
        expires_on=until,
        days_left=None if until is None else (until - session).days,
        events=list(x.events),
    )


def settings_view(cfg: LessonsConfig) -> LessonsSettings:
    return LessonsSettings.model_validate(cfg.model_dump())


def lessons_response(
    con: sqlite3.Connection,
    owner_id: str,
    fund: store.FundRecord | None,
    session: date | None,
    cfg: LessonsConfig,
    *,
    build_id: str | None,
) -> LessonsResponse:
    settings = settings_view(cfg)
    if fund is None or session is None:
        why = (
            "No fund yet: start one with `glint fund init`."
            if fund is None
            else "The build has no benchmark bars, so the fund's session isn't known and no"
            " lesson can be read or acted on: run `glint ingest prices`."
        )
        return LessonsResponse(
            build_id=build_id, session=session, proposed=[], active=[], past=[],
            last_reflection=None, matured_decisions=0, empty_reason=why, settings=settings,
        )  # fmt: skip
    views = [lesson_view(con, owner_id, x, session) for x in ls.all_lessons(con, owner_id, fund.id)]
    proposed = [v for v in views if v.status is LessonStatus.PROPOSED][::-1]
    active = sorted(
        (v for v in views if v.status is LessonStatus.ACTIVE),
        key=lambda v: (v.expires_on or date.max, v.id),
    )
    past = [v for v in views if v.status in (LessonStatus.EXPIRED, LessonStatus.RETIRED)][::-1]
    matured = (
        0
        if cfg.matured_horizon_days is None
        else len(score_read.matured(con, owner_id, fund.id, cfg.matured_horizon_days))
    )
    last = reflection.last(con, owner_id, fund.id)
    return LessonsResponse(
        build_id=build_id,
        session=session,
        proposed=proposed,
        active=active,
        past=past,
        last_reflection=last,
        matured_decisions=matured,
        empty_reason=None if proposed else empty_reason(cfg, matured, last),
        settings=settings,
    )


def empty_reason(cfg: LessonsConfig, matured: int, last: object | None) -> str:
    """Why nothing waits for a person, in words."""
    if cfg.matured_horizon_days is None or cfg.min_decisions is None:
        return "Lessons aren't set up yet: `lessons` in config/agents.yaml is unset."
    if matured < cfg.min_decisions:
        return (
            f"No lesson can be proposed yet: {matured} decision(s) have a"
            f" {cfg.matured_horizon_days}-day outcome review, and a lesson must cite at least"
            f" {cfg.min_decisions}."
        )
    if last is None:
        return "No reflection has run yet: `glint fund lessons reflect`."
    return "The last reflection left nothing waiting: see its note."
