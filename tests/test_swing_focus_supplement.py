"""A new v4 research admission cannot displace account commitments or exceed 16."""
from datetime import datetime, timedelta, timezone

import pytest

from test_short_swing import bars
from test_task_work_units import manifest
from trading_system.intelligence_workflow import build_frontier, verify_frontier
from trading_system.redline.execution import ExecutionContractError
from trading_system.research_followup import create_scope, pending_candidates
from trading_system.tech_focus import FOCUS_POLICY, focus_universe, research_cells, scan_filters, themes_for_symbol


@pytest.fixture(scope="module")
def research():
    as_of = datetime(2026, 12, 11, 23, tzinfo=timezone.utc)
    universe = focus_universe()
    ids = {symbol: "us:" + symbol for symbol in universe}
    # A deliberately lopsided rank order exercises the second theme's quota.
    semis = [s for s in universe if "semiconductor_cycle" in themes_for_symbol(s)]
    ai = [s for s in universe if "ai_infrastructure" in themes_for_symbol(s)]
    frame = bars()
    frame["Volume"] *= 3
    frames = {symbol: frame for symbol in [*semis[:24], *ai[:10], "MU", "NVDA"]}
    data = {"spy": bars(), "stock_ohlcv": frames}
    opts = dict(as_of=as_of, market_snapshot_ref={"sha256": "a" * 64},
                portfolio_state={"positions": [{"ticker": "MU"}], "pending": [{"ticker": "NVDA"}]},
                focus_profile=FOCUS_POLICY.to_dict(), scan_filters=scan_filters(),
                sector_symbols=list(FOCUS_POLICY.sector_etfs))
    original = build_frontier(data, universe, ids, swing=True, **opts)
    assert original["symbols"][:2] == ["MU", "NVDA"]
    assert len(original["symbols"]) == FOCUS_POLICY.frontier_size
    discovered = original["setup_discovery"]["uncovered"]
    scans = {s: dict(row) for s, row in original["rank_audit"].items()}
    for symbol in discovered:
        scans[symbol].update(selection="research_missing", market_selection="supplement")
    pending = pending_candidates(original, scans, manifest(as_of=as_of.isoformat(),
        deadline_at=(as_of + timedelta(hours=2)).isoformat()))

    def next_options(symbols):
        scope = create_scope(pending, symbols, parent_receipt_sha256="b" * 64,
                             requested_at=as_of + timedelta(minutes=1))
        return {**opts, "as_of": as_of + timedelta(minutes=2), "research_scope": scope}

    return data, universe, ids, original, next_options


def test_supplements_replace_ranked_names_once_with_account_and_theme_protection(research):
    data, universe, ids, original, next_options = research
    symbol = original["setup_discovery"]["uncovered"][0]
    opts = next_options([symbol])
    new = build_frontier(data, universe, ids, swing=True, **opts)
    assert len(new["symbols"]) == len(set(new["symbols"])) == 16
    assert new["symbols"][:2] == ["MU", "NVDA"] and symbol in new["symbols"]
    assert "authorized_pending_research" in new["selection_reasons"][symbol]
    assert symbol not in new["setup_discovery"]["uncovered"]
    assert set(new["setup_discovery"]["uncovered"]) == set(new["setup_discovery"]["templates"]) - set(new["symbols"])
    assert sum(new["focus"]["theme_selected_counts"].values()) == 14
    assert len(new["focus"]["theme_selected_counts"]) == 2
    assert min(new["focus"]["theme_selected_counts"].values()) >= FOCUS_POLICY.theme_minimum
    assert new["supplement_scope_sha256"] == opts["research_scope"]["manifest_sha256"]
    assert symbol not in original["symbols"]
    assert any(c["target_id"] == "security:" + ids[symbol] for c in research_cells(new))
    verify_frontier(new, data, universe, **opts)
    with pytest.raises(ExecutionContractError):
        verify_frontier({**new, "symbols": original["symbols"]}, data, universe, **opts)


def test_supplement_without_a_new_observation_remains_missing(research):
    data, universe, ids, original, next_options = research
    symbol = original["setup_discovery"]["uncovered"][0]
    reduced = {**data, "stock_ohlcv": {s: f for s, f in data["stock_ohlcv"].items() if s != symbol}}
    new = build_frontier(reduced, universe, ids, swing=True, **next_options([symbol]))
    assert symbol not in new["symbols"] and len(new["symbols"]) == 16
    assert new["missing"] == [{"symbol": symbol, "reason": "market_observation_missing",
                               "basis": "authorized_pending_research"}]


def test_same_account_symbol_is_not_charged_twice_or_readmitted_without_filters(research):
    data, universe, ids, original, next_options = research
    symbol, other = original["setup_discovery"]["uncovered"][:2]
    opts = next_options([symbol, other])
    opts["portfolio_state"] = {"positions": [{"ticker": symbol}], "pending": [{"ticker": "MU"}]}
    reduced = {**data, "stock_ohlcv": {**data["stock_ohlcv"], other: bars().tail(12)}}
    new = build_frontier(reduced, universe, ids, swing=True, **opts)
    assert new["symbols"][:2] == [symbol, "MU"] and len(set(new["symbols"])) == len(new["symbols"]) == 16
    assert {"admitted_holding_or_pending", "authorized_pending_research"} <= set(new["selection_reasons"][symbol])
    assert other in new["symbols"] and new["rank_audit"][other]["hard_filter"] == "short_history"
    assert other not in new["setup_discovery"]["templates"] and new["not_a_trade_approval"]


def test_impossible_supplement_does_not_silently_omit_requested_symbols_or_a_theme(research):
    data, universe, ids, original, next_options = research
    pending = original["setup_discovery"]["uncovered"]
    semis = [s for s in pending if "semiconductor_cycle" in themes_for_symbol(s)]
    assert len(semis) >= 11 and len(pending) >= 15
    for symbols in (pending[:15], semis[:11]):
        with pytest.raises(ExecutionContractError, match="supplement"):
            build_frontier(data, universe, ids, swing=True, **next_options(symbols))


def test_scope_integrity_is_required_before_ranking_reserved_targets(research):
    data, universe, ids, original, next_options = research
    symbol = original["setup_discovery"]["uncovered"][0]
    opts = next_options([symbol])
    opts["research_scope"]["symbols"] = ["MU"]
    with pytest.raises(ValueError, match="SCOPE"):
        build_frontier(data, universe, ids, swing=True, **opts)
