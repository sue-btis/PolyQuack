import html
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from polyquack.evaluation.readings import Reader
from polyquack.evaluation.runner import (
    DAY_MS,
    LiveRun,
    Pair,
    live_runs,
    load_pairs,
    mean_spread,
    window_spreads,
)
from polyquack.evaluation.verdict import Amounts, annual_return, max_collateral, position_amounts
from polyquack.ingestion.platforms import HYPERLIQUID, POLYMARKET
from polyquack.ingestion.service import FUNDING_DEADLINE_AFTER_HOUR_MS
from polyquack.status import GapInterval, latest_readings, recent_gaps
from polyquack.storage.db import Database, Target
from polyquack.times import HOUR_MS, MINUTE_MS, floor_to, from_iso, iso

HOST = "127.0.0.1"
# shortcut: fixed port, add an option if it ever collides.
PORT = 8765
STALE_AFTER_MS = 15 * MINUTE_MS
NO_DATA = '<span class="no-data">&#8709; no data</span>'
NOT_APPLICABLE = (
    '<span class="na" role="img" aria-label="not applicable" title="not applicable">&mdash;</span>'
)
FLAT = "flat"

_SOURCE_KIND_OF_GAP = {"funding": "funding", "book_snapshot": "book", "price": "price"}


@dataclass(frozen=True)
class Source:
    platform: str
    kind: str
    latest_ms: int | None
    stale: bool
    gaps: list[GapInterval]


@dataclass(frozen=True)
class PairView:
    symbol: str
    current_spread: float | None
    cumulative_spread: float | None
    decision_hour_ms: int
    side: str | None
    notional: float | None
    opened_at: str | None
    amounts: Amounts | None
    basis: float | None
    liquidation_distance: float | None
    gaps: list[tuple[str, GapInterval]]


@dataclass(frozen=True)
class RunView:
    id: int
    label: str
    day: int
    horizon_days: int
    window_hours: int
    estimated_return: float | None
    min_annual_return: float
    pairs: list[PairView]


@dataclass(frozen=True)
class FinishedRun:
    id: int
    label: str
    mode: str
    status: str
    outcome: str | None
    annual_return: float | None


@dataclass(frozen=True)
class Dashboard:
    now_ms: int
    data_as_of_ms: int | None
    sources: list[Source]
    runs: list[RunView]
    finished: list[FinishedRun]


def gather(db: Database, assets: tuple[str, ...], now_ms: int) -> Dashboard:
    targets = db.targets(assets)
    sources = _sources(db, targets, now_ms)
    pairs = load_pairs(db)
    latest = [s.latest_ms for s in sources if s.latest_ms is not None]
    return Dashboard(
        now_ms,
        max(latest, default=None),
        sources,
        [_run_view(db, run, pairs, now_ms) for run in live_runs(db)],
        _finished_runs(db),
    )


def _is_stale(kind: str, latest_ms: int | None, now_ms: int) -> bool:
    if latest_ms is None:
        return True
    if kind == "funding":
        hour_ms = floor_to(latest_ms + HOUR_MS // 2, HOUR_MS)
        return now_ms > hour_ms + HOUR_MS + FUNDING_DEADLINE_AFTER_HOUR_MS
    return now_ms - latest_ms > STALE_AFTER_MS


def _sources(db: Database, targets: list[Target], now_ms: int) -> list[Source]:
    sources: list[Source] = []
    for platform in dict.fromkeys(t.platform for t in targets):
        latest: dict[str, list[int]] = {"funding": [], "book": [], "price": []}
        gaps: dict[str, dict[tuple[str, str, str, str | None, str], GapInterval]] = {
            "funding": {},
            "book": {},
            "price": {},
        }
        for target in (t for t in targets if t.platform == platform):
            readings = latest_readings(db, target.instrument_id)
            for kind, row in (
                ("funding", readings.funding),
                ("book", readings.book),
                ("price", readings.price),
            ):
                if row is not None:
                    latest[kind].append(from_iso(row[0]))
            for gap in recent_gaps(db, target.instrument_id, now_ms):
                key = (gap.kind, gap.starts_at, gap.ends_at, gap.cause, gap.status)
                gaps[_SOURCE_KIND_OF_GAP[gap.kind]].setdefault(key, gap)
        for kind, moments in latest.items():
            latest_ms = max(moments, default=None)
            sources.append(
                Source(
                    platform,
                    kind,
                    latest_ms,
                    _is_stale(kind, latest_ms, now_ms),
                    sorted(gaps[kind].values(), key=lambda g: g.starts_at),
                )
            )
    return sources


def _run_view(db: Database, run: LiveRun, pairs: dict[int, Pair], now_ms: int) -> RunView:
    decided = db.conn.execute(
        "SELECT pair_id, max(hour) FROM decision WHERE run_id = ? GROUP BY pair_id", (run.id,)
    ).fetchall()
    total = Amounts()
    commitments: list[tuple[int, int | None, float]] = []
    views: list[PairView] = []
    for pair_id, last_hour in sorted(decided, key=lambda row: pairs[row[0]].symbol):
        view, amounts, pair_commitments = _pair_view(db, run, pairs[pair_id], last_hour, now_ms)
        views.append(view)
        total.add(amounts)
        commitments += pair_commitments
    elapsed_days = (now_ms - run.starts_ms) / DAY_MS
    collateral = max_collateral(commitments)
    estimated = (
        annual_return(total.net(), collateral, elapsed_days)
        if commitments and collateral > 0 and elapsed_days > 0
        else None
    )
    day = min(run.rule.horizon_days, int(max(elapsed_days, 0)) + 1)
    return RunView(
        run.id,
        _variant_label(db, run.id),
        day,
        run.rule.horizon_days,
        run.rule.window_hours,
        estimated,
        run.rule.min_annual_return,
        views,
    )


def _variant_label(db: Database, run_id: int) -> str:
    method, number = db.conn.execute(
        "SELECT m.name, v.number FROM run r JOIN variant v ON v.id = r.variant_id"
        " JOIN method m ON m.id = v.method_id WHERE r.id = ?",
        (run_id,),
    ).fetchone()
    return f"{method} variant {number}"


def _pair_view(
    db: Database, run: LiveRun, pair: Pair, last_decision: str, now_ms: int
) -> tuple[PairView, Amounts, list[tuple[int, int | None, float]]]:
    cutoff_ms = from_iso(last_decision)
    hour_ms = cutoff_ms - run.rule.decision_minute * MINUTE_MS
    spreads = window_spreads(Reader(db.conn, cutoff_ms), run.rule, pair, hour_ms)
    positions = db.conn.execute(
        "SELECT id, polymarket_side, notional_per_leg, leverage, opened_at, closed_at, status"
        " FROM paper_position WHERE run_id = ? AND pair_id = ? ORDER BY opened_at, id",
        (run.id, pair.id),
    ).fetchall()
    reader = Reader(db.conn, now_ms)
    amounts = Amounts()
    commitments: list[tuple[int, int | None, float]] = []
    for position_id, side, notional, leverage, opened_at, closed_at, _ in positions:
        amounts.add(position_amounts(db, reader, run, pair, position_id, side))
        closed_ms = None if closed_at is None else from_iso(closed_at)
        commitments.append((from_iso(opened_at), closed_ms, 2 * notional / leverage))
    held = [p for p in positions if p[5] is None and p[6] in ("open", "leg_liquidated")]
    basis, distance = _latest_measurement(db, held[-1][0]) if held else (None, None)
    view = PairView(
        pair.symbol,
        spreads.get(hour_ms),
        mean_spread(spreads) if spreads else None,
        hour_ms,
        held[-1][1] if held else None,
        held[-1][2] if held else None,
        held[-1][4] if held else None,
        amounts if positions else None,
        basis,
        distance,
        _pair_gaps(db, pair, now_ms),
    )
    return view, amounts, commitments


def _latest_measurement(db: Database, position_id: int) -> tuple[float | None, float | None]:
    row = db.conn.execute(
        "SELECT basis, polymarket_liquidation_distance, hyperliquid_liquidation_distance"
        " FROM position_measurement WHERE position_id = ? ORDER BY minute DESC LIMIT 1",
        (position_id,),
    ).fetchone()
    if row is None:
        return None, None
    distances = [d for d in row[1:] if d is not None]
    return row[0], min(distances, default=None)


def _pair_gaps(db: Database, pair: Pair, now_ms: int) -> list[tuple[str, GapInterval]]:
    legs = (
        (POLYMARKET, pair.polymarket_instrument_id),
        (HYPERLIQUID, pair.hyperliquid_instrument_id),
    )
    return [(name, gap) for name, leg in legs for gap in recent_gaps(db, leg, now_ms)]


def _finished_runs(db: Database) -> list[FinishedRun]:
    rows = db.conn.execute(
        "SELECT r.id, m.name, v.number, r.mode, r.status, d.outcome, d.annual_return_on_collateral"
        " FROM run r JOIN variant v ON v.id = r.variant_id JOIN method m ON m.id = v.method_id"
        " LEFT JOIN verdict d ON d.run_id = r.id WHERE r.status != 'in_progress' ORDER BY r.id"
    ).fetchall()
    return [FinishedRun(r[0], f"{r[1]} variant {r[2]}", *r[3:]) for r in rows]


def _text(value: object) -> str:
    return html.escape(str(value))


def _show(value: float | None, render: Callable[[float], str]) -> str:
    return NO_DATA if value is None else _text(render(value))


def _rate(value: float) -> str:
    return f"{value:.4%}"


def _percent(value: float) -> str:
    return f"{value:.2%}"


def _usd(value: float) -> str:
    return f"{value:.2f}"


def _moment(ms: int | None) -> str:
    return NO_DATA if ms is None else _text(iso(ms))


def render_html(dashboard: Dashboard) -> str:
    runs = "".join(_run_section(run) for run in dashboard.runs) or "<p>No run in progress.</p>"
    finished = "".join(_finished_row(run) for run in dashboard.finished)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Polyquack</title>
<style>
body{{font-family:sans-serif;margin:1.5rem}} table{{border-collapse:collapse;margin-bottom:1rem}}
td,th{{border:1px solid #bbb;padding:.3rem .6rem;text-align:left;vertical-align:top}}
.no-data{{color:#777;font-style:italic}} .na{{color:#555}} .warn{{color:#b00;font-weight:bold}}
</style></head><body>
<h1>Polyquack</h1>
<p>Data as of {_moment(dashboard.data_as_of_ms)} &middot;
page generated {_text(iso(dashboard.now_ms))}</p>
<h2>Sources</h2>
<table><tr><th>Platform</th><th>Source</th><th>Latest reading</th><th>State</th>
<th>Gaps in the last 24 h</th></tr>
{"".join(_source_row(s) for s in dashboard.sources)}</table>
{runs}
<h2>Finished runs</h2>
<table><tr><th>Run</th><th>Kind</th><th>State</th><th>Verdict</th>
<th>Annual return on collateral</th></tr>
{finished}</table>
</body></html>
"""


def _source_row(source: Source) -> str:
    state = '<span class="warn">No recent data</span>' if source.stale else "Up to date"
    gaps = "".join(
        f"<div>{_text(g.status)} {_text(_SOURCE_KIND_OF_GAP[g.kind])} gap {_text(g.starts_at)} to"
        f" {_text(g.ends_at)}, cause {_text(g.cause)}</div>"
        for g in source.gaps
    )
    return (
        f"<tr><td>{_text(source.platform)}</td><td>{_text(source.kind)}</td>"
        f"<td>{_moment(source.latest_ms)}</td><td>{state}</td><td>{gaps or 'none'}</td></tr>\n"
    )


def _run_section(run: RunView) -> str:
    rows = "".join(_pair_row(pair) for pair in run.pairs)
    return f"""<h2>Run {_text(run.id)}: {_text(run.label)}</h2>
<p>Day {run.day} of {run.horizon_days} &middot; estimated annual net return
{_show(run.estimated_return, _percent)} (an estimate over the days elapsed; the verdict comes from
re-evaluation) against the {_text(_percent(run.min_annual_return))} the variant requires</p>
<table><tr><th>Pair</th><th>Current spread (Polymarket minus Hyperliquid, per hour)</th>
<th>Cumulative spread (mean of {run.window_hours} h)</th><th>Spread hour</th><th>Position</th>
<th>Net profit</th><th>Basis of open legs</th><th>Distance to liquidation</th>
<th>Gaps in the last 24 h</th></tr>
{rows}</table>
"""


def _pair_row(pair: PairView) -> str:
    if pair.side is None or pair.notional is None:
        position, basis, distance = FLAT, NOT_APPLICABLE, NOT_APPLICABLE
    else:
        position = (
            f"{_text(pair.side)} Polymarket, {_text(_usd(pair.notional))} per leg,"
            f" opened {_text(pair.opened_at)}"
        )
        basis = _show(pair.basis, _usd)
        distance = _show(pair.liquidation_distance, _percent)
    open_gaps = sum(gap.status == "open" for _, gap in pair.gaps)
    gaps = f"{len(pair.gaps)} ({open_gaps} open)" if open_gaps else str(len(pair.gaps))
    return (
        f"<tr><td>{_text(pair.symbol)}</td><td>{_show(pair.current_spread, _rate)}</td>"
        f"<td>{_show(pair.cumulative_spread, _rate)}</td><td>{_moment(pair.decision_hour_ms)}</td>"
        f"<td>{position}</td>"
        f"<td>{_net(pair.amounts)}</td><td>{basis}</td><td>{distance}</td>"
        f"<td>{gaps if pair.gaps else 'none'}</td></tr>\n"
    )


def _net(amounts: Amounts | None) -> str:
    if amounts is None:
        return NOT_APPLICABLE
    return (
        f"<strong>{_text(_usd(amounts.net()))} USD</strong><br>"
        f"Funding {_text(_usd(amounts.funding))}, fees -{_text(_usd(amounts.fees))},"
        f" slippage -{_text(_usd(amounts.slippage))}, basis {_text(_usd(amounts.basis))},"
        f" liquidations -{_text(_usd(amounts.liquidations))}"
    )


def _finished_row(run: FinishedRun) -> str:
    verdict = "no verdict" if run.outcome is None else run.outcome
    return (
        f"<tr><td>{_text(run.id)} {_text(run.label)}</td><td>{_text(run.mode)}</td>"
        f"<td>{_text(run.status)}</td><td>{_text(verdict)}</td>"
        f"<td>{_show(run.annual_return, _percent)}</td></tr>\n"
    )


def render_page(db_path: Path | str, assets: tuple[str, ...], now_ms: int) -> str:
    db = Database(db_path, read_only=True)
    try:
        return render_html(gather(db, assets, now_ms))
    finally:
        db.close()


def make_server(
    db_path: Path | str, assets: tuple[str, ...], clock: Callable[[], int], port: int = PORT
) -> HTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if urlsplit(self.path).path != "/":
                self.send_error(404)
                return
            body = render_page(db_path, assets, clock()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return HTTPServer((HOST, port), Handler)


def serve(db_path: Path | str, assets: tuple[str, ...]) -> None:
    server = make_server(db_path, assets, lambda: int(time.time() * 1000))
    print(f"Dashboard at http://{HOST}:{PORT} (Ctrl-C to stop)", file=sys.stderr)
    try:
        server.serve_forever()
    finally:
        server.server_close()
