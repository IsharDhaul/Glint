"""Theses and lessons (WT-67, docs/nebula/NEBULA.md N5, N6). 501 until WT-67's feature PR.

- `GET /api/fund/theses/{ticker}`: every thesis version the fund wrote on the company, newest
  first. Read only.
- `GET /api/fund/lessons`: the lessons queue: proposed, active (with the days left) and past,
  the last reflection and why the queue is empty when it is. Read only: an expiry the fund's
  clock has passed shows as expired whether or not its row has been written yet.
- `POST /api/fund/lessons/{lesson_id}/approve` and `…/retire`: a person's action, the same row
  `glint fund lessons approve|retire` writes. Approval makes a lesson active for
  `lessons.expiry_days`, within `lessons.max_active` and `lessons.max_tokens`; a retired lesson
  can't be approved again (409 LESSON_REFUSED). Nothing here calls a model.
"""

from fastapi import APIRouter

from glint.api.errors import not_implemented
from glint.contracts.memory import LessonActionRequest, LessonsResponse, ThesisResponse

router = APIRouter(tags=["fund"])

WORKTREE = "WT-67"


@router.get("/api/fund/theses/{ticker}")
def get_theses(ticker: str) -> ThesisResponse:
    raise not_implemented(WORKTREE)


@router.get("/api/fund/lessons")
def get_lessons() -> LessonsResponse:
    raise not_implemented(WORKTREE)


@router.post("/api/fund/lessons/{lesson_id}/approve")
def approve_lesson(lesson_id: str, body: LessonActionRequest) -> LessonsResponse:
    raise not_implemented(WORKTREE)


@router.post("/api/fund/lessons/{lesson_id}/retire")
def retire_lesson(lesson_id: str, body: LessonActionRequest) -> LessonsResponse:
    raise not_implemented(WORKTREE)
