import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from polyquack.evaluation import runner
from polyquack.evaluation.preregistration import (
    InvalidPreregistration,
    PairSelection,
    parse_preregistration,
    preregister,
)
from polyquack.evaluation.readings import Reader
from polyquack.evaluation.runner import evaluate, reevaluate
from polyquack.ingestion.models import FeeRate, InstrumentInfo
from polyquack.ingestion.platforms import HYPERLIQUID, POLYMARKET
from polyquack.storage.db import Database
from polyquack.times import HOUR_MS, MINUTE_MS, from_iso, iso

from .conftest import T0, seed_pairs
from .evalkit import (
    D0,
    ENTRY,
    EXIT,
    FEE_FROM,
    H0,
    HL_TAKER,
    PM_TAKER,
    decision_at,
    export_run,
    fund_spread,
    future_data_violations,
    iso_decision,
    prereg,
    prereg_text,
    standard_books,
)

DAY_MS = 24 * HOUR_MS
REGISTERED_AT = H0 - 30 * MINUTE_MS
Spread = Callable[[int], float | None]


def selection_rules(top_k: int, lookback_days: int, hour_utc: int, **extra: Any) -> dict[str, Any]:
    selection = {"top_k": top_k, "lookback_days": lookback_days, "hour_utc": hour_utc, **extra}
    return {"window_hours": 3, "entry": ENTRY, "exit": EXIT, "pair_selection": selection}


def hour_of_day(hour_index: int) -> int:
    return (H0 + hour_index * HOUR_MS) % DAY_MS // HOUR_MS


def build_world(
    db: Database,
    spreads: dict[str, Spread],
    top_k: int,
    group_hour: int = 0,
    first: int = -60,
    last: int = 40,
    delisted: tuple[str, ...] = (),
) -> None:
    """Pairs with an hourly spread each (None leaves the hour unreported) and a daily group."""
    seed_pairs(db, list(spreads))
    with db.conn:
        db.conn.execute("UPDATE pair SET paired_at = ?", (iso(H0 - 60 * HOUR_MS),))
    db.sync_fees(POLYMARKET, [FeeRate("crypto", "0", PM_TAKER, 0.000125, FEE_FROM)], FEE_FROM)
    db.sync_fees(HYPERLIQUID, [FeeRate("", "0", HL_TAKER, 0.00015, FEE_FROM)], FEE_FROM)
    ids = {(t.asset, t.platform): t.instrument_id for t in db.targets()}
    for asset, spread in spreads.items():
        pm, hl = ids[asset, POLYMARKET], ids[asset, HYPERLIQUID]
        for hour in range(first, last + 1):
            value = spread(hour)
            if value is not None:
                fund_spread(db, pm, hl, H0 + hour * HOUR_MS, value)
        for hour in range(0, last + 1):
            standard_books(db, pm, hl, decision_at(hour))
        if asset in delisted:
            db.set_status(pm, "delisted", T0)
    rules = selection_rules(top_k, 1, hour_of_day(group_hour))
    preregister(db, prereg_text(rules=rules), REGISTERED_AT)


def groups(db: Database, run_id: int = 1) -> dict[int, list[tuple[str, int, float]]]:
    rows = db.conn.execute(
        "SELECT g.group_instant, a.symbol, g.rank, g.mean_abs_spread FROM pair_group g"
        " JOIN pair ON pair.id = g.pair_id JOIN asset a ON a.id = pair.asset_id"
        " WHERE g.run_id = ? ORDER BY g.group_instant, g.rank",
        (run_id,),
    ).fetchall()
    found: dict[int, list[tuple[str, int, float]]] = {}
    for instant, symbol, rank, mean in rows:
        found.setdefault((from_iso(instant) - D0) // HOUR_MS, []).append((symbol, rank, mean))
    return found


def decision(db: Database, asset: str, hour_index: int) -> tuple[str, str | None]:
    row = db.conn.execute(
        "SELECT d.action, d.cause FROM decision d JOIN pair ON pair.id = d.pair_id"
        " JOIN asset a ON a.id = pair.asset_id WHERE a.symbol = ? AND d.hour = ?",
        (asset, iso_decision(hour_index)),
    ).fetchone()
    assert row is not None, (asset, hour_index)
    return str(row[0]), row[1]


def positions(db: Database, asset: str) -> list[tuple[str, str | None]]:
    return db.conn.execute(
        "SELECT p.opened_at, p.closed_at FROM paper_position p JOIN pair ON pair.id = p.pair_id"
        " JOIN asset a ON a.id = pair.asset_id WHERE a.symbol = ? ORDER BY p.id",
        (asset,),
    ).fetchall()


def constant(value: float) -> Spread:
    return lambda hour: value


def test_ac1_a_valid_selection_parses() -> None:
    parsed = parse_preregistration(prereg_text(rules=selection_rules(3, 7, 12)))

    assert parsed.pair_selection == PairSelection(top_k=3, lookback_days=7, hour_utc=12)


def test_ac1_variant_1_text_parses_to_the_same_values_with_no_selection() -> None:
    parsed = parse_preregistration(prereg_text())

    assert parsed.pair_selection is None
    assert (parsed.method, parsed.window_hours, parsed.entry, parsed.exit) == (
        "E1",
        3,
        ENTRY,
        EXIT,
    )
    assert (parsed.size_per_leg, parsed.leverage, parsed.horizon_days) == (1000, 2, 28)
    assert (parsed.decision_minute, parsed.snapshot_max_age_s) == (21, 120)


@pytest.mark.parametrize(
    "selection",
    [
        {"top_k": 0, "lookback_days": 7, "hour_utc": 12},
        {"top_k": 1.5, "lookback_days": 7, "hour_utc": 12},
        {"top_k": True, "lookback_days": 7, "hour_utc": 12},
        {"top_k": 3, "lookback_days": 0, "hour_utc": 12},
        {"top_k": 3, "lookback_days": 7, "hour_utc": 24},
        {"top_k": 3, "lookback_days": 7, "hour_utc": -1},
        {"top_k": 3, "lookback_days": 7},
        {"top_k": 3, "lookback_days": 7, "hour_utc": 12, "extra": 1},
    ],
)
def test_ac1_an_invalid_selection_is_rejected(selection: dict[str, object]) -> None:
    rules = {"window_hours": 3, "entry": ENTRY, "exit": EXIT, "pair_selection": selection}

    with pytest.raises(InvalidPreregistration):
        parse_preregistration(prereg_text(rules=rules))


def test_ac1_a_misspelled_selection_key_is_rejected_not_ignored() -> None:
    rules = {"window_hours": 3, "entry": ENTRY, "exit": EXIT, "pair_selections": {"top_k": 1}}

    with pytest.raises(InvalidPreregistration, match="pair_selections"):
        parse_preregistration(prereg_text(rules=rules))


@pytest.mark.parametrize("where", ["top", "criterion"])
def test_ac1_unknown_keys_are_rejected_at_every_level(where: str) -> None:
    document = prereg()
    if where == "top":
        document["surprise"] = 1
    else:
        document["criterion"]["surprise"] = 1

    with pytest.raises(InvalidPreregistration, match="surprise"):
        parse_preregistration(json.dumps(document))


def test_ac2_the_group_matches_a_hand_computed_ranking(db: Database) -> None:

    def outside(hour: int) -> float:
        return 0.01 if hour in (-24, 1) else 0.0001

    spreads: dict[str, Spread] = {
        "AAA": lambda hour: 0.0003 if hour % 2 == 0 else -0.0003,
        "BBB": constant(0.0002),
        "CCC": constant(0.0002),
        "DDD": constant(-0.0004),
        "EEE": lambda hour: None if hour == -23 else 0.001,
        "FFF": outside,
        "GGG": constant(0.0009),
    }
    build_world(db, spreads, top_k=3, last=5, delisted=("GGG",))

    evaluate(db, decision_at(5) + MINUTE_MS)

    ranked = groups(db)[0]
    assert [(symbol, rank) for symbol, rank, _ in ranked] == [("DDD", 1), ("AAA", 2), ("BBB", 3)]
    assert [mean for _, _, mean in ranked] == pytest.approx([0.0004, 0.0003, 0.0002], abs=1e-9)
    assert set(groups(db)) == {0}


def test_dec6_decisions_before_the_first_group_instant_use_the_previous_one(db: Database) -> None:
    def aaa(hour: int) -> float:
        return 0.0003 if hour <= 5 else 0.0

    def bbb(hour: int) -> float:
        return 0.0001 if hour <= 0 else 0.0005

    build_world(db, {"AAA": aaa, "BBB": bbb}, top_k=1, group_hour=10, first=-60, last=20)

    evaluate(db, decision_at(20) + MINUTE_MS)

    found = groups(db)
    assert {hour: [symbol for symbol, _, _ in rows] for hour, rows in found.items()} == {
        -14: ["AAA"],
        10: ["BBB"],
    }
    assert decision(db, "AAA", 0)[0] == "open"
    assert decision(db, "BBB", 5) == ("hold", "not_selected")
    assert decision(db, "BBB", 10)[0] == "open"


def leaving_world(db: Database, aaa_after_24: float) -> None:
    def aaa(hour: int) -> float:
        return 0.0003 if hour <= 24 else aaa_after_24

    def bbb(hour: int) -> float:
        return 0.0001 if hour <= 0 else 0.0005

    build_world(db, {"AAA": aaa, "BBB": bbb}, top_k=1, last=40)
    evaluate(db, decision_at(40) + MINUTE_MS)


def test_ac3_a_pair_leaving_the_group_keeps_its_position_until_the_exit_rule(db: Database) -> None:
    def aaa(hour: int) -> float:
        return 0.0003 if hour <= 30 else 0.0

    def bbb(hour: int) -> float:
        return 0.0001 if hour <= 0 else 0.0005

    build_world(db, {"AAA": aaa, "BBB": bbb}, top_k=1, last=40)

    evaluate(db, decision_at(40) + MINUTE_MS)

    assert [symbol for symbol, _, _ in groups(db)[0]] == ["AAA"]
    assert [symbol for symbol, _, _ in groups(db)[24]] == ["BBB"]
    assert positions(db, "AAA") == [(iso_decision(0), iso_decision(33))]
    assert all(decision(db, "AAA", hour) == ("hold", None) for hour in range(24, 33))
    assert decision(db, "AAA", 33) == ("close", None)
    assert positions(db, "BBB")[0][0] == iso_decision(24)


def test_ac3_an_open_signal_outside_the_group_is_a_hold_not_selected(db: Database) -> None:
    leaving_world(db, 0.0003)

    assert [decision(db, "BBB", hour) for hour in (1, 12, 23)] == [("hold", "not_selected")] * 3
    assert decision(db, "BBB", 0) == ("hold", None)


def test_ac3_a_reverse_outside_the_group_becomes_a_close_not_selected(db: Database) -> None:
    leaving_world(db, -0.0003)

    assert decision(db, "AAA", 26) == ("hold", None)
    assert decision(db, "AAA", 27) == ("close", "not_selected")
    assert positions(db, "AAA") == [(iso_decision(0), iso_decision(27))]
    assert decision(db, "AAA", 28) == ("hold", "not_selected")


def test_ac4_spreads_after_the_group_instant_do_not_change_the_group(tmp_path: Path) -> None:
    quiet = Database(tmp_path / "quiet.db")
    loud = Database(tmp_path / "loud.db")
    base: dict[str, Spread] = {"AAA": constant(0.0003), "BBB": constant(0.0002)}
    build_world(quiet, {**base, "CCC": constant(0.0001)}, top_k=1, last=5)
    build_world(loud, {**base, "CCC": lambda hour: 0.0001 if hour <= 0 else 0.05}, top_k=1, last=5)

    for database in (quiet, loud):
        evaluate(database, decision_at(5) + MINUTE_MS)

    assert groups(loud)[0] == groups(quiet)[0]
    assert [symbol for symbol, _, _ in groups(loud)[0]] == ["AAA"]
    assert future_data_violations(loud) == 0


def test_ac5_two_reevaluations_give_identical_exports_groups_included(db: Database) -> None:
    leaving_world(db, -0.0003)
    now = decision_at(40) + MINUTE_MS

    first = reevaluate(db, 1, now).run_id
    second = reevaluate(db, 1, now + MINUTE_MS).run_id

    assert groups(db, first) == groups(db, second) == groups(db, 1)
    assert set(groups(db, first)) == {0, 24}
    assert export_run(db, first) == export_run(db, second)
    assert '"groups"' in export_run(db, first)


def group_instants(db: Database, run_id: int = 1) -> list[int]:
    rows = db.conn.execute(
        "SELECT group_instant FROM pair_group_instant WHERE run_id = ? ORDER BY group_instant",
        (run_id,),
    )
    return [(from_iso(row[0]) - D0) // HOUR_MS for row in rows]


def pair_late(db: Database, symbol: str, at_ms: int, spread: float) -> None:
    """Pair a new asset at `at_ms` whose funding history is backfilled over the lookback."""
    db.upsert_instruments(POLYMARKET, [InstrumentInfo(symbol, f"{symbol}-USD", symbol)], at_ms)
    db.upsert_instruments(HYPERLIQUID, [InstrumentInfo(symbol, symbol, symbol)], at_ms)
    db.pair_instruments(at_ms)
    ids = {(t.asset, t.platform): t.instrument_id for t in db.targets()}
    for hour in range(-60, 41):
        fund_spread(
            db, ids[symbol, POLYMARKET], ids[symbol, HYPERLIQUID], H0 + hour * HOUR_MS, spread
        )


def lock_error() -> sqlite3.OperationalError:
    error = sqlite3.OperationalError("database is locked")
    error.sqlite_errorcode = sqlite3.SQLITE_BUSY
    return error


def test_f1_a_pair_paired_after_the_group_instant_does_not_enter_that_group(db: Database) -> None:
    build_world(db, {"AAA": constant(0.0003)}, top_k=1, last=40)
    evaluate(db, decision_at(5) + MINUTE_MS)
    pair_late(db, "ZZZ", H0 + 10 * HOUR_MS, 0.01)
    evaluate(db, decision_at(12) + MINUTE_MS)

    rerun = reevaluate(db, 1, decision_at(12) + MINUTE_MS).run_id

    assert [symbol for symbol, _, _ in groups(db)[0]] == ["AAA"]
    assert groups(db, rerun)[0] == groups(db)[0]


def test_f2_an_empty_group_is_stored_and_not_ranked_again_the_same_day(db: Database) -> None:
    def aaa(hour: int) -> float | None:
        return None if hour == -10 else 0.0003

    build_world(db, {"AAA": aaa}, top_k=1, last=40)
    evaluate(db, decision_at(1) + MINUTE_MS)
    assert [decision(db, "AAA", hour) for hour in (0, 1)] == [("hold", "not_selected")] * 2
    ids = {(t.asset, t.platform): t.instrument_id for t in db.targets()}
    fund_spread(db, ids["AAA", POLYMARKET], ids["AAA", HYPERLIQUID], H0 - 10 * HOUR_MS, 0.0003)

    evaluate(db, decision_at(3) + MINUTE_MS)

    assert groups(db) == {}
    assert group_instants(db) == [0]
    assert decision(db, "AAA", 2) == ("hold", "not_selected")
    assert '"group_instants": [["' in export_run(db, 1)


def test_f3_every_pair_is_barred_when_the_group_is_empty(db: Database) -> None:
    build_world(db, {"AAA": lambda hour: None if hour == -10 else 0.0003}, top_k=1, last=5)

    evaluate(db, decision_at(5) + MINUTE_MS)

    assert positions(db, "AAA") == []
    assert decision(db, "AAA", 3) == ("hold", "not_selected")


def test_f3_a_second_evaluate_on_the_same_day_reads_the_stored_group_back(db: Database) -> None:
    build_world(db, {"AAA": constant(0.0006), "BBB": constant(0.0004)}, top_k=1, last=40)
    evaluate(db, decision_at(3) + MINUTE_MS)
    stored = groups(db)

    evaluate(db, decision_at(6) + MINUTE_MS)

    assert groups(db) == stored
    assert decision(db, "AAA", 6)[0] in {"open", "hold"}
    assert decision(db, "BBB", 6) == ("hold", "not_selected")


def test_f3_a_locked_group_write_blocks_the_due_pairs_and_is_deferred(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_world(db, {"AAA": constant(0.0003)}, top_k=1, last=40)
    original = runner._rank_and_store_group

    calls: list[int] = []

    def locked_once(*args: Any) -> None:
        calls.append(1)
        if len(calls) == 1:
            raise lock_error()
        original(*args)

    monkeypatch.setattr(runner, "_rank_and_store_group", locked_once)
    summary = evaluate(db, decision_at(1) + MINUTE_MS)

    assert summary.deferred == 1 and summary.decided == 0
    assert db.conn.execute("SELECT count(*) FROM decision").fetchone()[0] == 0
    evaluate(db, decision_at(1) + 2 * MINUTE_MS)
    assert decision(db, "AAA", 1)[0] in {"open", "hold"}


def test_f3_hour_utc_23_is_accepted_and_24_is_rejected() -> None:
    assert parse_preregistration(prereg_text(rules=selection_rules(1, 1, 23))).pair_selection

    with pytest.raises(InvalidPreregistration):
        parse_preregistration(prereg_text(rules=selection_rules(1, 1, 24)))


def planned_cause(db: Database, may_open: bool, selected: bool) -> tuple[str, str | None]:
    pair = runner._load_pairs(db)[1]
    rule = parse_preregistration(prereg_text(rules=selection_rules(1, 1, 0)))
    reader = Reader(db.conn, decision_at(5))
    outcome = runner._plan(db, reader, rule, pair, None, decision_at(5), may_open, selected)
    return outcome.action, outcome.cause


def test_dec13_an_open_barred_by_selection_alone_is_not_selected(db: Database) -> None:
    build_world(db, {"AAA": constant(0.0003)}, top_k=1, last=5)

    assert planned_cause(db, may_open=True, selected=False) == ("hold", "not_selected")


def test_dec13_an_open_also_barred_by_the_last_instant_records_what_it_does_without_selection(
    db: Database,
) -> None:
    build_world(db, {"AAA": constant(0.0003)}, top_k=1, last=5)

    barred = planned_cause(db, may_open=False, selected=True)

    assert barred == ("hold", None)
    assert planned_cause(db, may_open=False, selected=False) == barred
