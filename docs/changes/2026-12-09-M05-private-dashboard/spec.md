# M05 — Private dashboard over an SSH tunnel

Status: Ready for implementation
Approved by: the author, 2026-12-09, «Apruebo» (includes DEC-8 to DEC-11)
Size: medium
Reliability: strict
Implementation effort: medium

## Goal
The author runs `polyquack dashboard` on the VM inside the SSH session that opens a tunnel, and a browser on the author's computer shows ingestion status per source with a no-data warning, E1 per pair for each in-progress live run, and progress toward each run's verdict, read from the database on every page load. Nothing listens outside the VM's loopback interface.

## Evidence and Current Behavior
See `audit.md` (2026-12-09). Summary:
- Entry point: `src/polyquack/cli.py:101` (`main`); read commands open `Database(..., read_only=True)` after an existence check (`cli.py:134-151`).
- Covering tests: none for a dashboard; reusable helpers in `tests/conftest.py` and `tests/evalkit.py`; `render_status` covered by `tests/test_service.py:217,236` and `tests/test_lifecycle.py:290-291`.
- Consumers of altered contracts (grep, see audit): `verdict._position_amounts` → `verdict.py:240`; `status.py` helpers → `cli.py:156` and the two test files; the window mean inside `runner._plan` (`runner.py:416-424`) → `_plan` only.
- The read-only connection keeps SQLite's default thread affinity (`db.py:53-69`); the database is in WAL mode, so readers do not block the ingestion writer.

## Scope
Included:
- A `dashboard` CLI command serving one server-rendered HTML page from the standard library's `http.server`, on 127.0.0.1 only.
- The data of FR-027 to FR-030 with NFR-009 freshness, UX-001 to UX-003.
- Reuse refactors so the dashboard uses the same rules as the existing code: the E1 window mean, the position breakdown, the latest-reading and gap queries of `status.py`.
- README (command, SSH tunnel), `architecture.dsl` wording, `domain.md` glossary for the decided terms.

Excluded:
- The public view and exporter (FR-031 to FR-033).
- Any database write, schema change, new dependency, systemd unit, authentication or TLS.
- Charts, history browsing, auto-refresh, configuration of host or port.
- Changes to ingestion, evaluation decisions or verdict arithmetic.

## Decisions and Assumptions
Approved by the author (shaping and audit, 2026-12-09):
- DEC-1: standard library only (`http.server`, HTML generated on the server); no new dependency.
- DEC-2: on demand: `polyquack dashboard` runs in the foreground in the author's SSH session; no systemd unit; it listens only on 127.0.0.1.
- DEC-3: verdict progress shows every in-progress live run, plus the stored verdicts of finished runs.
- DEC-4: "cumulative spread" of a pair is E1's moving mean of the spread over the run's `window_hours`, computed by the same function the rule uses.
- DEC-5: distance to liquidation of a pair's open position is the smaller of its two legs' latest distances.
- DEC-6: a source is platform × kind (funding, book, price). Book and price warn when their latest minute is more than 15 minutes before now; funding warns when now is more than 15 minutes past the hour after its latest stored funding hour (the ingestion funding deadline).
- DEC-7: an in-progress run's annual net return is `annual_return(net, max_collateral, elapsed_days)`, labeled as an estimate (the verdict comes only from re-evaluation); net is the verdict's breakdown rule (realized amounts plus funding received); open-leg basis is shown separately from the latest `position_measurement`.

Spec decisions (approved with the spec):
- DEC-8: the server is the single-threaded `http.server.HTTPServer`, and each request opens and closes its own read-only `Database` (no shared connection across threads; fresh data per load).
- DEC-9: the port is a module constant, 8765; the tunnel is `ssh -L 8765:127.0.0.1:8765 <vm>`. `shortcut: fixed port, add an option if it ever collides.`
- DEC-10: values that are absent render as "no data" with a distinct mark, never as 0 or blank; every profit figure shows its breakdown inline (funding, fees, slippage, basis, liquidations).
- DEC-11: the page shows "data as of" = the latest stored reading time across sources, and the page's generation time.

Decided by the author after verification pass 1 (2026-12-09):
- DEC-12: a pair's current and cumulative spread are taken at the pair's latest decided hour (the hour E1's rule last decided on), and the page shows that hour next to them, so a stopped evaluator is visible.

Decided by the author after VM QA (2026-12-09):
- DEC-13: a pair without an open position is not "no data": its position shows "flat", and the open-leg basis and distance to liquidation show "—" (not applicable); its net profit shows "—" when the pair has had no position in the run, and its breakdown otherwise. "No data" stays for values that are missing (a missing rate, a NULL basis or distance of an open position).
- DEC-14: a pair's row shows the number of its gap intervals in the last 24 h (and how many are open) instead of listing them; the sources table lists the gap intervals of the last 24 h once per source (platform × kind), merging the same interval across instruments, which also covers FR-028's open gaps.

Assumptions:
- ASM-1: the `polyquack` user's read-only connection while ingestion writes causes no deferred ingestion writes; checked by a test with a concurrent writer and in VM QA. Stop if a write fails.
- ASM-2: a page load over 38 pairs on the ~2 GB database takes well under 5 minutes (NFR-009); measured in VM QA. If it does not, record it (ADR-002 tripwire) rather than adding caching.

## Requirements and Acceptance
| ID | Required Behavior | Acceptance |
|---|---|---|
| R-1 | The server binds only to 127.0.0.1 | AC-1 (plan AC-025, TST-019): the server's bound address is 127.0.0.1; no code path binds another interface |
| R-2 | Per in-progress live run and pair: current spread (latest hour, PM − HL), cumulative spread (DEC-4), paper position (side, notional, opened at), net profit with breakdown (DEC-7, DEC-10), open-leg basis, distance to liquidation (DEC-5), the pair's gaps of the last 24 h | AC-2 (plan AC-026): on a seeded run the 7 values match those computed by the evaluator's functions; a missing rate, NULL basis or no position renders "no data" with its mark, never 0 (TST-020) |
| R-3 | Per source (DEC-6): latest reading time and the open gaps; a warning when the source is stale | AC-3 (plan AC-027): a book/price source 16 min old warns and 14 min old does not; funding with latest hour H warns at H + 1 h + 16 min and not at H + 1 h + 14 min; open gaps are listed and labeled as funding gaps |
| R-4 | Verdict progress per in-progress live run: day x of the variant's `horizon_days`, estimated annual net return (DEC-7) against the variant's `min_annual_return`; finished runs show their stored verdict outcome and annual return | AC-4 (plan AC-028): on a seeded run, day and return match `annual_return` over elapsed days; 28 and 10% come from the preregistration; a finished run shows its `verdict` row |
| R-5 | Freshness: every load reads the database; "data as of" equals the latest stored reading | AC-5 (plan AC-029, TST-021): after a new reading is stored, the next load shows it and "data as of" equals its time |
| R-6 | Shared rules are reused, not copied; existing behavior is unchanged | AC-6: `_plan`, the verdict and `render_status` use the extracted functions; the full existing suite passes unchanged and `render_status` output is identical |
| R-7 | Texts use domain language (UX-003): funding, spread, leg, basis, gap, "no data" | AC-7: the page's labels match `domain.md` terms; no table or column names are shown |

## Contracts and Risk Controls
- Listening address: 127.0.0.1 only (security: private positions; CON-002, ADR-005).
- Read-only: `Database(read_only=True)` (`query_only`); the command refuses a missing database like the other read commands.
- Preserved: verdict arithmetic, decisions, `render_status` text, schema, dependencies.
- Output escaping: every value written to HTML goes through `html.escape`.

## Canonical Design Impact
- Manifest: `docs/spec/manifest.yaml`
- Update: `docs/design/architecture/architecture.dsl` (author → dashboard relation: HTTP inside an SSH tunnel, on demand); `docs/design/domain.md` (cumulative spread, distance to liquidation of a pair, source); `docs/design/ux/flows.mmd` (a short dashboard flow); `README.md`.
- Preserve: ADR-005, PRD, `schema.dbml`, `quality-attributes.md`.
- Operational baseline: unchanged (no new standing service).
- Design increment: none (container and decision exist: `architecture.dsl:17`, ADR-005).

## Quality Obligations
- Tests first with red evidence for R-1 to R-6; manual mutations on: the bind address, the 15-minute boundary (book and funding), "no data" vs 0, the smaller-leg choice, elapsed days vs horizon, reading the threshold from the preregistration.
- A concurrency test: a page render while another connection writes readings (pattern `tests/test_concurrency.py`); no exception, the writer is not blocked.
- Static/build: `uv run mypy --strict src tests`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run pytest`, `gitleaks detect --no-git --source . --redact --no-banner`.
- VM QA (`vm-qa-log.md`): deploy; run the command through the tunnel; screenshots with real data; page load time; no `write failed` or lock lines in the ingestion journal during use.

## Done When
On the VM, `ssh -t -L 8765:127.0.0.1:8765 <vm> sudo -u polyquack env POLYQUACK_DB=/var/lib/polyquack/polyquack.db /opt/polyquack/app/.venv/bin/polyquack dashboard` serves the page at `http://127.0.0.1:8765` on the author's computer, showing variant 2's run with its pairs, sources and day x of 28; `ss -ltnp` on the VM shows the port bound to 127.0.0.1 only; tests and static gates pass.

## Change Surface
- Expected edits: `src/polyquack/cli.py`; new `src/polyquack/dashboard.py`; `src/polyquack/status.py`, `src/polyquack/evaluation/verdict.py`, `src/polyquack/evaluation/runner.py` only for the reuse extractions of R-6; `tests/**`; `README.md`; the docs listed above.
- Do not touch: `pyproject.toml`, `uv.lock`, `storage/schema.sql`, ingestion, verdict arithmetic, `deploy/`.

## Triggered Artifacts
| Artifact | Fired? | Reason |
|---|---|---|
| audit.md | Yes | reliability `strict` |
| plan.md | No | one writer |
| execution.md | Yes | implemented by a subagent and verified by another; VM QA follows |

## Stop Conditions
- Reusing a rule would change its existing results (decisions, verdict, `render_status` text).
- The page needs data the schema does not store, or a database write.
- A dependency, schema change or standing service becomes necessary.
