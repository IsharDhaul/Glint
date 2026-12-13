"""A whole debate on synthetic data, recorded: `glint llm record glint.agents.coherent_suite:run`.

The agent-room suite (`glint.agents.suite`) debates the research suite's company, whose figures
conflict, so its recorded debates end in no action and never reach the PM (WT-64). This suite
holds one debate on SYNQ (Synthetic Quality Co, `glint.fixtures.coherent`): a synthetic company
whose line items, ratios, fiscal-year history, prices and DCF inputs agree, every figure computed
by the engine from synthetic 10-Ks and 10-Qs (principle 4). So a debate can run on synthetic data
through every turn the agents take.

The world is the agent-room suite's (`suite.suite_world`), built with the coherent pair added
(`coherent_pair=True`): the same throwaway fund, holding and sessions; a plain report on SYNQ;
the debate at the second-to-last session. The agent-room suite's own build is unchanged, so its
recordings still replay.

**Recorded with the abstention rule off,** as `glint.agents.live`: `run` holds the debate with
`abstain.min_p_thesis` at zero, so the recordings carry every turn the agents take, through to
the PM. The threshold is in no request, so the same recordings replay under the configured
threshold too (`debate`, the default).

**Recorded 2026-12-12: a whole debate** (4 calls, $0.2542). At $31.56 SYNQ trades below its DCF
value ($44.98), at a price that implies −0.2% growth against 9.1% revenue growth. The analyst
proposed a buy (`p_thesis` 0.55), the risk manager accepted 4.0% at most, the analyst revised to
it and the PM approved it: "Your decision" under either threshold. A first recording, with SYNQ
at 22 times earnings (at its DCF value), ended at the analyst's own no action (0.48), so the
profile's P/E became 15. `tests/agents/test_coherent_replay.py` replays it.

Nothing here is real data: SYNQ is labelled synthetic wherever it appears (principle 13), and the
model's words are a model's. **Where rows go:** as `glint.agents.suite`, a throwaway database,
never `data/user.sqlite` (principle 9); the call rows are copied back so the month's spend counts.
"""

import tempfile
from pathlib import Path
from typing import Any

from glint.agents import suite
from glint.agents.live import RULE_OFF
from glint.agents.store import DebateRecord
from glint.fixtures import coherent
from glint.llm.client import Completion, Gateway

SUITE = "agents_coherent_suite_run"  # the recordings folder `resolve_suite` names for this module
COMPANY = coherent.QUALITY.ticker


def debate(world: suite.SuiteWorld, run_id: str, *, abstain: bool = True) -> DebateRecord:
    """The debate on SYNQ, with its own plain report. `abstain=False`: with the abstention rule
    off (`RULE_OFF`), so every recorded turn is replayed."""
    if not abstain:
        world.room.config = world.room.config.model_copy(update={"abstain": RULE_OFF})
    suite.report_on(world, COMPANY)
    return suite.debate(world, run_id, COMPANY)


def run(gateway: Gateway, run_id: str) -> list[Completion[Any]]:
    """The debate on SYNQ with the abstention rule off: every turn the replay tests send."""
    completions: list[Completion[Any]] = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        suite.suite_world(gateway, Path(tmp), coherent_pair=True) as world,
    ):
        world.room.on_completion = completions.append
        debate(world, run_id, abstain=False)
        suite.copy_calls(world.user_db, gateway.user_db)
    return completions
