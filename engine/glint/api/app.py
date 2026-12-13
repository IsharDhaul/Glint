"""FastAPI app factory. Every §5.5 router is registered here (WT-00), and every PLAN.md §4.7 router
(WT-18); the owning worktrees fill the router modules and never edit the router list."""

import sqlite3
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

import glint
from glint.api.build import BuildManager
from glint.api.deps import response_build_id
from glint.api.errors import install_error_handlers
from glint.api.routers import (
    calls,
    catalog,
    companies,
    filings,
    fund,
    health,
    jobs,
    lessons,
    mandate,
    me,
    meta,
    mode,
    nebula,
    nl,
    pitches,
    prices,
    research,
    room,
    saved,
    screen,
    usage,
    valuation,
)
from glint.contracts.api import ErrorResponse
from glint.core.log import get_logger, log_event
from glint.core.paths import Paths
from glint.user.db import UserDatabase, UserDbError

log = get_logger("glint.api.request")

# The web dev servers (ports 30NN, one per worktree; §8.5). No other origin may call the API.
CORS_ORIGIN_REGEX = r"^http://localhost:30\d\d$"
BUILD_HEADER = "X-Glint-Build-Id"

ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    status: {"model": ErrorResponse, "description": desc}
    for status, desc in [
        (404, "UNKNOWN_TICKER / UNKNOWN_PRESET / UNKNOWN_METRIC"),
        (422, "INVALID_SCREEN / INVALID_REQUEST, with the field path"),
        (500, "INTERNAL"),
        (501, "NOT_IMPLEMENTED"),
        (503, "NO_BUILD / SCHEMA_MISMATCH"),
    ]
}


def create_app(builds: BuildManager | None = None, user_db: UserDatabase | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        # The first start creates user.sqlite and its owner. If it can't (newer schema, locked,
        # corrupt), the read-only screener still starts; user routes answer 503.
        db: UserDatabase = app.state.user_db
        try:
            owner = db.ensure()
            log_event(log, "user_db", path=str(db.path), owner=owner.id)
        except (UserDbError, sqlite3.Error) as exc:
            log_event(log, "user_db_unavailable", path=str(db.path), error=str(exc))
        yield

    app = FastAPI(
        lifespan=lifespan,
        title="Glint API",
        separate_input_output_schemas=False,
        version=glint.__version__,
        description="Fundamentals-first US stock screener.",
    )
    manager = builds or BuildManager()
    app.state.builds = manager
    # Opened lazily (here nothing touches disk, so `make contracts` writes no file).
    app.state.user_db = user_db or UserDatabase(Paths.from_settings().user_db)
    install_error_handlers(app)
    for module in (health, meta, catalog, screen, companies, saved, nl):
        app.include_router(module.router, responses=ERROR_RESPONSES)
    # Waves 5–10 (PLAN.md §4.7): 501 stubs from WT-18, each naming the worktree that builds it.
    for module in (me, usage, jobs, prices, valuation, research, calls, pitches, fund, mandate):
        app.include_router(module.router, responses=ERROR_RESPONSES)
    for module in (room, mode, filings):
        app.include_router(module.router, responses=ERROR_RESPONSES)
    # Nebula's chat (docs/nebula/CHAT.md): 501 stubs from its contract PR; WT-71 fills them.
    app.include_router(nebula.router, responses=ERROR_RESPONSES)
    # Theses and lessons (WT-67): 501 stubs from its contract PR; WT-67's feature PR fills them.
    app.include_router(lessons.router, responses=ERROR_RESPONSES)

    @app.middleware("http")
    async def _request_log(  # pyright: ignore[reportUnusedFunction]
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        build_id = response_build_id(request)
        if build_id is not None:
            response.headers[BUILD_HEADER] = build_id
        log_event(
            log,
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            ms=round((time.perf_counter() - start) * 1000, 1),
            build=build_id,
        )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=CORS_ORIGIN_REGEX,
        # Every method a route uses: the web calls from another origin, so a method missing here
        # fails its preflight in the browser (tests/api/test_build.py keeps the two in step).
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["content-type"],
        expose_headers=[BUILD_HEADER, "content-disposition"],
    )
    return app
