"""Two synthetic companies whose figures agree with each other, for whole research runs on
synthetic data: a sound business (`SYNQ`, Synthetic Quality Co) and its weak twin (`SYNW`,
Synthetic Weak Twin Co), same sector and SIC group.

The rest of the synthetic build draws each metric on its own, so a company's ratios, history and
DCF inputs don't add up, and a debate on one stops for missing or contradictory data (WT-64.md).
Here the engine computes everything, as for a real company:

1. A quarterly operating model (`_quarters`) from a `Profile`: revenue, costs, cash flows, and a
   balance sheet rolled forward from them (equity from net income, dividends, buybacks, SBC and
   issuance; fixed assets from capex less D&A; cash as what's left), so the statements reconcile
   and cash moves exactly by the cash flows.
2. Synthetic XBRL filings from that model (`facts`): a 10-K per fiscal year and a 10-Q per
   quarter, with the us-gaap tags, periods (quarter, year-to-date, fiscal year), cover-page share
   counts, made-up accessions and filing dates a real filer would have.
3. The engine's own steps on those facts: `normalize_company` (financials), `price_stats` on
   synthetic bars (`synthetic_prices`), `run_metrics` (every metric, note, history point, flag).
   No metric is set here (principle 4).

Same seed, same companies: the seed nudges each profile's rates within small ranges; nothing
else is random. Labelled synthetic everywhere (principle 13): "Synthetic" names, `kind =
synthetic`, CIKs beyond any real one (9100000001…), SIC descriptions saying so, made-up
accessions, and the build itself says `synthetic: true`.
"""

import json
import random
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb
import polars as pl

from glint.contracts.enums import Exchange, Kind, NoteCode, Sector, Taxonomy
from glint.contracts.metrics import MetricRegistry
from glint.financials.concepts import load_concepts
from glint.financials.facts import Fact
from glint.financials.normalize import keep_from, normalize_company
from glint.financials.store import rows_frame
from glint.fixtures.synthetic_prices import SeriesSpec, build_frames
from glint.flags.engine import load_rules
from glint.ingest.prices.splits import adjust_for_splits
from glint.ingest.prices.stats import price_stats
from glint.metrics.compute import SPLITS_SCHEMA
from glint.metrics.params import load_params
from glint.metrics.stage import MetricsOutput, run_metrics
from glint.universe.names import display_name

CIK_BASE = 9_100_000_000
"""Beyond the rest of the synthetic build (9000000001…) and any real CIK."""
FIRST_YEAR, LAST_FY = 2018, 2024
LAST_QUARTER = (2025, 3)
"""The latest 10-Q: the quarter to 2025-09-30, the synthetic build's TTM end."""
QUARTER_ENDS = ((3, 31), (6, 30), (9, 30), (12, 31))
TEN_K_FILED = (2, 20)  # month, day after the fiscal year
TEN_Q_LAG_DAYS = 40
COVER_LAG_DAYS = 10  # the cover page's share count is as of this many days before filing


@dataclass(frozen=True)
class Profile:
    """One company's operating model. Rates are fractions of revenue unless named otherwise."""

    seq: int
    ticker: str
    name: str
    sic: int
    exchange: Exchange
    filer_category: str
    revenue_fy0: float  # revenue in the last fiscal year
    growth: float  # revenue growth a year
    gross_margin: float
    gross_margin_drift: float  # change a year, toward the last fiscal year
    operating_margin: float
    operating_margin_drift: float
    rnd: float
    dna: float
    sbc: float
    capex: float
    tax_rate: float
    dso: float
    dio: float  # on cost of revenue
    dpo: float  # on cost of revenue
    accrued: float  # accrued liabilities, as a fraction of quarterly revenue x 4
    cash0: float  # opening cash and short-term investments, as a multiple of annual revenue
    debt: float  # debt, as a multiple of annual revenue
    interest_rate: float
    dps0: float  # quarterly dividend per share in the first year
    dps_growth: float  # a year; negative is a cut
    buyback: float  # buybacks as a fraction of net income
    issuance: float  # stock issued, as a fraction of revenue
    shares0: float
    share_drift: float  # share count change a year (from buybacks or issuance)
    pe: float  # the price is this multiple of TTM diluted EPS
    return_12m: float
    volatility: float
    adv_to_cap: float  # average daily dollar volume / market cap
    year_growth: tuple[float, ...] = ()  # revenue growth per year from FIRST_YEAR (`profiles`)


QUALITY = Profile(
    seq=1, ticker="SYNQ", name="Synthetic Quality Co", sic=3561, exchange=Exchange.NYSE,
    filer_category="Large accelerated filer", revenue_fy0=2.4e9, growth=0.09,
    gross_margin=0.44, gross_margin_drift=0.004, operating_margin=0.21,
    operating_margin_drift=0.005, rnd=0.05, dna=0.04, sbc=0.025, capex=0.045, tax_rate=0.21,
    dso=48, dio=70, dpo=42, accrued=0.08, cash0=0.15, debt=0.35, interest_rate=0.045, dps0=0.10,
    dps_growth=0.08, buyback=0.30, issuance=0.002, shares0=2.1e8, share_drift=-0.012, pe=15.0,
    return_12m=0.16, volatility=0.24, adv_to_cap=0.004,
)  # fmt: skip
WEAK_TWIN = Profile(
    seq=2, ticker="SYNW", name="Synthetic Weak Twin Co", sic=3561, exchange=Exchange.NYSE,
    filer_category="Accelerated filer", revenue_fy0=1.5e9, growth=-0.025,
    gross_margin=0.27, gross_margin_drift=-0.008, operating_margin=0.065,
    operating_margin_drift=-0.008, rnd=0.02, dna=0.05, sbc=0.012, capex=0.05, tax_rate=0.23,
    dso=72, dio=115, dpo=55, accrued=0.07, cash0=0.04, debt=0.55, interest_rate=0.06, dps0=0.12,
    dps_growth=-0.25, buyback=0.0, issuance=0.002, shares0=4.0e7, share_drift=0.03, pe=14.0,
    return_12m=-0.24, volatility=0.42, adv_to_cap=0.003,
)  # fmt: skip
PROFILES = (QUALITY, WEAK_TWIN)
SECTOR = Sector.INDUSTRIALS
GROWTH_WOBBLE = 0.025
"""Each year's revenue growth is `growth` ± up to this (seeded), so the history isn't a line."""
NUDGES: dict[str, float] = {
    "growth": 0.01,
    "gross_margin": 0.01,
    "operating_margin": 0.01,
    "pe": 1.0,
    "return_12m": 0.03,
}
"""How far the seed may move each rate (uniform, ±), so a seed changes the figures, never the
shape: the quality company stays sound and its twin stays weak."""


def profiles(seed: int) -> tuple[Profile, ...]:
    """The two profiles under `seed`. Deterministic: one generator, seeded from the seed alone."""
    rng = random.Random(f"glint-coherent:{seed}")
    out: list[Profile] = []
    for p in PROFILES:
        moved = {k: getattr(p, k) + rng.uniform(-d, d) for k, d in NUDGES.items()}
        years = range(FIRST_YEAR, LAST_QUARTER[0] + 1)
        wobble = tuple(moved["growth"] + rng.uniform(-GROWTH_WOBBLE, GROWTH_WOBBLE) for _ in years)
        out.append(replace(p, **moved, year_growth=wobble))
    return tuple(out)


def cik_of(p: Profile) -> str:
    return f"{CIK_BASE + p.seq:010d}"


# --- The operating model ------------------------------------------------------------------------


@dataclass(frozen=True)
class Quarter:
    year: int
    q: int  # 1–4 (calendar = fiscal: fiscal years end on 31 December)
    flows: dict[str, float]  # quarter amounts
    instants: dict[str, float]  # at the quarter's end
    diluted_shares: float  # weighted average over the quarter
    dps: float

    @property
    def start(self) -> date:
        m, _ = QUARTER_ENDS[self.q - 1]
        return date(self.year, m - 2, 1)

    @property
    def end(self) -> date:
        m, d = QUARTER_ENDS[self.q - 1]
        return date(self.year, m, d)


def _balance(p: Profile, rev: float, cogs: float) -> dict[str, float]:
    """Working capital at a quarter end, from the quarter's revenue and cost of revenue."""
    annual_rev, annual_cogs = rev * 4, cogs * 4
    return {
        "receivables": annual_rev * p.dso / 365,
        "inventory": annual_cogs * p.dio / 365,
        "accounts_payable": annual_cogs * p.dpo / 365,
        "accrued": annual_rev * p.accrued,
    }


def _revenue_path(p: Profile) -> tuple[list[tuple[int, int]], list[float], float]:
    """(year, quarter) keys from FIRST_YEAR Q1 to LAST_QUARTER, each quarter's revenue, and the
    revenue of the quarter before the first. Each year compounds at its own growth, scaled so
    the last fiscal year's revenue is `revenue_fy0`."""
    last_year, _ = LAST_QUARTER
    keys = [(y, q) for y in range(FIRST_YEAR, last_year + 1) for q in range(1, 5)]
    keys = [k for k in keys if k <= LAST_QUARTER]
    growth = p.year_growth or tuple(p.growth for _ in range(FIRST_YEAR, last_year + 1))
    level = [1.0]
    for y, _ in keys[1:]:
        level.append(level[-1] * (1 + growth[y - FIRST_YEAR]) ** 0.25)
    fy0 = sum(lv for (y, _), lv in zip(keys, level, strict=True) if y == LAST_FY)
    revenue = [lv * p.revenue_fy0 / fy0 for lv in level]
    return keys, revenue, revenue[0] / (1 + growth[0]) ** 0.25


@dataclass
class _Sheet:
    """The balance sheet carried from one quarter end to the next."""

    wc: dict[str, float]
    debt: float
    ppe: float
    intangibles: float
    goodwill: float
    other_ca: float
    other_ncl: float
    shares: float
    equity: float
    retained: float

    @classmethod
    def opening(cls, p: Profile, rev: float, gross_margin: float) -> "_Sheet":
        """31 December before FIRST_YEAR, sized on that quarter's revenue. Equity is what
        balances it at `cash0` of cash and short-term investments."""
        annual = rev * 4
        wc = _balance(p, rev, rev * (1 - gross_margin))
        sheet = cls(wc, p.debt * annual, annual * 0.55, annual * 0.12, annual * 0.30,
                    annual * 0.03, annual * 0.06, p.shares0, 0.0, 0.0)  # fmt: skip
        non_cash = wc["receivables"] + wc["inventory"] + sheet.other_ca + sheet.fixed
        liabilities = wc["accounts_payable"] + wc["accrued"] + sheet.debt + sheet.other_ncl
        sheet.equity = non_cash + p.cash0 * annual - liabilities
        sheet.retained = sheet.equity * 0.8
        return sheet

    @property
    def fixed(self) -> float:
        return self.ppe + self.intangibles + self.goodwill


def _flows(p: Profile, sheet: _Sheet, rev: float, gm: float, om: float) -> dict[str, float]:
    """The quarter's income statement, before the cash flows that depend on the balance sheet."""
    cogs = rev * (1 - gm)
    gross, op, rnd = rev - cogs, rev * om, rev * p.rnd
    new_debt = p.debt * rev * 4
    interest = (sheet.debt + new_debt) / 2 * p.interest_rate / 4
    pretax = op - interest
    tax = pretax * p.tax_rate
    return {
        "revenue": rev, "cogs": cogs, "gross_profit": gross, "rnd": rnd,
        "sga": gross - rnd - op, "operating_income": op, "interest": interest,
        "pretax": pretax, "tax": tax, "net_income": pretax - tax, "dna": rev * p.dna,
        "sbc": rev * p.sbc, "capex": rev * p.capex, "issued": rev * p.issuance,
    }  # fmt: skip


def _step(
    p: Profile, sheet: _Sheet, key: tuple[int, int], rev: float, margins: tuple[float, float]
) -> Quarter:
    """One quarter: its flows, then the balance sheet rolled forward from them (in place)."""
    year, q = key
    f = _flows(p, sheet, rev, *margins)
    new_wc = _balance(p, rev, f["cogs"])
    signs = {"receivables": 1, "inventory": 1, "accounts_payable": -1, "accrued": -1}
    f["cfo"] = (
        f["net_income"]
        + f["dna"]
        + f["sbc"]
        - sum((new_wc[k] - sheet.wc[k]) * sign for k, sign in signs.items())
    )
    new_shares = sheet.shares * (1 + p.share_drift) ** 0.25
    dps = p.dps0 * (1 + p.dps_growth) ** (year - FIRST_YEAR)
    f["dividends"] = dps * (sheet.shares + new_shares) / 2
    f["buybacks"] = max(0.0, f["net_income"] * p.buyback)
    diluted = (sheet.shares + new_shares) / 2 * 1.01
    # the roll-forward
    sheet.equity += f["net_income"] - f["dividends"] - f["buybacks"] + f["sbc"] + f["issued"]
    sheet.retained += f["net_income"] - f["dividends"]
    sheet.ppe += f["capex"] - f["dna"] * 0.75
    sheet.intangibles = max(0.0, sheet.intangibles - f["dna"] * 0.25)
    sheet.wc, sheet.debt, sheet.shares = new_wc, p.debt * rev * 4, new_shares
    debt_current = sheet.debt * 0.1
    current_liab = new_wc["accounts_payable"] + new_wc["accrued"] + debt_current
    liabilities = current_liab + sheet.debt * 0.9 + sheet.other_ncl
    non_cash = new_wc["receivables"] + new_wc["inventory"] + sheet.other_ca + sheet.fixed
    liquid = liabilities + sheet.equity - non_cash
    if liquid <= 0:
        raise ValueError(f"{p.ticker}: the model ran out of cash at {year}Q{q}")
    cash, sti = liquid * 0.8, liquid * 0.2
    current_assets = cash + sti + new_wc["receivables"] + new_wc["inventory"] + sheet.other_ca
    instants = {
        "cash": cash, "sti": sti, "receivables": new_wc["receivables"],
        "inventory": new_wc["inventory"], "current_assets": current_assets, "ppe": sheet.ppe,
        "goodwill": sheet.goodwill, "intangibles": sheet.intangibles,
        "total_assets": current_assets + sheet.fixed,
        "accounts_payable": new_wc["accounts_payable"], "current_liabilities": current_liab,
        "debt_current": debt_current, "debt_noncurrent": sheet.debt * 0.9,
        "liabilities": liabilities, "equity": sheet.equity, "retained": sheet.retained,
        "liabilities_and_equity": liabilities + sheet.equity, "shares": new_shares,
    }  # fmt: skip
    return Quarter(year, q, f, instants, diluted, dps)


def _quarters(p: Profile) -> list[Quarter]:
    """Every quarter from FIRST_YEAR Q1 to LAST_QUARTER (`_revenue_path`); margins drift linearly
    toward their last-fiscal-year level. The balance sheet rolls forward from the flows, so cash
    moves by exactly CFO − capex − dividends − buybacks + stock issued + change in debt."""
    keys, revenue, before = _revenue_path(p)
    mid = (LAST_FY - FIRST_YEAR) * 4 + 1.5  # the middle of the last fiscal year, in quarters

    def margins(i: int) -> tuple[float, float]:
        years = (i - mid) / 4
        return (
            p.gross_margin + p.gross_margin_drift * years,
            p.operating_margin + p.operating_margin_drift * years,
        )

    sheet = _Sheet.opening(p, before, margins(-1)[0])
    return [_step(p, sheet, key, revenue[i], margins(i)) for i, key in enumerate(keys)]


# --- Synthetic filings --------------------------------------------------------------------------

FLOW_TAGS = {
    "revenue": "Revenues",
    "cogs": "CostOfRevenue",
    "gross_profit": "GrossProfit",
    "rnd": "ResearchAndDevelopmentExpense",
    "sga": "SellingGeneralAndAdministrativeExpense",
    "operating_income": "OperatingIncomeLoss",
    "interest": "InterestExpense",
    "pretax": "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",  # noqa: E501
    "tax": "IncomeTaxExpenseBenefit",
    "net_income": "NetIncomeLoss",
}  # fmt: skip
"""Income statement: filed for the quarter and the year to date (10-Q), and the year (10-K)."""
CASH_FLOW_TAGS = {
    "dna": "DepreciationDepletionAndAmortization",
    "sbc": "ShareBasedCompensation",
    "cfo": "NetCashProvidedByUsedInOperatingActivities",
    "capex": "PaymentsToAcquirePropertyPlantAndEquipment",
    "dividends": "PaymentsOfDividends",
    "buybacks": "PaymentsForRepurchaseOfCommonStock",
    "issued": "ProceedsFromIssuanceOfCommonStock",
}
"""Cash flow statement: filed for the year to date only, as real filers do."""
INSTANT_TAGS = {
    "cash": "CashAndCashEquivalentsAtCarryingValue",
    "sti": "ShortTermInvestments",
    "receivables": "AccountsReceivableNetCurrent",
    "inventory": "InventoryNet",
    "current_assets": "AssetsCurrent",
    "ppe": "PropertyPlantAndEquipmentNet",
    "goodwill": "Goodwill",
    "intangibles": "IntangibleAssetsNetExcludingGoodwill",
    "total_assets": "Assets",
    "accounts_payable": "AccountsPayableCurrent",
    "current_liabilities": "LiabilitiesCurrent",
    "debt_current": "LongTermDebtCurrent",
    "debt_noncurrent": "LongTermDebtNoncurrent",
    "liabilities": "Liabilities",
    "equity": "StockholdersEquity",
    "retained": "RetainedEarningsAccumulatedDeficit",
    "liabilities_and_equity": "LiabilitiesAndStockholdersEquity",
    "shares": "CommonStockSharesOutstanding",
}


@dataclass(frozen=True)
class Filing:
    form: str
    fy: int
    fp: str
    accn: str
    filed: date
    period_end: date


def _filings(p: Profile, quarters: list[Quarter]) -> list[tuple[Filing, list[Quarter]]]:
    """(filing, the quarters of its fiscal year up to its period), oldest first."""
    out: list[tuple[Filing, list[Quarter]]] = []
    for n, qt in enumerate(quarters, start=1):
        ytd = [x for x in quarters if x.year == qt.year and x.q <= qt.q]
        if qt.q == 4:
            filed = date(qt.year + 1, *TEN_K_FILED)
            form, fp = "10-K", "FY"
        else:
            filed = qt.end + timedelta(days=TEN_Q_LAG_DAYS)
            form, fp = "10-Q", f"Q{qt.q}"
        accn = f"{CIK_BASE + p.seq:010d}-{filed.year % 100:02d}-{n:06d}"
        out.append((Filing(form, qt.year, fp, accn, filed, qt.end), ytd))
    return out


def _round(x: float, unit: str) -> float:
    """As filed: whole dollars and shares, cents per share."""
    return round(x, 2) if unit == "USD/shares" else float(round(x))


def facts(p: Profile) -> list[Fact]:
    """Every fact of `p`'s synthetic 10-Ks and 10-Qs, in filing order."""
    quarters = _quarters(p)
    out: list[Fact] = []
    for f, ytd in _filings(p, quarters):

        def add(tag: str, unit: str, start: date | None, end: date, val: float, *,
                taxonomy: Taxonomy = Taxonomy.US_GAAP, f: Filing = f) -> None:  # fmt: skip
            out.append(Fact(taxonomy, tag, unit, start, end, _round(val, unit), f.accn, f.fy,
                            f.fp, f.form, f.filed))  # fmt: skip

        cur = ytd[-1]
        spans: list[list[Quarter]] = [ytd]  # the year to date (the fiscal year on a 10-K)
        if f.form == "10-Q" and cur.q > 1:
            spans.append([cur])  # and the quarter alone, for the income statement
        for span in spans:
            start, end = span[0].start, span[-1].end
            for k, tag in FLOW_TAGS.items():
                add(tag, "USD", start, end, sum(x.flows[k] for x in span))
            if span is ytd:
                for k, tag in CASH_FLOW_TAGS.items():
                    add(tag, "USD", start, end, sum(x.flows[k] for x in span))
            diluted = sum(x.diluted_shares for x in span) / len(span)
            ni = sum(x.flows["net_income"] for x in span)
            add("WeightedAverageNumberOfDilutedSharesOutstanding", "shares", start, end, diluted)
            add("EarningsPerShareDiluted", "USD/shares", start, end, ni / diluted)
            add("CommonStockDividendsPerShareDeclared", "USD/shares", start, end,
                sum(x.dps for x in span))  # fmt: skip
        prior = [x for x in quarters if x.year == cur.year - 1 and x.q == 4]
        for qt in [cur, *prior]:  # the balance sheet, with the last fiscal year end beside it
            for k, tag in INSTANT_TAGS.items():
                add(tag, "shares" if k == "shares" else "USD", None, qt.end, qt.instants[k])
        add("EntityCommonStockSharesOutstanding", "shares", None,
            f.filed - timedelta(days=COVER_LAG_DAYS), cur.instants["shares"],
            taxonomy=Taxonomy.DEI)  # fmt: skip
    return out


# --- Prices -------------------------------------------------------------------------------------


def _ttm_eps(quarters: list[Quarter]) -> float:
    last = quarters[-4:]
    return sum(x.flows["net_income"] for x in last) / last[-1].diluted_shares


def price_spec(p: Profile) -> SeriesSpec:
    """The bars' shape: last close at `pe` x TTM diluted EPS (whole cents), a year's return,
    volatility, and dollar volume from the resulting market cap. The bars are synthetic, like
    every price in this build, and the metrics read them as a real build reads its bars."""
    quarters = _quarters(p)
    close = round(p.pe * _ttm_eps(quarters), 2)
    cap = close * quarters[-1].instants["shares"]
    return SeriesSpec(p.ticker, 0, close, p.return_12m, p.volatility, cap * p.adv_to_cap)


# --- The engine on the synthetic filings ---------------------------------------------------------


def company_record(p: Profile) -> dict[str, Any]:
    """One `companies` row, in the same shape as the rest of the synthetic build's."""
    filings = _filings(p, _quarters(p))
    last_k = max(f.filed for f, _ in filings if f.form == "10-K")
    last_q = max(f.filed for f, _ in filings)
    return {
        "cik": cik_of(p),
        "name": p.name,
        "display_name": display_name(p.name),
        "tickers": [p.ticker],
        "primary_ticker": p.ticker,
        "exchange": p.exchange.value,
        "sic": p.sic,
        "sic_description": f"Synthetic SIC {p.sic}",
        "sector": SECTOR.value,
        "state_of_inc": "XX",
        "fiscal_year_end": "1231",
        "filer_category": p.filer_category,
        "kind": Kind.SYNTHETIC.value,
        "is_foreign_filer": False,
        "is_reit": False,
        "has_facts": True,
        "taxonomy": Taxonomy.US_GAAP.value,
        "reporting_currency": "USD",
        "last_annual_date": last_k,
        "last_quarterly_date": last_q,
        "nt_filing_12m": False,
        "fy_end_changed": False,
        "last_annual_form": "10-K",
    }


Flags = list[tuple[str, str, dict[str, Any]]]
SNAPSHOT_FIXED = frozenset({"cik", "as_of_fundamentals", "as_of_prices", "ticker", "name",
                            "display_name", "sector", "kind", "exchange", "is_foreign_filer",
                            "is_stale", "has_facts"})  # fmt: skip
"""`metrics_snapshot` columns that aren't metrics (metrics/stage.py `snapshot_frame`)."""


@dataclass(frozen=True)
class CoherentBuild:
    """The two companies, as the engine computed them."""

    profiles: tuple[Profile, ...]
    companies: pl.DataFrame  # `companies` rows
    financials: pl.DataFrame  # `financials` rows
    bars: pl.DataFrame  # `prices_daily` rows
    metrics: MetricsOutput


def build(
    seed: int,
    registry: MetricRegistry,
    *,
    as_of_fundamentals: date,
    as_of_prices: date,
) -> CoherentBuild:
    """Facts → financials → price stats → metrics, by the engine's own functions."""
    ps = profiles(seed)
    concepts = load_concepts()
    keep = keep_from(concepts)
    rows = [
        r
        for p in ps
        for r in normalize_company(cik_of(p), facts(p), concepts, None, SECTOR).rows(keep)
    ]
    fin = rows_frame(rows)
    bars, _ = build_frames([price_spec(p) for p in ps], as_of_prices)
    splits = pl.DataFrame(schema=SPLITS_SCHEMA)
    adjusted = adjust_for_splits(bars, splits, as_of_prices)
    stats = price_stats(adjusted, as_of_prices).stats
    records = [company_record(p) for p in ps]
    companies = pl.DataFrame(records)
    out = run_metrics(
        companies, fin, stats, splits,
        as_of_fundamentals=as_of_fundamentals, as_of_prices=as_of_prices,
        share_classes={}, registry=registry, params=load_params(),
        concepts=concepts, flag_cfg=load_rules(),
    )  # fmt: skip
    return CoherentBuild(ps, companies.drop("last_annual_form"), fin, bars, out)


def entries(
    cb: CoherentBuild,
) -> list[tuple[dict[str, Any], dict[str, Any], dict[str, tuple[NoteCode, str]], Flags]]:
    """Per company, as the rest of the synthetic build carries one: its `companies` record, its
    metric values, its notes and its flags, all read back from the engine's output."""
    snap = {r["cik"]: r for r in cb.metrics.snapshot.iter_rows(named=True)}
    out: list[tuple[dict[str, Any], dict[str, Any], dict[str, tuple[NoteCode, str]], Flags]] = []
    for record in cb.companies.iter_rows(named=True):
        cik = record["cik"]
        row = snap[cik]
        values = {k: v for k, v in row.items() if k not in SNAPSHOT_FIXED}
        notes = {
            r["metric_id"]: (NoteCode(r["code"]), r["message"])
            for r in cb.metrics.notes.filter(pl.col("cik") == cik).iter_rows(named=True)
        }
        flags: Flags = [
            (r["flag_id"], r["question"], json.loads(r["evidence"]))
            for r in cb.metrics.flags.filter(pl.col("cik") == cik).iter_rows(named=True)
        ]
        out.append(({**record, "is_stale": row["is_stale"]}, values, notes, flags))
    return out


def write(con: duckdb.DuckDBPyConnection, cb: CoherentBuild, work: Path) -> None:
    """Append the two companies to an open synthetic build whose tables exist: the engine's
    rows as they are (`companies`, `financials`, the metric tables, `prices_daily`)."""
    tables = {
        "companies": cb.companies,
        "financials": cb.financials,
        "metrics_snapshot": cb.metrics.snapshot,
        "metric_notes": cb.metrics.notes,
        "metric_history": cb.metrics.history,
        "flags": cb.metrics.flags,
        "prices_daily": cb.bars,
    }
    for table, frame in tables.items():
        if frame.is_empty():
            continue
        path = work / f"coherent_{table}.parquet"
        frame.write_parquet(path)
        con.execute(f"INSERT INTO {table} BY NAME SELECT * FROM read_parquet(?)", [str(path)])
