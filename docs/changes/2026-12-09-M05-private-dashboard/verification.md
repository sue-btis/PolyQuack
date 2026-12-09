# M05 — Private dashboard over an SSH tunnel Verification

Verdict: Pass
Acceptance: Accepted — the author, 2026-12-09, «Sí, acepto» (after VM QA in vm-qa-log.md, with L-1 accepted)
Verified by: reviewer subagent (medium)
Open limitations: None (L-1 accepted with follow-up none)

Size: medium
Reliability: strict

## Pass History
- Pass 1 (2026-12-09): Fail — F-1 open (defect, six surviving mutants), F-2 open (decision).
- Pass 2 (2026-12-09): Fail — F-2 fixed in Round 1 (DEC-12); F-1 narrowed to M2, still open.
- Pass 3 (2026-12-09): Pass — F-1 fixed in Round 2 (M2 and M2f killed); all gates green.
- Pass 4 (2026-12-09): Pass — Round 3 (DEC-13, DEC-14, README tunnel text, after the author's VM QA) verified; no new findings; 15/15 mutants killed; all gates green.

## Baseline
| Field | Value |
|---|---|
| Repository | `Polyquack/` (branch `feat/private-dashboard/josueDev`) |
| Declared base | `2f2416a`; the change through pass 3 was committed as `093448d` ("Add a private dashboard served over an SSH tunnel", pushed) |
| Verified head / working tree | HEAD `093448d`; uncommitted working tree with 5 modified files, no untracked files |
| Untracked before edits | none (the change folder is committed in `093448d`); `groma/` excluded locally, not part of the change |
| Diff range | Whole change: `git diff 2f2416a` (through `093448d` plus working tree). Round 3 delta (this pass): `git diff 093448d`: `src/polyquack/dashboard.py`, `tests/test_dashboard.py`, `README.md`, `spec.md` (DEC-13, DEC-14), `execution.md` (Round 3) |
| Verification date | 2026-12-09 |

## Deviations
- Unchanged from pass 3: `live_runs`/`load_pairs` made public; `annual_return` `days: float`; implementer choices where the spec was silent; DEC-12 spread hour. All consistent.
- Round 3 is not a verification correction round. It implements DEC-13 and DEC-14, which the author decided after seeing the live page in VM QA. The R-2/AC-2 row (`spec.md:63`: "no position renders 'no data'") and the R-3 row (`spec.md:64`: "the open gaps") are not rewritten. DEC-13/DEC-14 (`spec.md:51-53`), recorded later in the same spec, supersede them, the same way DEC-12 was handled. Consistent.
- Source-gap merging keys on (kind, start, end, cause, status) after `recent_gaps` has merged consecutive intervals per instrument. A gap merged on one instrument and unmerged on another therefore shows as two entries. This matches DEC-14's "the same interval".
- The reviewer subagent has no write tool; the main thread saves this file from its report verbatim.

## Correction Rounds
Recorded in execution.md (Rounds 1 and 2 are correction rounds; Round 3 is the DEC-13/DEC-14 change after VM QA). Correction rounds used: 2 of 3.

## Findings
| ID | Type | Finding | Evidence | Status |
|---|---|---|---|---|
| F-1 | defect | Missing assertion at a boundary: no test checked a funding source time off the hour at the AC-3 15-minute boundary (`dashboard.py:113`). | Pass 3: M2 and M2f killed. Pass 4: code untouched by Round 3; gates green | Fixed (Round 2) |
| F-2 | decision | User-visible behavior left undecided: the page did not show which hour the spread was taken at. | DEC-12 (`spec.md:49`); "Spread hour" column | Fixed (Round 1) |

Pass 4 raised no new findings. Classes checked on the Round 3 code: escaping of interpolated values, the "no data" vs "not applicable" distinction, over-merging and under-merging of gaps, and tests weakened by rewrites.

## Requirement Compliance
| Requirement / AC | Implementation Evidence | Independent Check | Result |
|---|---|---|---|
| R-1 / AC-1 | `HOST = "127.0.0.1"`; only bind is `HTTPServer((HOST, port), Handler)`; non-`/` paths return 404 | `test_ac1_*` pass; untouched by Round 3. VM `ss -ltnp` not run by the reviewer | Pass (repo scope) |
| R-2 / AC-2 + DEC-12 | `_pair_view`, `_latest_measurement`, `_pair_gaps`, `_net` | Untouched parts as in pass 3; full suite 364 passed | Pass |
| DEC-13 | `_pair_row` (`dashboard.py:337-345`): not held → `FLAT`, `NOT_APPLICABLE` ×2; held → `_show` (`NO_DATA` on None). `_net` (`dashboard.py:356-358`): `amounts is None` → `NOT_APPLICABLE`; `amounts` is None only when the pair has no position in the run (`dashboard.py:222`). `NOT_APPLICABLE` is a constant `&mdash;` span with `aria-label`, distinct from `NO_DATA` (`dashboard.py:32-34`). Side and notional are NOT NULL (`schema.sql:185-186`), so "flat" ⇔ no held position | `test_dec13_*` ×3. Mutants killed: M35 (net None → no data), M36/M37 (flat basis or distance → no data), M38 (open distance → n/a), M43 (net n/a when the position is closed) | Pass |
| R-3 / AC-3 + DEC-14 (sources) | `_sources` (`dashboard.py:118-150`): dict keyed by (kind, start, end, cause, status) per source kind, `setdefault` across the platform's instruments, sorted by start. `_source_row` renders the status first ("open …" keeps FR-028 open gaps identifiable); every value goes through `_text` | Rewritten AC-3 test, `test_dec14_a_platform_wide_gap_is_listed_once…`, `test_dec14_the_same_interval_with_another_status_or_cause_is_not_merged`, `test_the_source_gap_row_escapes_its_values`. Mutants killed: M30 (status ignored), M31 (cause ignored), M32 (no cross-instrument dedup), M33 (unsorted), M34 (only open gaps), M41/M42/M44 (status, cause or end unescaped) | Pass |
| DEC-14 (pair row) | `_pair_row` (`dashboard.py:346-352`): `len(pair.gaps)` and the open count, integers only; "none" when empty | `test_dec14_the_pair_row_shows_the_gap_count…`, `test_dec14_a_pair_row_without_open_gaps…`. Mutants killed: M39 (counts final instead of open), M40 (always shows "(0 open)") | Pass |
| R-4 / AC-4 | `_run_view`, `_finished_runs` | Untouched by Round 3; tests pass | Pass |
| R-5 / AC-5 | Read-only `Database` per request; data as of = max latest reading | Untouched by Round 3; concurrency test passes | Pass |
| R-6 / AC-6 | Shared extractions in runner.py, verdict.py, status.py | `status.py` not in `git diff 093448d`: `render_status` unchanged; no new SQL, because the dashboard reuses `status.recent_gaps` and removes duplicates in Python | Pass |
| R-7 / AC-7 | Labels: "Gaps in the last 24 h", "flat", "not applicable" | Domain language; label test passes | Pass |
| README (tunnel) | `README.md:35,38`: browse `http://127.0.0.1:<free local port>`; any free local port (8765 or 8766); VM address, not a hostname; server port 8765 unchanged; `ssh -t -L <free local port>:127.0.0.1:8765 <user>@<vm address> …` | Read in the diff | Pass |
| CLI wiring | `serve(config.db_path, config.assets)` | Untouched; test passes | Pass |

## Automated Checks
| Command / Check | Result | Covers | Evidence / Notes |
|---|---|---|---|
| `uv run mypy --strict src tests` | Pass | types | "Success: no issues found in 52 source files" |
| `uv run ruff check src tests` | Pass | lint | "All checks passed!" |
| `uv run ruff format --check src tests` | Pass | format | "52 files already formatted" |
| `uv run pytest 2>&1 \| grep -E "passed\|failed"` | Pass | full suite | Pass 4: "364 passed in 152.69s (0:02:32)" |
| `gitleaks detect --no-git --source . --redact --no-banner` | Pass | secrets | "no leaks found" (~297.45 MB scanned) |
| Manual mutation (scratch copy refreshed from the working tree; `diff -r` identical before, restored after) | Pass 4: 15 written / 15 killed / 0 equivalent / 0 survived | DEC-13, DEC-14 | See Quality Metrics |

## QA
1. VM deploy, `ssh -t -L <free local port>:127.0.0.1:8765 <user>@<vm address> … polyquack dashboard`, browse `http://127.0.0.1:<free local port>`
Expected: variant 2's run with its pairs, spread hour, sources, day x of 28; real data
Actual: Not run by the reviewer (needs the VM). The author started VM QA. Per the main thread, the live page loaded in about 0.5 s through the tunnel, and that live view led to DEC-13/DEC-14. Not verified by the reviewer.
2. `ss -ltnp` on the VM
Expected: 8765 bound to 127.0.0.1 only
Actual: Not run by the reviewer (needs the VM)
3. Page load time over 38 pairs (ASM-2, NFR-009); no `write failed` or lock lines in the ingestion journal (ASM-1)
Expected: well under 5 min; no deferred writes
Actual: about 0.5 s reported by the main thread, not verified by the reviewer; journal check not run by the reviewer. Repo-scope evidence: the concurrency test with a writer passes

## Ownership and Scope
| Workstream | Assigned Write Set | Actual Files | Compliant? |
|---|---|---|---:|
| Single writer | cli.py; new dashboard.py; status.py, verdict.py, runner.py (R-6 extractions only); tests/**; README.md; architecture.dsl, domain.md, flows.mmd | Through `093448d`: as in pass 3. Round 3: `dashboard.py`, `test_dashboard.py`, `README.md` (implementer); `spec.md`, `execution.md` (main thread). `status.py`, `pyproject.toml`, `uv.lock`, `schema.sql`, ingestion, `deploy/` untouched | Yes |

## Contract / Integration Review
- Frozen contract fidelity: `render_status` and `status.recent_gaps` unchanged (`status.py` not in the Round 3 diff); verdict arithmetic, schema and dependencies unchanged.
- Read-only: unchanged; the dashboard issues only SELECTs.
- Escaping: in the source gap row, status, start, end and cause go through `_text`; the kind goes through a fixed map. The pair row's gap cell interpolates only integers. `FLAT`, `NOT_APPLICABLE` and `NO_DATA` are constants.
- Rewritten tests: `test_ac3_only_open_gaps_…` became `test_ac3_the_sources_gaps_of_the_last_24_hours_keep_open_ones_identifiable`. It changed only because DEC-14 lists every gap of the last 24 h. It keeps the open label and cause-escaping assertions and adds a gap older than 24 h that must be excluded. `test_the_pair_gap_row_escapes_its_values` became `test_the_source_gap_row_escapes_its_values`: the gap text moved to the sources table, and the test now covers status, start, end and cause. The pair row has no gap strings left that could need escaping. Nothing unrelated was weakened.
- Integration gate: the `dashboard` command is wired in `cli.py`, unchanged.
- Generated/migration/project/lockfile review: none changed.
- Other repositories: not applicable.

## Quality Metrics
- Changed-line coverage: no tool
- Changed-branch coverage: no tool
- Mutation (pass 4, manual, `tests/test_dashboard.py` against each mutant): 15 written / 15 killed / 0 equivalent / 0 survived. M30 merge ignores status, M31 merge ignores cause, M32 no cross-instrument dedup, M33 source gaps unsorted, M34 only open gaps in sources, M35 net None → no data, M36 flat basis → no data, M37 flat distance → no data, M38 open distance → n/a, M39 open count counts final, M40 always shows "(0 open)", M41 source status unescaped, M42 source cause unescaped, M43 net n/a when not currently held, M44 source end unescaped.
- Earlier passes: pass 3: 2/2 killed (M2, M2f). Pass 2: 13 / 12 killed / 1 survived. Pass 1: 20 / 13 / 1 equivalent / 6 survived.
- Flaky or skipped tests affecting scope: none observed.

## Accepted Limitations
| ID | Finding | Accepted by | Date | Follow-up |
|---|---|---|---|---|
| L-1 | VM QA did not capture `ss -ltnp` while the dashboard was running; the loopback bind rests on `HOST = "127.0.0.1"` and `test_ac1_the_server_binds_to_loopback_only` (bind mutation killed) | the author | 2026-12-09 | none |

## Canonical Design Synchronization
| Artifact | Expected | Observed | Status |
|---|---|---|---|
| architecture.dsl | author → dashboard: HTTP inside an SSH tunnel, on demand | updated in `093448d`; untouched by Round 3 | Pass |
| domain.md | cumulative spread, distance to liquidation of a pair, source | as in pass 3; Round 3 adds no domain terms | Pass |
| ux/flows.mmd | short dashboard flow | F-004 subgraph; untouched | Pass |
| README.md | command and SSH tunnel | tunnel text updated for any free local port and the VM address | Pass |
| docs/build/plan.md AC-027, TST-020 | sources show open gaps; a gap shows "no data", not 0 | Sources still list open gaps, labeled "open" (DEC-14 shows them among all gaps of 24 h); missing values still show "no data" | Pass |
| ADR-005, PRD, schema.dbml, quality-attributes.md | preserved | untouched | Pass |

## Merge Risk
Low

Reason:
Round 3 only changes presentation in a read-only module bound to loopback. Every DEC-13/DEC-14 branch is pinned by a test that kills its mutant, and no shared status code changed. The remaining risk is in the VM environment (loopback binding, measured load time, coexistence with ingestion), covered by VM QA, which the author started.
