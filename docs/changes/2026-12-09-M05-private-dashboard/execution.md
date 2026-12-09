# M05 — Private dashboard over an SSH tunnel Execution

## Baseline
| Field | Value |
|---|---|
| Repository | `Polyquack/` |
| Branch | `feat/private-dashboard/josueDev` (from `dev`, no upstream) |
| Planned base | `2f2416a` (`dev`, PR #11 merged) |
| Current start commit | `2f2416a` |
| Working tree before edits | Clean except the untracked change folder |
| Pre-existing relevant changes | None |
| Untracked files before edits | `docs/changes/2026-12-09-M05-private-dashboard/` (`audit.md`, `spec.md`, this file) |
| Baseline gates | `src/` and `tests/` identical to `e585619` (`git diff --stat e585619 HEAD -- src tests` empty), where verification pass 3 of the E1 variant 2 change ran: pytest 320 passed; mypy --strict, ruff check, ruff format --check, gitleaks clean |

## Preflight Verdict
Safe

Reason: spec approved 2026-12-09; branch from `dev`; no overlapping work; the surface named in the audit exists.

## Execution Topology
Sequential (one `implementer` subagent; integration and gates by the main thread)

## Executed Work
| Workstream / Task | REQ IDs | Status | Files Changed | Checks | Evidence |
|---|---|---|---|---|---|
| Single writer (`implementer` subagent) | R-1..R-7 | Completed | new `src/polyquack/dashboard.py`, `tests/test_dashboard.py` (23 tests); `src/polyquack/cli.py`; `src/polyquack/status.py` (data/text split); `src/polyquack/evaluation/runner.py` (`window_spreads`, `mean_spread`; `live_runs`, `load_pairs` public); `src/polyquack/evaluation/verdict.py` (`position_amounts` public; `annual_return(..., days: float)`); `tests/test_pair_selection.py` (one rename); `README.md`; `docs/design/{architecture/architecture.dsl,domain.md,ux/flows.mmd}` | Gates below | Red: `ModuleNotFoundError: No module named 'polyquack.dashboard'` (all 23 at collection; no per-group red run). Refactors green on their own (full suite; `test_service.py`, `test_lifecycle.py` after the status split) |

Manual mutations (writer-run, each reverted): bind `0.0.0.0`; book/price `>`→`>=` and 20-min limit; funding `>`→`>=` and doubled deadline; NULL basis → 0.0; missing spread → 0.0; leg `min`→`max`; return over `horizon_days`; threshold hard-coded 0.10; horizon hard-coded 28; no `html.escape`. All 12 caught by `tests/test_dashboard.py`.

## Integration Gates
| Gate | Owner | Diff Inspected? | Checks | Result |
|---|---|---:|---|---|
| Final | Main thread | Yes (server, per-request read-only DB, bind) | `uv run mypy --strict src tests`; `uv run ruff check src tests`; `uv run ruff format --check src tests`; `uv run pytest`; `gitleaks detect --no-git --source . --redact --no-banner` | Pass: mypy 52 files clean, ruff clean, 52 formatted, 343 passed (320 + 23), no leaks. Main thread removed one unused constant (`_OPEN_POSITION`) in `dashboard.py` before the run |

## Requirement Status
| Requirement | Implementation | Acceptance Evidence | Status |
|---|---|---|---|
| R-1 | `HOST = "127.0.0.1"`, `make_server` | `test_ac1_*`; bind mutation caught | Completed (VM `ss -ltnp` pending) |
| R-2 | `gather`, `_pair_view`, `render_html` | `test_ac2_*` | Completed |
| R-3 | `_sources`, `_is_stale` | `test_ac3_*` (14/15/16-min boundaries) | Completed |
| R-4 | `_run_view`, `_finished_runs` | `test_ac4_*` | Completed |
| R-5 | per-request `render_page` | `test_ac5_*` | Completed |
| R-6 | `window_spreads`/`mean_spread`, `position_amounts`, `latest_readings`/`recent_gaps` | full existing suite unchanged (320) | Completed |
| R-7 | domain labels | `test_ac7_*` if present; reviewer to confirm | To verify |

## Deviations
- `runner._live_runs` and `_load_pairs` made public (`live_runs`, `load_pairs`) for the dashboard; one test reference renamed. Not listed in the spec's R-6 but inside its write set.
- `annual_return`'s third parameter widened from `horizon_days: int` to `days: float` (arithmetic unchanged) so elapsed days type-check.
- Choices where the spec was silent (writer): a run's pairs are those with a decision in it; current and cumulative spread at the pair's latest decision instant; open position = no close time and status `open` or `leg_liquidated`; net sums the pair's positions in the run; one-leg distance shown when only one exists; the run's estimate uses peak collateral over elapsed days ("no data" without positions); a source with no readings is stale; finished runs include re-evaluations.

## Canonical Design Synchronization
- `architecture.dsl`, `domain.md`, `flows.mmd`, `README.md` → updated
- ADR-005, PRD, `schema.dbml`, `quality-attributes.md` → preserved

## Ownership / Contract Conflicts
- None

## Blockers
- None

## Independent Verification Readiness
Ready (repository scope; VM QA follows verification)

## Correction Rounds
### Round 1 — after verification pass 1 (2026-12-09)
- Findings addressed: F-2 resolved by the author as DEC-12 (pair row shows the hour of the latest decision next to the current and cumulative spread); F-1 tests for M2 (funding source time a few seconds before the hour), M6 (closed position not held; parametrized over `closed_at` and status), M8 (day capped at the horizon), M10 (Hyperliquid leg gaps), M11 (`dashboard` passes the configured assets), M12 (pair gap row escaped).
- Files changed: `src/polyquack/dashboard.py` (`PairView.decision_hour_ms`, "Spread hour" column), `tests/test_dashboard.py` (9 new tests, one added assertion; main thread renamed one test from `test_dec12_…funding…` to `test_ac3_…` to match its requirement).
- Red evidence (writer-run): DEC-12 `'2026-10-29T00:00:00.000Z' not in html` and `AttributeError: decision_hour_ms`; each of M2, M6a, M6b, M8, M10, M11, M12 killed by its new test.
- Checks run (main thread): mypy --strict clean (52 files); ruff check clean; ruff format --check clean; pytest 352 passed; gitleaks no leaks.
- New diff range: `git diff 2f2416a` + untracked `src/polyquack/dashboard.py`, `tests/test_dashboard.py` (working tree).
- Preflight delta: spec amended with DEC-12 (author, 2026-12-09).

### Round 2 — after verification pass 2 (2026-12-09)
- Findings addressed: F-1 (a), M2: the funding stale boundary with a source time off the hour.
- Files changed: `tests/test_dashboard.py` only (main thread): `test_ac3_a_funding_reading_slightly_before_the_hour_does_not_warn_early` replaced by `test_ac3_a_funding_reading_off_the_hour_keeps_the_15_minute_boundary`, parametrized over source-time lag −60 s, −3 s, +60 s and checks at H + 1 h + 14 min (not stale) and + 16 min (stale); a superset of the replaced case.
- Mutation (main thread): M2 (`hour_ms = latest_ms`) applied → `1 failed, 5 passed`; file restored and `cmp`-identical to its backup.
- Checks run (main thread): mypy --strict clean (52 files); ruff check clean; ruff format --check clean; gitleaks no leaks; pytest 357 passed (352 − 1 replaced + 6 parametrized).
- New diff range: `git diff 2f2416a` + untracked `src/polyquack/dashboard.py`, `tests/test_dashboard.py` (working tree).
- Preflight delta: `verification.md` saved by the main thread from the pass-2 report.

### Round 3 — after VM QA feedback (2026-12-09)
- Not a verification correction round: the author decided DEC-13 (a pair without an open position shows "flat" and "—", not "no data") and DEC-14 (pair row shows the gap count and open count; the sources table lists each source's gaps of the last 24 h once, merged across instruments) after seeing the live page. Also README: any free local port for the tunnel, and the VM address instead of a hostname.
- Files changed: `src/polyquack/dashboard.py`, `tests/test_dashboard.py`, `README.md` (implementer subagent); `spec.md` (DEC-13, DEC-14, main thread).
- Red evidence (writer-run): 8 new tests failed against the committed `dashboard.py`. Two existing tests were rewritten because DEC-14 changes what they asserted: `test_ac3_only_open_gaps_are_listed_per_source_and_labeled_funding_gaps` → `test_ac3_the_sources_gaps_of_the_last_24_hours_keep_open_ones_identifiable` (sources now list all gaps of 24 h; open ones still labeled), `test_the_pair_gap_row_escapes_its_values` → `test_the_source_gap_row_escapes_its_values` (the gap text moved to the sources table).
- Mutations (writer-run): list instead of count, dedup removed, "flat" ↔ "no data", open count dropped — all caught; file restored byte-identical.
- Checks run (main thread): mypy --strict clean (52 files); ruff check clean; ruff format --check clean; gitleaks no leaks; pytest 364 passed.
- New diff range: `093448d` + working tree.
