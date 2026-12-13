"""Theses and lessons (WT-67, docs/nebula/NEBULA.md N5, N6).

- `GET /api/fund/theses/{ticker}`: every thesis version the fund wrote on the company, newest
  first. Read only.
- `GET /api/fund/lessons`: the lessons queue: proposed, active (with the days left) and past,
  the last reflection and why the queue is empty when it is. Read only: an expiry the fund's
  clock has passed shows as expired whether or not its row has been written yet.
- `POST /api/fund/lessons/{lesson_id}/approve` and `…/retire`: a person's action, the same row
  `glint fund lessons approve|retire` writes (expiry rows the clock has reached are written
  first). Approval makes a lesson active for `lessons.expiry_days`, within `lessons.max_active`
  and `lessons.max_tokens`; a retired lesson can't be approved again (409 LESSON_REFUSED).
  Nothing here calls a model.

The fund's clock is the current build's latest session, as `glint fund lessons` reads it.
"""

from contextlib import closing
from datetime import date

from fastapi import APIRouter, Request

from glint.api.build import Build
from glint.api.deps import CurrentBuild, response_build_id
from glint.api.errors import ApiError
from glint.api.owner import CurrentOwner, UserDb
from glint.contracts.api import ErrorCode
from glint.contracts.config import load_agents
from glint.contracts.memory import LessonActionRequest, LessonsResponse, ThesisResponse
from glint.fund import store
from glint.fund.clock import SystemClock
from glint.fund.prices import PriceBook
from glint.memory import lessons as ls
from glint.memory.read import lessons_response, thesis_response

router = APIRouter(tags=["fund"])


def _session(build: Build) -> date | None:
    prices = build.cached("fund_prices", lambda b: PriceBook.from_build(b.cursor(), b.build_id))
    return SystemClock(prices.calendar).session() if prices.calendar else None


@router.get("/api/fund/theses/{ticker}")
def get_theses(request: Request, ticker: str, owner: CurrentOwner, db: UserDb) -> ThesisResponse:
    with closing(db.connect()) as con:
        f = store.current(con, owner.id)
        return thesis_response(con, owner.id, f, ticker, build_id=response_build_id(request))


@router.get("/api/fund/lessons")
def get_lessons(
    request: Request, owner: CurrentOwner, db: UserDb, build: CurrentBuild
) -> LessonsResponse:
    with closing(db.connect()) as con:
        f = store.current(con, owner.id)
        return lessons_response(
            con, owner.id, f, _session(build), load_agents().lessons,
            build_id=response_build_id(request),
        )  # fmt: skip


def _act(
    request: Request, lesson_id: str, *, approve: bool, body: LessonActionRequest,
    owner_id: str, db: UserDb, build: Build,
) -> LessonsResponse:  # fmt: skip
    cfg = load_agents().lessons
    session = _session(build)
    with closing(db.connect()) as con:
        f = store.current(con, owner_id)
        if f is None:
            raise ApiError(
                404, ErrorCode.NOT_FOUND, "No fund yet: start one with POST /api/fund/init"
            )
        if session is None:
            raise ApiError(
                409, ErrorCode.LESSON_REFUSED,
                "The build has no benchmark bars, so the fund's session isn't known",
            )  # fmt: skip
        try:
            with con:
                ls.expire(con, owner_id, f.id, session)
                x = ls.get(con, owner_id, lesson_id)
                if x.fund_id != f.id:
                    raise ls.UnknownLessonError(f"No lesson {lesson_id!r} in this fund")
                if approve:
                    ls.approve(con, owner_id, lesson_id, actor=owner_id, session=session,
                               cfg=cfg, reason=body.reason)  # fmt: skip
                else:
                    ls.retire(con, owner_id, lesson_id, actor=owner_id, session=session,
                              reason=body.reason)  # fmt: skip
        except ls.UnknownLessonError as exc:
            raise ApiError(404, ErrorCode.UNKNOWN_LESSON, exc.message) from exc
        except ls.LessonRefusedError as exc:
            raise ApiError(409, ErrorCode.LESSON_REFUSED, exc.message) from exc
        return lessons_response(con, owner_id, f, session, cfg, build_id=response_build_id(request))


@router.post("/api/fund/lessons/{lesson_id}/approve")
def approve_lesson(
    request: Request, lesson_id: str, body: LessonActionRequest, *, owner: CurrentOwner,
    db: UserDb, build: CurrentBuild,
) -> LessonsResponse:  # fmt: skip
    return _act(request, lesson_id, approve=True, body=body, owner_id=owner.id, db=db, build=build)


@router.post("/api/fund/lessons/{lesson_id}/retire")
def retire_lesson(
    request: Request, lesson_id: str, body: LessonActionRequest, *, owner: CurrentOwner,
    db: UserDb, build: CurrentBuild,
) -> LessonsResponse:  # fmt: skip
    return _act(request, lesson_id, approve=False, body=body, owner_id=owner.id, db=db, build=build)
