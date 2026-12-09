# M05 — Private dashboard over an SSH tunnel Verification

Verdict: Pass
Acceptance: Pending — author acceptance of the change; VM QA (vm-qa-log.md: deploy and browse, `ss -ltnp`, load time and journal)
Verified by: reviewer subagent (medium)
Open limitations: None

Size: medium
Reliability: strict

## Pass History
- Pass 1 (2026-12-09): Fail — F-1 open (defect, six surviving mutants), F-2 open (decision).
- Pass 2 (2026-12-09): Fail — F-2 fixed in Round 1 (DEC-12); F-1 narrowed to M2, still open.
- Pass 3 (2026-12-09): Pass — F-1 fixed in Round 2 (M2 and M2f killed); all gates green.

## Baseline
| Field | Value |
|---|---|
| Repository | `Polyquack/` (branch `feat/private-dashboard/josueDev`) |
| Declared base | `2f2416a` |
| Verified head / working tree | HEAD `2f2416a`; uncommitted working tree |
| Untracked before edits | `docs/changes/2026-12-09-M05-private-dashboard/` (audit.md, spec.md, execution.md); `groma/` excluded locally, not part of the change |
| Diff range | `git diff 2f2416a` (README.md, architecture.dsl, domain.md, flows.mmd, cli.py, runner.py, verdict.py, status.py, tests/test_pair_selection.py) + untracked `src/polyquack/dashboard.py`, `tests/test_dashboard.py`. Round 1 delta: `dashboard.py`, `test_dashboard.py`. Round 2 delta: `tests/test_dashboard.py` only |
| Verification date | 2026-12-09 |

## Deviations
- `runner._live_runs`/`_load_pairs` made public (`live_runs`, `load_pairs`); one test reference renamed (`tests/test_pair_selection.py:407`). Inside the write set; behavior unchanged. Consistent.
- `annual_return` third parameter `horizon_days: int` → `days: float`; arithmetic identical (`verdict.py:23-24`); no keyword callers. Consistent.
- Implementer's choices where the spec was silent (judged in pass 1, unchanged by Round 1): the run's pairs are the pairs with a decision in the run; open position = `closed_at IS NULL` and status `open`/`leg_liquidated`; net = sum of `position_amounts` (estimate, without the verdict's exclusions or per-pair rounding); distance from one leg when only one exists; estimate = peak collateral over elapsed days; a source with no readings is stale; finished runs include re-evaluations. All consistent with the spec.
- Spread hour (DEC-12): `PairView.decision_hour_ms` is the decided hour (`cutoff_ms - decision_minute`, `dashboard.py:186,206`), the same hour `window_spreads` ends at, rendered as ISO in a "Spread hour" column (`dashboard.py:317,338`). Consistent with DEC-12.
- The reviewer subagent has no write tool; the main thread saves this file from its report verbatim.

## Correction Rounds
Recorded in execution.md (Rounds 1 and 2). Rounds used: 2 of 3.

## Findings
| ID | Type | Finding | Evidence | Status |
|---|---|---|---|---|
| F-1 | defect | Missing behavior assertion on required branches. Round 1 killed M6 (closed_at and status variants), M8, M10, M11, M12. The last open part was (a), funding hour rounding (`dashboard.py:109`): removing the rounding (M2) survived because no test checked a funding source time off the hour (ingestion accepts ±1 min, `ingestion/platforms.py:28,117`) at the AC-3 15-minute boundary (`spec.md:60`). Round 2 added that boundary test. Bug class: boundary assertion missing for an off-hour source time. | Pass 3 scratch-copy mutation (copy refreshed from the working tree, `diff -r` identical): M2 (`latest_ms`) KILLED by `[16-True-60000]`; M2f (`floor_to(latest_ms, HOUR_MS)`) KILLED by `[14-False--60000]`, `[14-False--3000]`. The replaced test (lag −3 s at 10 min) is a strict superset case of the new one (lag −3 s at 14 min) | Fixed (Round 2) |
| F-2 | decision | Undecided user-visible behavior: the current and cumulative spread are taken at the latest decision hour, and the page does not show which hour. | Author decided DEC-12 (`spec.md:49`): keep the decided hour and show it. Implemented as the "Spread hour" column (`dashboard.py:50,206,317,338`); test `test_dec12_the_pair_row_shows_the_hour_of_its_latest_decision` (`tests/test_dashboard.py:364-370`); mutants M21/M22/M23 killed | Fixed (Round 1) |

## Requirement Compliance
| Requirement / AC | Implementation Evidence | Independent Check | Result |
|---|---|---|---|
| R-1 / AC-1 | `HOST = "127.0.0.1"` (`dashboard.py:27`); only bind `HTTPServer((HOST, port), Handler)` (`dashboard.py:388`); non-`/` paths 404 (`dashboard.py:378-380`) | `test_ac1_*` pass (pass 1: M13, M20 killed; code untouched by Round 1). VM `ss -ltnp` not run | Pass (repo scope) |
| R-2 / AC-2 + DEC-12 | `_pair_view`, `_latest_measurement`, `_pair_gaps`, `_net`; spread hour `dashboard.py:186,206,338` | Hyperliquid leg gaps now asserted (M10 killed); closed position not held but counted in net (M6a/b/c killed); spread hour correct and shown (M21/M22/M23 killed); escaped through `_moment` → `html.escape` | Pass |
| R-3 / AC-3 | `_is_stale`, `_sources` (`dashboard.py:105-138`) | Book/price and funding 14/15/16-min boundaries pass; pair gap row escaping asserted (M12, M12b killed); funding source time off the hour (−60 s, −3 s, +60 s) at 14/16 min asserted, M2 and M2f killed | Pass |
| R-4 / AC-4 | `_run_view` (`dashboard.py:141-170`), `_finished_runs` | Day capped at the horizon now asserted (`test_ac4_the_day_never_exceeds_the_horizon`, M8 killed); pass-1 kills unchanged | Pass |
| R-5 / AC-5 | `render_page` opens a read-only `Database` per request (`dashboard.py:365-370`); data as of = max latest reading (`dashboard.py:95-98`) | `test_ac1_ac5_*` over real HTTP; concurrency test with a writer passes | Pass |
| R-6 / AC-6 | Shared extractions in runner.py, verdict.py, status.py (untouched by Round 1) | Full suite 352 passed | Pass |
| R-7 / AC-7 | Domain labels; new column "Spread hour" | `test_labels_use_domain_language_and_no_table_names` passes; the new label is domain language, not a table/column name | Pass |
| CLI wiring | `serve(config.db_path, config.assets)` (`cli.py:155`) | `test_the_dashboard_command_passes_the_configured_assets` kills M11 | Pass |

## Automated Checks
| Command / Check | Result | Covers | Evidence / Notes |
|---|---|---|---|
| `uv run mypy --strict src tests` | Pass | types | "Success: no issues found in 52 source files" |
| `uv run ruff check src tests` | Pass | lint | "All checks passed!" |
| `uv run ruff format --check src tests` | Pass | format | "52 files already formatted" |
| `uv run pytest 2>&1 \| grep -E "passed\|failed"` | Pass | full suite | Pass 3: "357 passed in 197.05s (0:03:17)" (352 − 1 replaced + 6 parametrized) |
| `gitleaks detect --no-git --source . --redact --no-banner` | Pass | secrets | "no leaks found" (297.44 MB scanned) |
| Manual mutation (scratch copy refreshed from the working tree) | Pass 3: 2 written / 2 killed / 0 equivalent / 0 survived | F-1 (M2, M2f) | See Quality Metrics |

## QA
1. VM deploy, `ssh -t -L 8765:127.0.0.1:8765 <vm> ... polyquack dashboard`, browse `http://127.0.0.1:8765`
Expected: variant 2's run with its pairs, spread hour, sources, day x of 28; screenshots with real data
Actual: Not run — needs the VM (out of the reviewer's reach)
2. `ss -ltnp` on the VM
Expected: 8765 bound to 127.0.0.1 only
Actual: Not run — needs the VM
3. Page load time over 38 pairs (ASM-2, NFR-009); no `write failed`/lock lines in the ingestion journal (ASM-1)
Expected: well under 5 min; no deferred writes
Actual: Not run — needs the VM. Repo-scope evidence: concurrency test with a writer passes

## Ownership and Scope
| Workstream | Assigned Write Set | Actual Files | Compliant? |
|---|---|---|---:|
| Single writer | cli.py; new dashboard.py; status.py, verdict.py, runner.py (R-6 extractions only); tests/**; README.md; architecture.dsl, domain.md, flows.mmd | Exactly those (`git status`: 9 modified + 2 untracked code files + the change folder); Round 1 touched only `dashboard.py`, `test_dashboard.py`; `pyproject.toml`, `uv.lock`, `schema.sql`, ingestion, `deploy/` untouched | Yes |

## Contract / Integration Review
- Frozen contract fidelity: verdict arithmetic unchanged; `render_status` text unchanged; schema and dependencies unchanged.
- Read-only: `Database(read_only=True)` sets `PRAGMA query_only = ON`; the dashboard issues only SELECTs.
- Escaping: every string value goes through `_text`/`html.escape`; the new spread hour goes through `_moment` (`iso` → `_text`). Only integers and fixed constants are interpolated directly.
- Integration gate: `dashboard` command wired in `cli.py`; configured assets now asserted.
- Generated/migration/project/lockfile review: none changed.
- Other repositories: not applicable.

## Quality Metrics
- Changed-line coverage: no tool
- Changed-branch coverage: no tool
- Mutation (pass 3, manual): 2 written / 2 killed / 0 equivalent / 0 survived (M2, M2f).
- Mutation (pass 2, manual, `tests/test_dashboard.py` against each mutant): 13 written / 12 killed / 0 equivalent / 1 survived. Killed: M6a status-only held check, M6b closed_at-only held check, M6c pass-1 form, M8 day not capped, M10 Polymarket-only pair gaps, M11 CLI ignores assets, M12 pair gap start/platform/kind unescaped, M12b pair gap end/status unescaped, M21 spread hour cell dropped, M22 spread hour = decision instant, M23 spread hour = page time, M2f funding hour floored without the half hour. Survived → F-1: M2 funding hour not rounded. Pass 1: 20 / 13 / 1 / 6.
- Flaky/skipped tests affecting scope: none observed.

## Accepted Limitations
| ID | Finding | Accepted by | Date | Follow-up |
|---|---|---|---|---|

## Canonical Design Synchronization
| Artifact | Expected | Observed | Status |
|---|---|---|---|
| architecture.dsl | author → dashboard: HTTP inside an SSH tunnel, on demand | `architecture.dsl:28` updated | Pass |
| domain.md | cumulative spread, distance to liquidation of a pair, source | `domain.md:16-18`; "ending at the latest decided hour" matches DEC-12 and code | Pass |
| ux/flows.mmd | short dashboard flow | F-004 subgraph added | Pass |
| README.md | command and SSH tunnel | added | Pass |
| ADR-005, PRD, schema.dbml, quality-attributes.md | preserved | untouched | Pass |

## Merge Risk
Low

Reason:
Read-only module bound to loopback; all repo-scope findings are fixed and every mutant raised across the three passes is now killed except the one equivalent. Remaining risk is environmental (VM binding, load time, coexistence with ingestion), covered by the pending VM QA.
