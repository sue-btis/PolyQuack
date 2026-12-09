import html
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from polyquack import cli
from polyquack.evaluation.preregistration import preregister
from polyquack.ingestion.platforms import HYPERLIQUID, POLYMARKET
from polyquack.publishing import (
    METHODOLOGY,
    export_site,
    render_text,
    save_study,
    set_visibility,
)
from polyquack.storage.db import Database
from polyquack.times import HOUR_MS, MINUTE_MS, iso

from .evalkit import (
    H0,
    decision_at,
    fund,
    fund_spread,
    prereg_text,
    run_hours,
    seed_books,
    seed_prices,
    seed_world,
    set_margin,
    standard_books,
)

NOW = H0 + 10 * MINUTE_MS
REGISTERED_AT = H0 - 30 * MINUTE_MS

MARKER_METHOD = "ZQX-MARKER-METHOD"
MARKER_ENTRY = 0.0003217
MARKER_EXIT = 0.000089
MARKER_SPREAD = 0.000713
MARKER_RETURN = 0.123456789
MARKER_BREAKDOWN = "ZQX-BREAKDOWN"
MARKER_REASON = "ZQX-REASON"
MARKER_PRIVATE_STUDY = "ZQX-PRIVATE-STUDY"
METHOD_MARKERS = (
    MARKER_METHOD,
    repr(MARKER_ENTRY),
    repr(MARKER_EXIT),
    repr(MARKER_SPREAD),
    repr(MARKER_RETURN),
    MARKER_BREAKDOWN,
    MARKER_REASON,
)

# The tables the exporter may read: the ingestion tables, the public studies and SQLite's catalog.
READABLE_TABLES = {
    "platform",
    "asset",
    "instrument",
    "instrument_status",
    "pair",
    "funding_reading",
    "book_snapshot",
    "price_reading",
    "gap",
    "study",
    "sqlite_master",
    "sqlite_schema",
}


@pytest.fixture
def cli_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "cli.db"
    monkeypatch.setenv("POLYQUACK_DB", str(path))
    monkeypatch.delenv("POLYQUACK_ASSETS", raising=False)
    return path


def _study_file(tmp_path: Path, text: str, name: str = "study.md") -> str:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def _rows(db: Database, sql: str) -> list[tuple[Any, ...]]:
    return db.conn.execute(sql).fetchall()


def _add_study(db_path: Path, tmp_path: Path, title: str, content: str = "body") -> None:
    name = f"study-{len(list(tmp_path.glob('*.md')))}.md"
    assert cli.main(["study", _study_file(tmp_path, f"# {title}\n{content}\n", name)]) == 0
    assert db_path.exists()


def _export(db_path: Path, directory: Path, now_ms: int = NOW) -> str:
    db = Database(db_path, read_only=True)
    try:
        export_site(db, (), directory, now_ms)
    finally:
        db.close()
    return (directory / "index.html").read_text(encoding="utf-8")


def _ingested_world(db: Database) -> None:
    pm, _ = seed_world(db)
    fund(db, pm, H0, 0.0001)
    seed_books(db, pm, [H0 + 8 * MINUTE_MS])
    seed_prices(db, pm, H0 + 8 * MINUTE_MS, 1, 100.0)


def _marked_world(db: Database) -> None:
    pm, hl = seed_world(db)
    text = prereg_text(
        method=MARKER_METHOD,
        rules={"window_hours": 3, "entry": MARKER_ENTRY, "exit": MARKER_EXIT},
    )
    preregister(db, text, REGISTERED_AT)
    for instrument in (pm, hl):
        seed_prices(db, instrument, H0 - HOUR_MS, 10 * 60, 100.0)
    set_margin(db, pm, H0 - 24 * HOUR_MS, 0.05)
    set_margin(db, hl, H0 - 24 * HOUR_MS, 0.02)
    for hour in range(3):
        fund_spread(db, pm, hl, H0 + hour * HOUR_MS, MARKER_SPREAD)
        standard_books(db, pm, hl, decision_at(hour))
    run_hours(db, 0, 1, 2)
    with db.conn:
        db.conn.execute(
            "INSERT INTO run (variant_id, mode, starts_at, ends_at, status)"
            " VALUES (1, 'reevaluation', ?, ?, 'complete')",
            (iso(H0), iso(H0 + HOUR_MS)),
        )
        db.conn.execute(
            "INSERT INTO verdict VALUES (2, ?, 'continue', 1000, ?, ?, 1, ?)",
            (iso(H0), MARKER_RETURN, f'{{"marker": "{MARKER_BREAKDOWN}"}}', MARKER_REASON),
        )


def test_ac1_a_new_study_and_a_new_method_are_born_private(cli_db: Path, tmp_path: Path) -> None:
    db = Database(cli_db)
    preregister(db, prereg_text(), REGISTERED_AT)
    _add_study(cli_db, tmp_path, "First")

    assert _rows(db, "SELECT visibility FROM method") == [("private",)]
    assert _rows(db, "SELECT visibility FROM study") == [("private",)]


def test_ac1_visibility_changes_exactly_the_named_row(cli_db: Path, tmp_path: Path) -> None:
    db = Database(cli_db)
    for name in ("M1", "M2"):
        preregister(db, prereg_text(method=name), REGISTERED_AT)
    for title in ("S1", "S2"):
        _add_study(cli_db, tmp_path, title)

    assert cli.main(["visibility", "study", "S2", "public"]) == 0
    assert _rows(db, "SELECT title, visibility FROM study ORDER BY title") == [
        ("S1", "private"),
        ("S2", "public"),
    ]
    assert _rows(db, "SELECT visibility FROM method") == [("private",), ("private",)]

    assert cli.main(["visibility", "method", "M2", "public"]) == 0
    assert _rows(db, "SELECT name, visibility FROM method ORDER BY name") == [
        ("M1", "private"),
        ("M2", "public"),
    ]
    assert _rows(db, "SELECT visibility FROM study ORDER BY title") == [("private",), ("public",)]

    assert cli.main(["visibility", "method", "M2", "private"]) == 0
    assert _rows(db, "SELECT visibility FROM method") == [("private",), ("private",)]


@pytest.mark.parametrize("kind", ["method", "study"])
def test_ac1_an_unknown_name_exits_1_and_changes_nothing(
    cli_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    db = Database(cli_db)
    preregister(db, prereg_text(method="M1"), REGISTERED_AT)
    _add_study(cli_db, tmp_path, "S1")
    before = (
        _rows(db, "SELECT * FROM method"),
        _rows(db, "SELECT * FROM study"),
    )

    assert cli.main(["visibility", kind, "Nope", "public"]) == 1

    assert "Nope" in capsys.readouterr().err
    assert (_rows(db, "SELECT * FROM method"), _rows(db, "SELECT * FROM study")) == before


def test_ac2_adding_a_file_creates_a_private_study_with_its_title_and_content(
    cli_db: Path, tmp_path: Path
) -> None:
    file = _study_file(tmp_path, "# A study\n\nFirst paragraph.\n\nSecond one.\n")

    assert cli.main(["study", file]) == 0

    assert _rows(Database(cli_db), "SELECT title, content, visibility FROM study") == [
        ("A study", "First paragraph.\n\nSecond one.", "private")
    ]


def test_ac2_adding_the_same_title_replaces_content_and_time_and_keeps_visibility(
    db: Database,
) -> None:
    save_study(db, "T", "old", 1_000)
    assert set_visibility(db, "study", "T", "public")

    save_study(db, "T", "new", 2_000)

    assert _rows(db, "SELECT title, content, visibility, updated_at FROM study") == [
        ("T", "new", "public", iso(2_000))
    ]


@pytest.mark.parametrize("text", ["no title\nbody\n", "## deeper\nbody\n", "#nospace\nbody\n", ""])
def test_ac2_a_file_without_a_title_line_is_rejected_with_exit_1(
    cli_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    Database(cli_db)

    assert cli.main(["study", _study_file(tmp_path, text)]) == 1

    assert "Cannot add study" in capsys.readouterr().err
    assert _rows(Database(cli_db), "SELECT count(*) FROM study") == [(0,)]


def test_ac2_a_missing_file_is_rejected_with_exit_1(
    cli_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["study", str(tmp_path / "missing.md")]) == 1
    assert "Cannot add study" in capsys.readouterr().err


def test_ac3_the_page_has_the_methodology_the_status_and_only_the_public_studies(
    cli_db: Path, tmp_path: Path
) -> None:
    db = Database(cli_db)
    _ingested_world(db)
    _add_study(cli_db, tmp_path, "Public study", "Public body")
    _add_study(cli_db, tmp_path, "Hidden study", "Hidden body")
    assert cli.main(["visibility", "study", "Public study", "public"]) == 0

    page = _export(cli_db, tmp_path / "site")

    headings = re.findall(r"^#{1,2} (.+)$", METHODOLOGY.read_text(encoding="utf-8"), re.MULTILINE)
    assert headings
    for heading in headings:
        assert re.search(rf"<h\d>{re.escape(html.escape(heading))}</h\d>", page)
    funding = f"<td>{POLYMARKET}</td><td>funding</td><td>{iso(H0 + 51)}</td><td>Up to date</td>"
    book = f"<td>{POLYMARKET}</td><td>book</td><td>{iso(H0 + 8 * MINUTE_MS)}</td>"
    never = f"<td>{HYPERLIQUID}</td><td>funding</td><td>no data</td><td>No recent data</td>"
    assert funding in page and book in page and never in page
    assert page.count("<tr><td>") == 6
    assert f"Data as of {iso(H0 + 8 * MINUTE_MS)}" in page
    assert f"generated {iso(NOW)}" in page
    assert "Public study" in page and "Public body" in page
    assert "Hidden study" not in page and "Hidden body" not in page


def test_ac3_the_gaps_of_the_last_24_hours_are_listed_without_instruments(
    cli_db: Path, tmp_path: Path
) -> None:
    db = Database(cli_db)
    pm, _ = seed_world(db)
    db.insert_gap(POLYMARKET, pm, "price", NOW - 3 * HOUR_MS, NOW - 2 * HOUR_MS, "outage", "final")
    db.insert_gap(POLYMARKET, pm, "price", NOW - 2 * HOUR_MS, NOW - HOUR_MS, "outage", "final")
    db.insert_gap(POLYMARKET, pm, "price", NOW - 26 * HOUR_MS, NOW - 25 * HOUR_MS, "old", "final")

    page = _export(cli_db, tmp_path / "site")

    merged = f"final price gap {iso(NOW - 3 * HOUR_MS)} to {iso(NOW - HOUR_MS)}, cause outage"
    assert merged in page and page.count("cause outage") == 1
    assert "cause old" not in page
    assert "AAA" not in page


def test_ac3_a_database_without_a_study_table_exports_with_no_studies(
    cli_db: Path, tmp_path: Path
) -> None:
    db = Database(cli_db)
    _ingested_world(db)
    db.conn.execute("DROP TABLE study")
    db.close()

    page = _export(cli_db, tmp_path / "site")

    assert "Up to date" in page and "No public studies yet" in page


def test_ac3_the_export_command_creates_the_directory_and_writes_only_index_html(
    cli_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ingested_world(Database(cli_db))
    target = tmp_path / "nested" / "site"

    assert cli.main(["export", str(target)]) == 0

    assert [p.name for p in target.iterdir()] == ["index.html"]
    assert "index.html" in capsys.readouterr().out


def test_the_export_command_opens_the_database_read_only(cli_db: Path, tmp_path: Path) -> None:
    # A writable open applies schema.sql, which would recreate the dropped table.
    db = Database(cli_db)
    _ingested_world(db)
    db.conn.execute("DROP TABLE study")
    db.close()

    assert cli.main(["export", str(tmp_path / "site")]) == 0

    db = Database(cli_db, read_only=True)
    tables = _rows(db, "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'study'")
    db.close()
    assert tables == []


def test_ac3_the_export_command_needs_a_database_and_a_directory(
    cli_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["export", str(tmp_path / "site")]) == 1
    assert "No database" in capsys.readouterr().err
    assert not (tmp_path / "site").exists()
    with pytest.raises(SystemExit):
        cli.main(["export"])


@pytest.mark.parametrize("public_method", [False, True])
def test_ac4_tst022_nothing_from_a_method_reaches_any_exported_file(
    cli_db: Path, tmp_path: Path, public_method: bool
) -> None:
    db = Database(cli_db)
    _marked_world(db)
    assert _rows(db, "SELECT count(*) FROM decision")[0][0] > 0
    assert _rows(db, "SELECT count(*) FROM paper_position")[0][0] > 0
    assert _rows(db, "SELECT count(*) FROM paper_trade")[0][0] > 0
    dump = "\n".join(db.conn.iterdump())
    for marker in METHOD_MARKERS:
        assert marker in dump
    _add_study(cli_db, tmp_path, MARKER_PRIVATE_STUDY, f"{MARKER_PRIVATE_STUDY} body")
    _add_study(cli_db, tmp_path, "Shown", "shown body")
    assert cli.main(["visibility", "study", "Shown", "public"]) == 0
    if public_method:
        assert cli.main(["visibility", "method", MARKER_METHOD, "public"]) == 0

    target = tmp_path / "site"
    _export(cli_db, target, decision_at(2) + MINUTE_MS)

    files = [p for p in target.rglob("*") if p.is_file()]
    assert [p.name for p in files] == ["index.html"]
    exported = files[0].read_bytes().decode("utf-8")
    assert "shown body" in exported
    for marker in (*METHOD_MARKERS, MARKER_PRIVATE_STUDY):
        assert marker not in exported
    assert "AAA" not in exported


def test_ac5_importing_the_exporter_loads_no_evaluation_or_dashboard_module() -> None:
    code = (
        "import sys, polyquack.publishing;"
        "print([m for m in sys.modules if m.startswith(('polyquack.evaluation',"
        " 'polyquack.dashboard'))])"
    )

    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    assert result.stdout.strip() == "[]"


def test_ac5_the_export_reads_only_ingestion_tables_and_studies(
    cli_db: Path, tmp_path: Path
) -> None:
    db = Database(cli_db)
    _marked_world(db)
    pm = db.targets()[0].instrument_id
    db.insert_gap(POLYMARKET, pm, "price", NOW - HOUR_MS, NOW, "outage", "final")
    _add_study(cli_db, tmp_path, "Shown")
    assert cli.main(["visibility", "study", "Shown", "public"]) == 0
    db.close()

    read: set[str] = set()

    def authorizer(action: int, table: str | None, *_: Any) -> int:
        if action == sqlite3.SQLITE_READ and table:
            read.add(table)
        return sqlite3.SQLITE_OK

    reader = Database(cli_db, read_only=True)
    reader.conn.set_authorizer(authorizer)
    export_site(reader, (), tmp_path / "site", NOW)

    assert {"funding_reading", "book_snapshot", "price_reading", "gap", "study"} <= read
    assert read <= READABLE_TABLES


def test_ac6_hostile_text_is_escaped_in_titles_content_and_gap_causes(
    cli_db: Path, tmp_path: Path
) -> None:
    hostile = "<script>alert(\"x\")</script> & 'q'"
    db = Database(cli_db)
    pm, _ = seed_world(db)
    db.insert_gap(POLYMARKET, pm, "price", NOW - HOUR_MS, NOW, hostile, "final")
    _add_study(cli_db, tmp_path, hostile, f"## {hostile}\n\n{hostile}\n\n<h1>raw</h1>")
    assert cli.main(["visibility", "study", hostile, "public"]) == 0

    page = _export(cli_db, tmp_path / "site")

    escaped = html.escape(hostile)
    assert page.count(escaped) >= 4
    assert "<script" not in page and "<h1>raw" not in page and "&lt;h1&gt;raw" in page


def test_ac6_the_renderer_makes_headings_and_paragraphs_and_nothing_else() -> None:
    rendered = render_text("# Top\n\nOne line\ncontinues.\n\n## Sub\nglued <b>\n\n<div>x</div>", 2)

    assert rendered == (
        "<h2>Top</h2>\n<p>One line continues.</p>\n<h3>Sub</h3>\n"
        "<p>glued &lt;b&gt;</p>\n<p>&lt;div&gt;x&lt;/div&gt;</p>"
    )


def test_dec6_the_methodology_states_no_parameter_value_of_any_variant() -> None:
    text = METHODOLOGY.read_text(encoding="utf-8")

    for forbidden in ("0.00002", "0.000005", "2e-05", "5e-06", "top_k", "lookback", "hour_utc"):
        assert forbidden not in text
    assert not re.search(r"\b(24|7|5)[- ](hour|day|pair)", text)


def test_the_export_command_exits_1_when_the_directory_cannot_be_written(
    cli_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ingested_world(Database(cli_db))
    blocker = tmp_path / "a-file"
    blocker.write_text("not a directory", encoding="utf-8")

    assert cli.main(["export", str(blocker)]) == 1

    assert "Cannot export" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["export", "status", "study"])
def test_extra_arguments_are_rejected_outside_visibility(
    cli_db: Path, tmp_path: Path, command: str
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main([command, str(tmp_path / "x"), "extra"])

    assert exit_info.value.code == 2


@pytest.mark.parametrize(
    "arguments",
    [
        ["study", "T", "publik"],
        ["variant", "T", "public"],
        ["study", "T"],
        ["study", "T", "public", "again"],
    ],
)
def test_ac1_malformed_visibility_arguments_are_a_usage_error_and_change_nothing(
    cli_db: Path, tmp_path: Path, arguments: list[str]
) -> None:
    _add_study(cli_db, tmp_path, "T")

    with pytest.raises(SystemExit) as exit_info:
        cli.main(["visibility", *arguments])

    assert exit_info.value.code == 2
    db = Database(cli_db, read_only=True)
    assert _rows(db, "SELECT visibility FROM study") == [("private",)]
    db.close()


def test_ac1_an_invalid_visibility_value_raises_and_changes_nothing(
    cli_db: Path, tmp_path: Path
) -> None:
    _add_study(cli_db, tmp_path, "T")
    db = Database(cli_db)

    with pytest.raises(ValueError, match="visibility must be one of"):
        set_visibility(db, "study", "T", "publik")

    assert _rows(db, "SELECT visibility FROM study") == [("private",)]
    db.close()
