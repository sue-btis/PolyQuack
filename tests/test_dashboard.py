import threading
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

import pytest

from polyquack import cli
from polyquack.dashboard import (
    FLAT,
    HOST,
    NO_DATA,
    NOT_APPLICABLE,
    Dashboard,
    Source,
    gather,
    make_server,
    render_html,
    render_page,
)
from polyquack.evaluation import preregistration
from polyquack.evaluation.preregistration import parse_preregistration, preregister
from polyquack.evaluation.readings import Reader
from polyquack.evaluation.runner import (
    DAY_MS,
    live_runs,
    load_pairs,
    mean_spread,
    window_spreads,
)
from polyquack.evaluation.verdict import annual_return, max_collateral, position_amounts
from polyquack.ingestion.platforms import HYPERLIQUID, POLYMARKET
from polyquack.ingestion.service import FUNDING_DEADLINE_AFTER_HOUR_MS
from polyquack.status import GapInterval
from polyquack.storage.db import Database
from polyquack.times import HOUR_MS, MINUTE_MS, iso

from .conftest import seed_pairs
from .evalkit import (
    H0,
    decision_at,
    fund,
    fund_spread,
    iso_decision,
    prereg_text,
    run_hours,
    seed_books,
    seed_prices,
    seed_world,
    set_margin,
    standard_books,
)

REGISTERED_AT = H0 - 30 * MINUTE_MS
NOW = decision_at(2) + MINUTE_MS


def _live_world(db: Database, text: str | None = None) -> tuple[int, int]:
    """A pair that opens a short Polymarket position at the first decision and holds it."""
    pm, hl = seed_world(db)
    preregister(db, prereg_text() if text is None else text, REGISTERED_AT)
    for instrument in (pm, hl):
        seed_prices(db, instrument, H0 - HOUR_MS, 10 * 60, 100.0)
    set_margin(db, pm, H0 - 24 * HOUR_MS, 0.05)
    set_margin(db, hl, H0 - 24 * HOUR_MS, 0.02)
    for hour in range(3):
        fund_spread(db, pm, hl, H0 + hour * HOUR_MS, 0.0005)
        standard_books(db, pm, hl, decision_at(hour))
    run_hours(db, 0, 1, 2)
    return pm, hl


def _source(dashboard: Dashboard, platform: str, kind: str) -> Source:
    return next(s for s in dashboard.sources if (s.platform, s.kind) == (platform, kind))


def test_ac1_the_server_binds_to_loopback_only(tmp_path: Path) -> None:
    Database(tmp_path / "test.db")
    server = make_server(tmp_path / "test.db", (), lambda: NOW, port=0)
    try:
        assert HOST == "127.0.0.1"
        assert server.server_address[0] == "127.0.0.1"
    finally:
        server.server_close()


def test_ac1_ac5_a_request_reads_the_database_afresh_and_unknown_paths_are_not_found(
    tmp_path: Path,
) -> None:
    db = Database(tmp_path / "test.db")
    pm, _ = seed_world(db)
    server = make_server(tmp_path / "test.db", (), lambda: H0 + 11 * HOUR_MS, port=0)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        first = urllib.request.urlopen(url + "/").read().decode()
        seed_prices(db, pm, H0 + 10 * HOUR_MS, 1, 100.0)
        second = urllib.request.urlopen(url + "/").read().decode()
        with pytest.raises(urllib.error.HTTPError) as missing:
            urllib.request.urlopen(url + "/other")
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    assert iso(H0 + 10 * HOUR_MS) not in first
    assert f"Data as of {iso(H0 + 10 * HOUR_MS)}" in second
    assert missing.value.code == 404


def test_ac2_a_pairs_values_match_the_evaluators_functions(db: Database) -> None:
    _live_world(db)
    rule = parse_preregistration(prereg_text())
    run, pair = live_runs(db)[0], load_pairs(db)[1]
    cutoff = decision_at(2)
    hour = cutoff - rule.decision_minute * MINUTE_MS
    spreads = window_spreads(Reader(db.conn, cutoff), rule, pair, hour)
    amounts = position_amounts(db, Reader(db.conn, NOW), run, pair, 1, "short")
    measured = db.conn.execute(
        "SELECT basis, polymarket_liquidation_distance, hyperliquid_liquidation_distance"
        " FROM position_measurement ORDER BY minute DESC LIMIT 1"
    ).fetchone()
    assert measured[1] != measured[2]

    view = gather(db, (), NOW).runs[0].pairs[0]

    assert view.symbol == "AAA"
    assert view.current_spread == pytest.approx(spreads[hour])
    assert view.cumulative_spread == pytest.approx(mean_spread(spreads))
    assert (view.side, view.notional, view.opened_at) == ("short", 1000.0, iso_decision(0))
    assert view.amounts == amounts
    assert view.basis == measured[0]
    assert view.liquidation_distance == min(measured[1], measured[2])
    assert view.decision_hour_ms == hour


def test_ac2_the_pairs_gaps_of_the_last_24_hours_are_listed_with_their_platform(
    db: Database,
) -> None:
    pm, _ = _live_world(db)
    db.insert_gap(POLYMARKET, pm, "price", NOW - HOUR_MS, NOW - HOUR_MS + 1, "x", "final")
    db.insert_gap(POLYMARKET, pm, "price", NOW - 25 * HOUR_MS, NOW - 25 * HOUR_MS + 1, "x", "final")

    gaps = gather(db, (), NOW).runs[0].pairs[0].gaps

    assert [(platform, gap.kind) for platform, gap in gaps] == [(POLYMARKET, "price")]


def test_ac2_absent_values_are_none_and_render_as_no_data_never_zero(db: Database) -> None:
    pm, hl = seed_world(db)
    preregister(db, prereg_text(), REGISTERED_AT)
    fund(db, hl, H0, 0.0001)
    run_hours(db, 0)

    dashboard = gather(db, (), decision_at(0) + MINUTE_MS)

    view = dashboard.runs[0].pairs[0]
    assert (view.current_spread, view.cumulative_spread, view.side, view.amounts) == (
        None,
        None,
        None,
        None,
    )
    assert (view.basis, view.liquidation_distance, dashboard.runs[0].estimated_return) == (
        None,
        None,
        None,
    )
    assert NO_DATA in render_html(dashboard)


def test_ac2_a_null_basis_is_no_data_not_zero(db: Database) -> None:
    _live_world(db)
    with db.conn:
        db.conn.execute(
            "UPDATE position_measurement SET basis = NULL WHERE minute ="
            " (SELECT max(minute) FROM position_measurement)"
        )

    view = gather(db, (), NOW).runs[0].pairs[0]

    assert view.basis is None
    assert view.liquidation_distance is not None


@pytest.mark.parametrize(("age_minutes", "stale"), [(14, False), (15, False), (16, True)])
def test_ac3_a_book_or_price_source_is_stale_after_more_than_15_minutes(
    db: Database, age_minutes: int, stale: bool
) -> None:
    pm, _ = seed_world(db)
    minute = H0 + 5 * HOUR_MS
    seed_books(db, pm, [minute])
    seed_prices(db, pm, minute, 1, 100.0)

    dashboard = gather(db, (), minute + age_minutes * MINUTE_MS)

    for kind in ("book", "price"):
        source = _source(dashboard, POLYMARKET, kind)
        assert (source.latest_ms, source.stale) == (minute, stale)


@pytest.mark.parametrize(("late_minutes", "stale"), [(14, False), (15, False), (16, True)])
def test_ac3_a_funding_source_is_stale_when_the_next_hour_is_over_15_minutes_late(
    db: Database, late_minutes: int, stale: bool
) -> None:
    pm, _ = seed_world(db)
    fund(db, pm, H0, 0.0001)
    assert FUNDING_DEADLINE_AFTER_HOUR_MS == 15 * MINUTE_MS

    dashboard = gather(db, (), H0 + HOUR_MS + late_minutes * MINUTE_MS)

    assert _source(dashboard, POLYMARKET, "funding").stale is stale


def test_ac3_a_source_without_readings_is_stale_and_has_no_latest_time(db: Database) -> None:
    seed_world(db)

    source = _source(gather(db, (), NOW), HYPERLIQUID, "book")

    assert (source.latest_ms, source.stale) == (None, True)


def test_ac3_the_sources_gaps_of_the_last_24_hours_keep_open_ones_identifiable(
    db: Database,
) -> None:
    pm, _ = seed_world(db)
    db.insert_gap(POLYMARKET, pm, "funding", NOW - HOUR_MS, NOW, "<b>cause</b>", "open")
    db.insert_gap(POLYMARKET, pm, "price", NOW - HOUR_MS, NOW, "x", "final")
    db.insert_gap(POLYMARKET, pm, "price", NOW - 25 * HOUR_MS, NOW - 24 * HOUR_MS, "x", "final")

    dashboard = gather(db, (), NOW)
    html = render_html(dashboard)

    assert [(g.kind, g.status) for g in _source(dashboard, POLYMARKET, "funding").gaps] == [
        ("funding", "open")
    ]
    assert [(g.kind, g.status) for g in _source(dashboard, POLYMARKET, "price").gaps] == [
        ("price", "final")
    ]
    assert "open funding gap" in html and "final price gap" in html
    assert "&lt;b&gt;cause&lt;/b&gt;" in html and "<b>cause</b>" not in html


def _two_pairs(db: Database) -> tuple[list[int], list[int]]:
    seed_pairs(db, ["AAA", "BBB"])
    targets = db.targets()
    return (
        [t.instrument_id for t in targets if t.platform == POLYMARKET],
        [t.instrument_id for t in targets if t.platform == HYPERLIQUID],
    )


def test_dec14_a_platform_wide_gap_is_listed_once_per_source_and_a_single_instrument_gap_too(
    db: Database,
) -> None:
    pms, _ = _two_pairs(db)
    for instrument in pms:
        db.insert_gap(
            POLYMARKET, instrument, "price", NOW - 2 * HOUR_MS, NOW - HOUR_MS, "o", "final"
        )
    db.insert_gap(POLYMARKET, pms[0], "price", NOW - 5 * HOUR_MS, NOW - 4 * HOUR_MS, "o", "final")

    dashboard = gather(db, (), NOW)

    gaps = _source(dashboard, POLYMARKET, "price").gaps
    assert [(g.starts_at, g.ends_at) for g in gaps] == [
        (iso(NOW - 5 * HOUR_MS), iso(NOW - 4 * HOUR_MS)),
        (iso(NOW - 2 * HOUR_MS), iso(NOW - HOUR_MS)),
    ]
    assert render_html(dashboard).count(f"final price gap {iso(NOW - 2 * HOUR_MS)}") == 1


def test_dec14_the_same_interval_with_another_status_or_cause_is_not_merged(db: Database) -> None:
    pms, _ = _two_pairs(db)
    db.insert_gap(POLYMARKET, pms[0], "price", NOW - HOUR_MS, NOW, "o", "open")
    db.insert_gap(POLYMARKET, pms[1], "price", NOW - HOUR_MS, NOW, "o", "final")
    db.insert_gap(POLYMARKET, pms[1], "price", NOW - HOUR_MS, NOW, "other", "final")

    assert len(_source(gather(db, (), NOW), POLYMARKET, "price").gaps) == 3


def _pair_row_of(html: str, symbol: str) -> str:
    rows = (row.split("</tr>")[0] + "</tr>" for row in html.split("<tr>"))
    return next(row for row in rows if row.startswith(f"<td>{symbol}</td>"))


def test_dec14_the_pair_row_shows_the_gap_count_and_how_many_are_open_not_the_list(
    db: Database,
) -> None:
    pm, hl = _live_world(db)
    db.insert_gap(POLYMARKET, pm, "price", NOW - 3 * HOUR_MS, NOW - 2 * HOUR_MS, "x", "final")
    db.insert_gap(POLYMARKET, pm, "price", NOW - HOUR_MS, NOW, "x", "open")
    db.insert_gap(HYPERLIQUID, hl, "book_snapshot", NOW - HOUR_MS, NOW, "x", "final")

    row = _pair_row_of(render_html(gather(db, (), NOW)), "AAA")

    assert "<td>3 (1 open)</td>" in row
    assert "price" not in row and iso(NOW - HOUR_MS) not in row


def test_dec14_a_pair_row_without_open_gaps_shows_only_the_count_and_none_when_empty(
    db: Database,
) -> None:
    pm, _ = _live_world(db)
    assert _pair_row_of(render_html(gather(db, (), NOW)), "AAA").endswith("<td>none</td></tr>")
    db.insert_gap(POLYMARKET, pm, "price", NOW - HOUR_MS, NOW, "x", "final")

    row = _pair_row_of(render_html(gather(db, (), NOW)), "AAA")

    assert row.endswith("<td>1</td></tr>")


def test_ac4_day_and_estimated_return_follow_the_elapsed_days_of_the_run(db: Database) -> None:
    _live_world(db)
    run = live_runs(db)[0]
    amounts = position_amounts(db, Reader(db.conn, NOW), run, load_pairs(db)[1], 1, "short")
    opened_ms = decision_at(0)
    later = NOW + 3 * DAY_MS

    view = gather(db, (), later).runs[0]

    elapsed_days = (later - run.starts_ms) / DAY_MS
    collateral = max_collateral([(opened_ms, None, 1000.0)])
    assert (view.day, view.horizon_days, view.min_annual_return) == (4, 28, 0.10)
    assert view.estimated_return == pytest.approx(
        annual_return(amounts.net(), collateral, elapsed_days)
    )


def test_ac4_the_horizon_and_threshold_come_from_the_preregistration(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(preregistration, "HORIZON_DAYS", 14)
    monkeypatch.setattr(preregistration, "CRITERION_ANNUAL_NET_RETURN", 0.05)
    text = prereg_text(horizon_days=14, criterion={"min_annual_net_return_on_collateral": 0.05})
    _live_world(db, text)

    dashboard = gather(db, (), NOW)

    view = dashboard.runs[0]
    assert (view.horizon_days, view.min_annual_return) == (14, 0.05)
    html = render_html(dashboard)
    assert "Day 1 of 14" in html and "5.00%" in html


def test_ac4_a_finished_run_shows_its_stored_verdict(db: Database) -> None:
    _live_world(db)
    with db.conn:
        db.conn.execute(
            "INSERT INTO run (variant_id, mode, starts_at, ends_at, status)"
            " VALUES (1, 'reevaluation', ?, ?, 'complete')",
            (iso(H0), iso(H0 + 28 * DAY_MS)),
        )
        db.conn.execute(
            "INSERT INTO verdict VALUES (2, ?, 'continue', 1000, 0.12, '{}', 1, NULL)",
            (iso(H0 + 29 * DAY_MS),),
        )

    dashboard = gather(db, (), NOW)

    assert [r.id for r in dashboard.runs] == [1]
    (finished,) = dashboard.finished
    assert (finished.id, finished.outcome, finished.annual_return) == (2, "continue", 0.12)
    assert "12.00%" in render_html(dashboard)


def test_ac5_data_as_of_is_the_latest_stored_reading_and_the_page_time(db: Database) -> None:
    pm, _ = _live_world(db)
    before = gather(db, (), NOW).data_as_of_ms
    newest = H0 + 10 * HOUR_MS
    seed_prices(db, pm, newest, 1, 100.0)

    dashboard = gather(db, (), NOW)

    assert before is not None and before < newest
    assert dashboard.data_as_of_ms == newest
    html = render_html(dashboard)
    assert f"Data as of {iso(newest)}" in html
    assert f"generated {iso(NOW)}" in html


def test_labels_use_domain_language_and_no_table_names(db: Database) -> None:
    _live_world(db)

    html = render_html(gather(db, (), NOW))

    for term in ("Funding", "spread", "Basis", "Distance to liquidation"):
        assert term in html
    for name in ("book_snapshot", "price_reading", "position_measurement", "paper_"):
        assert name not in html


def test_a_page_rendered_while_another_connection_writes_raises_nothing_and_blocks_no_writer(
    tmp_path: Path,
) -> None:
    path = tmp_path / "shared.db"
    db = Database(path)
    pm, _ = _live_world(db)
    written: list[int] = []
    errors: list[Exception] = []

    def write_prices() -> None:
        try:
            writer = Database(path)
            for step in range(100):
                seed_prices(writer, pm, H0 + 20 * HOUR_MS + step * MINUTE_MS, 1, 100.0)
                written.append(step)
        except Exception as error:
            errors.append(error)

    thread = threading.Thread(target=write_prices)
    thread.start()
    while thread.is_alive():
        assert "Data as of" in render_page(path, (), NOW)
    thread.join()

    assert errors == []
    assert len(written) == 100


def test_the_dashboard_command_refuses_a_missing_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("POLYQUACK_DB", str(tmp_path / "missing.db"))

    assert cli.main(["dashboard"]) == 1
    assert "No database" in capsys.readouterr().err


def test_the_dashboard_command_serves_the_configured_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    Database(tmp_path / "test.db")
    monkeypatch.setenv("POLYQUACK_DB", str(tmp_path / "test.db"))
    served: list[tuple[object, ...]] = []
    monkeypatch.setattr(cli, "serve", lambda *args: served.append(args))

    assert cli.main(["dashboard"]) == 0
    assert served == [(tmp_path / "test.db", ())]


def test_dec12_the_pair_row_shows_the_hour_of_its_latest_decision(db: Database) -> None:
    _live_world(db)
    stopped_at = NOW + 5 * DAY_MS

    html = render_html(gather(db, (), stopped_at))

    assert iso(decision_at(2) - 21 * MINUTE_MS) in html


@pytest.mark.parametrize("lag_ms", [-60_000, -3_000, 60_000])
@pytest.mark.parametrize(("late_minutes", "stale"), [(14, False), (16, True)])
def test_ac3_a_funding_reading_off_the_hour_keeps_the_15_minute_boundary(
    db: Database, lag_ms: int, late_minutes: int, stale: bool
) -> None:
    # Ingestion accepts funding source times up to a minute from the hour.
    pm, _ = seed_world(db)
    fund(db, pm, H0, 0.0001, lag_ms=lag_ms)

    dashboard = gather(db, (), H0 + HOUR_MS + late_minutes * MINUTE_MS)

    assert _source(dashboard, POLYMARKET, "funding").stale is stale


@pytest.mark.parametrize(
    "closing",
    [
        "closed_at = '{closed_at}'",
        "status = 'closed'",
        "closed_at = '{closed_at}', status = 'closed'",
    ],
)
def test_a_closed_position_is_not_shown_as_held_but_still_counts_in_net(
    db: Database, closing: str
) -> None:
    _live_world(db)
    with db.conn:
        db.conn.execute(f"UPDATE paper_position SET {closing.format(closed_at=iso_decision(1))}")

    view = gather(db, (), NOW).runs[0].pairs[0]

    assert (view.side, view.notional, view.opened_at) == (None, None, None)
    assert (view.basis, view.liquidation_distance) == (None, None)
    assert view.amounts is not None


def test_ac2_gaps_on_the_hyperliquid_leg_appear_in_the_pairs_row(db: Database) -> None:
    pm, hl = _live_world(db)
    db.insert_gap(POLYMARKET, pm, "price", NOW - HOUR_MS, NOW - HOUR_MS + 1, "x", "final")
    db.insert_gap(HYPERLIQUID, hl, "book_snapshot", NOW - HOUR_MS, NOW - HOUR_MS + 1, "x", "final")

    gaps = gather(db, (), NOW).runs[0].pairs[0].gaps

    assert [(platform, gap.kind) for platform, gap in gaps] == [
        (POLYMARKET, "price"),
        (HYPERLIQUID, "book_snapshot"),
    ]


def test_ac4_the_day_never_exceeds_the_horizon(db: Database) -> None:
    _live_world(db)

    view = gather(db, (), NOW + 40 * DAY_MS).runs[0]

    assert (view.day, view.horizon_days) == (28, 28)


def test_the_source_gap_row_escapes_its_values(db: Database) -> None:
    seed_world(db)
    dashboard = gather(db, (), NOW)
    gap = GapInterval("price", "<i>from</i>", "<u>to</u>", "<em>why</em>", "<s>open</s>")
    hostile = replace(_source(dashboard, POLYMARKET, "price"), gaps=[gap])

    html = render_html(replace(dashboard, sources=[hostile]))

    for tag in ("i", "u", "em", "s"):
        assert f"<{tag}>" not in html
    assert "&lt;s&gt;open&lt;/s&gt; price gap &lt;i&gt;from&lt;/i&gt;" in html


def test_a_stale_source_renders_a_warning(db: Database) -> None:
    seed_world(db)
    dashboard = gather(db, (), NOW)
    source = replace(_source(dashboard, POLYMARKET, "book"), stale=True)

    html = render_html(replace(dashboard, sources=[source]))

    assert "No recent data" in html


def test_the_dashboard_command_passes_the_configured_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    Database(tmp_path / "test.db")
    monkeypatch.setenv("POLYQUACK_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("POLYQUACK_ASSETS", "AAA,BBB")
    served: list[tuple[object, ...]] = []
    monkeypatch.setattr(cli, "serve", lambda *args: served.append(args))

    assert cli.main(["dashboard"]) == 0
    assert served == [(tmp_path / "test.db", ("AAA", "BBB"))]


def _flat_pair_world(db: Database) -> int:
    pm, hl = seed_world(db)
    preregister(db, prereg_text(), REGISTERED_AT)
    fund(db, hl, H0, 0.0001)
    run_hours(db, 0)
    return pm


def test_dec13_a_pair_that_never_held_a_position_renders_flat_and_not_applicable(
    db: Database,
) -> None:
    _flat_pair_world(db)

    row = _pair_row_of(render_html(gather(db, (), decision_at(0) + MINUTE_MS)), "AAA")

    cells = row.split("<td>")
    assert cells[5] == "flat</td>"
    assert [cells[i].removesuffix("</td>") for i in (6, 7, 8)] == [NOT_APPLICABLE] * 3
    assert NOT_APPLICABLE != NO_DATA and FLAT == "flat"


def test_dec13_a_pair_with_a_closed_position_is_flat_and_still_shows_its_net_breakdown(
    db: Database,
) -> None:
    _live_world(db)
    with db.conn:
        db.conn.execute(
            "UPDATE paper_position SET closed_at = ?, status = 'closed'", (iso_decision(1),)
        )

    cells = _pair_row_of(render_html(gather(db, (), NOW)), "AAA").split("<td>")

    assert cells[5] == "flat</td>"
    assert "USD</strong>" in cells[6] and "Funding" in cells[6]
    assert [cells[i].removesuffix("</td>") for i in (7, 8)] == [NOT_APPLICABLE] * 2


def test_dec13_an_open_position_with_a_null_basis_still_renders_no_data(db: Database) -> None:
    _live_world(db)
    with db.conn:
        db.conn.execute(
            "UPDATE position_measurement SET basis = NULL, polymarket_liquidation_distance = NULL,"
            " hyperliquid_liquidation_distance = NULL WHERE minute ="
            " (SELECT max(minute) FROM position_measurement)"
        )

    cells = _pair_row_of(render_html(gather(db, (), NOW)), "AAA").split("<td>")

    assert "Polymarket" in cells[5]
    assert [cells[i].removesuffix("</td>") for i in (7, 8)] == [NO_DATA] * 2
