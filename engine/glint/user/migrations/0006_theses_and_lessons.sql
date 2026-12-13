-- USER_SCHEMA_VERSION 6 (CONTRACT PR for WT-67, nebula-theses-and-lessons; docs/nebula/NEBULA.md
-- N5, N6, N8). What Nebula believed about each company, and the lessons a person approves.
-- All four tables are insert-only (principle 12): a new thesis is a new version, and approval,
-- retirement and expiry are new lesson_events rows, never an edit.

-- One version per analyst answer that passed grounding, written by code from the answer's fields
-- (WT-64's decision fields, WT-66's review answers). The next debate or review on the company
-- reads the latest version in place of earlier turns' text (N5).
CREATE TABLE theses (                            -- insert-only
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES owners(id),
    fund_id TEXT NOT NULL REFERENCES funds(id),
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    version INTEGER NOT NULL,                    -- 1, 2, 3… per fund and company
    origin TEXT NOT NULL,                        -- ThesisOrigin
    action TEXT NOT NULL,                        -- ProposalAction: the trade the answer asked for, or hold
    direction TEXT NOT NULL,                     -- Direction
    proposal_id TEXT NOT NULL REFERENCES proposals(id),
    agent_turn_id TEXT NOT NULL REFERENCES agent_turns(id),
    thesis TEXT,                                 -- the analyst's thesis; NULL when a hold had none to carry
    thesis_from_version INTEGER,                 -- a hold: the version whose thesis it carries; else NULL
    p_thesis REAL,                               -- the agent's estimate, never a fact
    upside REAL,                                 -- the agent's choice, a fraction
    downside REAL,                               -- the agent's choice, a negative fraction
    review_horizon_days INTEGER,
    kill_criteria_json TEXT NOT NULL,            -- [KillCriterion], as the version stands
    key_unknowns_json TEXT NOT NULL,             -- [KeyUnknown]
    cited_claims_json TEXT NOT NULL,             -- claim keys from the digest
    cited_evidence_json TEXT NOT NULL,           -- WT-65 evidence ids
    build_id TEXT,
    session TEXT,                                -- the fund session of the debate
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (fund_id, cik, version),
    UNIQUE (agent_turn_id)
);
CREATE INDEX theses_company ON theses (owner_id, fund_id, cik, version);

-- One row per reflection asked for, whatever came of it: lessons proposed, none kept, nothing
-- matured to read, held back by the spend ladder, or the plain view. Nothing is guessed when the
-- model isn't asked: proposed and kept are 0 and the note says why.
CREATE TABLE reflections (                       -- insert-only
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES owners(id),
    fund_id TEXT NOT NULL REFERENCES funds(id),
    run_id TEXT NOT NULL,
    session TEXT NOT NULL,                       -- the fund session it read up to
    mode TEXT NOT NULL,                          -- ReflectionMode: batch (scheduled) or live (a person)
    status TEXT NOT NULL,                        -- ReflectionStatus
    note TEXT NOT NULL,                          -- why, in words
    matured_decision_ids_json TEXT NOT NULL,     -- the decisions it read
    proposed INTEGER NOT NULL,                   -- lessons the model proposed
    kept INTEGER NOT NULL,                       -- lessons code kept (rows in lessons)
    dropped_json TEXT NOT NULL,                  -- [{lesson, reason}]: each one code dropped, and why
    build_id TEXT,
    model TEXT,                                  -- NULL when no model was asked
    prompt_version TEXT,
    llm_call_id TEXT REFERENCES llm_calls(id),
    cost_usd REAL,
    created_at TEXT NOT NULL
);
CREATE INDEX reflections_fund ON reflections (owner_id, fund_id, created_at);

-- A lesson the reflection proposed and code kept. Inactive until approved (N6).
CREATE TABLE lessons (                           -- insert-only
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES owners(id),
    fund_id TEXT NOT NULL REFERENCES funds(id),
    reflection_id TEXT NOT NULL REFERENCES reflections(id),
    seq INTEGER NOT NULL,                        -- 1, 2, 3… within the reflection
    when_text TEXT NOT NULL,                     -- "when X"
    did_text TEXT NOT NULL,                      -- "we did Y"
    outcome_text TEXT NOT NULL,                  -- "it turned out Z"
    text TEXT NOT NULL,                          -- the lesson as a prompt shows it
    decision_ids_json TEXT NOT NULL,             -- the matured decisions it cites
    created_at TEXT NOT NULL,
    UNIQUE (reflection_id, seq)
);
CREATE INDEX lessons_fund ON lessons (owner_id, fund_id, created_at);

-- What happened to a lesson after it was proposed: approved (by a person, until expires_on),
-- retired (by a person, for good) or expired (by code, when its days ran out on the fund's clock).
CREATE TABLE lesson_events (                     -- insert-only
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES owners(id),
    lesson_id TEXT NOT NULL REFERENCES lessons(id),
    kind TEXT NOT NULL,                          -- LessonEventKind
    actor TEXT NOT NULL,                         -- the owner, or "code" for an expiry
    session TEXT NOT NULL,                       -- the fund session it happened on
    expires_on TEXT,                             -- approved: the first day it is no longer active
    reason TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX lesson_events_lesson ON lesson_events (owner_id, lesson_id, created_at);

CREATE TRIGGER theses_no_update BEFORE UPDATE ON theses
BEGIN SELECT RAISE(ABORT, 'theses is insert-only'); END;
CREATE TRIGGER theses_no_delete BEFORE DELETE ON theses
BEGIN SELECT RAISE(ABORT, 'theses is insert-only'); END;
CREATE TRIGGER reflections_no_update BEFORE UPDATE ON reflections
BEGIN SELECT RAISE(ABORT, 'reflections is insert-only'); END;
CREATE TRIGGER reflections_no_delete BEFORE DELETE ON reflections
BEGIN SELECT RAISE(ABORT, 'reflections is insert-only'); END;
CREATE TRIGGER lessons_no_update BEFORE UPDATE ON lessons
BEGIN SELECT RAISE(ABORT, 'lessons is insert-only'); END;
CREATE TRIGGER lessons_no_delete BEFORE DELETE ON lessons
BEGIN SELECT RAISE(ABORT, 'lessons is insert-only'); END;
CREATE TRIGGER lesson_events_no_update BEFORE UPDATE ON lesson_events
BEGIN SELECT RAISE(ABORT, 'lesson_events is insert-only'); END;
CREATE TRIGGER lesson_events_no_delete BEFORE DELETE ON lesson_events
BEGIN SELECT RAISE(ABORT, 'lesson_events is insert-only'); END;
