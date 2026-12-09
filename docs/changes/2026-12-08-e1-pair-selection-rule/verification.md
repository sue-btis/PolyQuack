# E1 variant 2 — pair selection by rule Verification

Verdict: Pass
Acceptance: Accepted — the author, 2026-12-09, «Sí, acepto» (after VM QA: deploy, variant 1 text parses, variant 2 preregistered and running with daily groups; the 28-day verdict is recorded separately after 2027-01-05)
Verified by: reviewer subagent (medium)
Open limitations: None

Size: medium
Reliability: strict

## Pass History
- Pass 1 (2026-12-08): Fail — F-1, F-2, F-3 open (defects); F-4 awaited the author.
- Pass 2 (2026-12-08): Fail — F-1, F-2, F-3 fixed in Round 1; F-4 resolved by DEC-13; F-5 open (flows.mmd not synchronized with DEC-13).
- Pass 3 (2026-12-08): Pass — F-5 fixed in Round 2; all gates rerun in full.

## Baseline
| Field | Value |
|---|---|
| Repository | `Polyquack/` |
| Declared base | `38b5fc6` on `feat/e1-pair-selection/josueDev` |
| Verified head / working tree | `38b5fc6` (HEAD `38b5fc671b3d3023e177258ddea42e696443df3a`) + uncommitted changes (nothing committed) |
| Untracked before edits | `docs/changes/2026-12-08-e1-pair-selection-rule/` (`audit.md`, `spec.md`, `execution.md`); `groma/` is excluded locally and not part of the change |
| Diff range | `git diff 38b5fc6` (README.md, docs/design/{domain.md,data/schema.dbml,ux/flows.mmd}, src/polyquack/evaluation/{preregistration,runner}.py, src/polyquack/storage/schema.sql, tests/evalkit.py; 8 files, +216/-12) + untracked `tests/test_pair_selection.py`. Round 2 delta: `docs/design/ux/flows.mmd` only |
| Verification date | 2026-12-08 |

## Deviations
- Recorded by the implementer in `execution.md`: (1) the group is computed in `_evaluate_run` and read back in `_decide` (keeps `_decide`'s 4-argument signature): acceptable, no behavior impact; (2) empty groups are now recorded per DEC-12; (3) cause precedence is now DEC-13.
- No pass-1 snapshot exists; pass 2 inspected the full current diff, focusing on what Round 1 touched. Pass 2 left no snapshot either, so pass 3's "only `flows.mmd` changed in Round 2" rests on `execution.md` Round 2; the current diff stat is consistent with it.
- The reviewer subagent had no write tool; the main thread saved this file from its report verbatim.

## Correction Rounds
Not applicable (independent verification; Rounds 1 and 2 are recorded in `execution.md`).

## Findings
| ID | Type | Finding | Evidence | Status |
|---|---|---|---|---|
| F-1 | defect | Future data via the pair set: the ranking considered pairs paired after the group instant. | `src/polyquack/evaluation/runner.py:344` now skips `pair.paired_ms > instant_ms`, the same bound decisions use (`runner.py:237`). `test_f1_a_pair_paired_after_the_group_instant_does_not_enter_that_group` (late ZZZ with backfilled spreads 0.01; the re-evaluation's hour-0 group equals the live one, `AAA`) kills the filter-removal mutant. | Fixed (Round 1) |
| F-2 | defect | Absent result not persisted: an empty group stored nothing and was re-ranked on every `evaluate`. | DEC-12: `pair_group_instant` (`schema.sql:166-170`) written in the same transaction as `pair_group` (`runner.py:362-371`); `_ensure_group` ranks only when no instant row exists (`runner.py:306-318`). `test_f2_an_empty_group_is_stored_and_not_ranked_again_the_same_day`: after the late hour -10 reading, `groups == {}`, instants `[0]`, hour 2 = `('hold','not_selected')`. M3 (always re-rank) killed. | Fixed (Round 1) |
| F-3 | defect | Untested failure path and boundaries (M1, M3, M4, M4b, M6 survived). | New tests `test_f3_*` (empty group bars everyone; second `evaluate` reads back; locked group write deferred with `deferred == 1`, `decided == 0`, no decision rows, then decided on retry; `hour_utc` 23 accepted / 24 rejected). All five mutants are now killed (Quality Metrics). | Fixed (Round 1) |
| F-4 | decision | Cause precedence not specified. | Resolved by the author as DEC-13 (2026-12-08). `runner.py:432` sets `not_selected` only when `may_open` holds; `test_dec13_*` cover both cases; the DEC-13 mutant (drop `may_open and`) is killed. README, `domain.md` and `schema.dbml` state the rule. | Resolved (DEC-13) |
| F-5 | defect | Cause precedence (F-4/DEC-13 class), canonical artifact not synchronized: `flows.mmd` stated that an open or reverse outside the group records `not_selected` with no exception, and routed the barred reverse's close directly to `Y`, skipping V/W. | Round 2: `docs/design/ux/flows.mmd:35` now records `not_selected` "only when selection alone barred the open, not at the last decision instant or beside an uncovered leg", matching `runner.py:427-434` (`if may_open and barred != choice: cause = NOT_SELECTED`) and DEC-13. `flows.mmd:36-37` route `UN -- hold --> Y` and `UN -- close of a reverse --> V`, matching `runner.py:435-441` (only HOLD returns early; a close goes through `_plan_trades`, and `NoAction` gives `no_action` with a cause, as node V states). Class sweep: README.md:60, `domain.md:20`, `schema.dbml:201` and `flows.mmd:35` all state the same rule. | Fixed (Round 2) |

## Requirement Compliance
| Requirement / AC | Implementation Evidence | Independent Check | Result |
|---|---|---|---|
| R-1 / AC-1 | `_only_keys`, `_integer` bounds, `_pair_selection` (`preregistration.py:55-79,108-133`) | `test_ac1_*` and `test_f3_hour_utc_23_is_accepted_and_24_is_rejected` pass; M6 killed. ASM-1 checked against the fixture copy only. | Pass (repo side; VM read unverified) |
| R-2 / AC-2 | `_ensure_group`, `_rank_and_store_group`, `pair_group`, `pair_group_instant` | `test_ac2_*` passes; DEC-8 as amended by DEC-12 holds for empty groups (F-2 test). | Pass |
| R-3 / AC-3 | `_plan(..., may_open, selected)`, `_without_opening`, DEC-13 cause rule | `test_ac3_*`, `test_dec13_*` pass; M1 and the DEC-13 mutant killed. | Pass |
| R-4 / AC-4 | Ranking through `Reader(db.conn, instant_ms)` and `paired_ms <= instant` | `test_ac4_*` and `test_f1_*` pass; the filter-removal mutant is killed. | Pass |
| R-5 / AC-5 | Groups and group instants per run; `export_run` includes both | `test_ac5_*` passes (two identical re-evaluation exports). | Pass |
| R-6 / AC-6 | `pair_selection=None` → `_group_instant_ms` None → `selected=True` | 320 passed = 292 pre-existing + 28 new; the only pre-existing test-file change is the `tests/evalkit.py` helper (+10 lines: `groups`, `group_instants`). | Pass |

## Automated Checks
| Command / Check | Result | Covers | Evidence / Notes |
|---|---|---|---|
| `uv run mypy --strict src tests` | Pass | types | Pass 3: "Success: no issues found in 50 source files", exit 0 |
| `uv run ruff check src tests` | Pass | lint | Pass 3: "All checks passed!", exit 0 |
| `uv run ruff format --check src tests` | Pass | format | Pass 3: "50 files already formatted", exit 0 |
| `uv run pytest` | Pass | full suite | Pass 3: "320 passed in 131.17s (0:02:11)", exit 0 |
| `gitleaks detect --no-git --source . --redact --no-banner` | Pass | secrets | Pass 3: "no leaks found" (297.36 MB scanned) |
| Mermaid render of `docs/design/ux/flows.mmd` | Not run | diagram syntax | No renderer on PATH (`mmdc`/`mermaid` not found); `npx` would download a package, so not used. Read check only: the new node and edges follow the file's existing syntax (forward references to `Y`/`V` like `D --> R` at line 8; labels use only `;` and `,` like line 31). The line-35 edge label later lost its only apostrophe (main thread), so no quoting risk remains |
| Manual mutants on `tests/test_pair_selection.py tests/test_preregistration.py` | Pass (pass 2) | F-1..F-4 classes | 7 written, 7 killed; not rerun in pass 3 because Round 2 changed no code or test |

## QA
1. VM QA (deploy, read variant 1's stored `variant.preregistration` and parse it, preregister variant 2 with K, L, hour, first group stored, 28-day verdict by two identical re-evaluations).
Expected: as in the spec's Quality Obligations.
Actual (2026-12-09, `vm-qa-log.md`): deploy, ASM-1, preregistration after deploy, first groups stored and opens only inside the group observed on the VM. The 28-day verdict is pending (horizon ends 2027-01-05T22:21Z).

## Ownership and Scope
| Workstream | Assigned Write Set | Actual Files | Compliant? |
|---|---|---|---:|
| Single writer | `evaluation/{preregistration,readings,runner}.py`, `storage/schema.sql`, `migration.py` if needed, `README.md`, `tests/**`, `docs/design/{domain.md,data/schema.dbml,ux/flows.mmd}` | `preregistration.py`, `runner.py`, `schema.sql`, `tests/evalkit.py`, `tests/test_pair_selection.py`, `README.md`, the three design docs | Yes |

No ingestion, `verdict.py`, freeze-trigger or variant-1 record changes. Round 2 (main thread) touched only `docs/design/ux/flows.mmd`, inside the write set.

## Contract / Integration Review
- Frozen contract fidelity: DEC-5 format unchanged; DEC-7 now bounds the pair set by `paired_ms`; DEC-12 table matches `schema.dbml`; DEC-13 implemented at `runner.py:426-434` and stated identically in README, `domain.md`, `schema.dbml` and `flows.mmd`.
- Integration gate: `pair_group` and `pair_group_instant` use `CREATE TABLE IF NOT EXISTS` in `schema.sql`, run on every `Database` open, so the VM database needs no migration.
- Generated/migration/project/lockfile review: no lockfile or project-file change.
- Other repositories: not applicable.

## Quality Metrics
- Changed-line coverage: no tool (`coverage`/`pytest-cov` not installed).
- Changed-branch coverage: no tool. The group-deferral branch (`runner.py:251-254`) is exercised by `test_f3_a_locked_group_write_blocks_the_due_pairs_and_is_deferred`.
- Mutation: manual (pass 2), 7 written / 7 killed / 0 equivalent / 0 survived. M1 empty group selects all (`not group`); M3 always re-rank (`if True:` in `_ensure_group`); M4 deferral does not block due pairs; M4b deferral re-raises; M6 `hour_utc` upper bound 22; F1 `paired_ms` filter removed; DEC-13 cause set without `may_open`.
- Flaky/skipped tests affecting scope: none observed.

## Accepted Limitations
| ID | Finding | Accepted by | Date | Follow-up |
|---|---|---|---|---|

## Canonical Design Synchronization
| Artifact | Expected | Observed | Status |
|---|---|---|---|
| `docs/design/domain.md` | Selection rule; group with the paired-at bound, recorded instant, DEC-13 cause rule | Present (`domain.md:20`) | Pass |
| `docs/design/data/schema.dbml` | `pair_group`, `pair_group_instant`, DEC-13 cause note | Present (`schema.dbml:201`), matches `schema.sql` | Pass |
| `docs/design/ux/flows.mmd` | F-002 group check; DEC-13 precedence; barred reverse's close records trades | Group check at line 33; DEC-13 precedence at line 35; hold → `Y`, close → `V` → `W` at lines 36-37 (F-5 fixed). Not rendered | Pass |
| `README.md` | Field, DEC-12, DEC-13, deploy-before-preregister order | Present (README.md:60 for DEC-13) | Pass |
| PRD, ADRs, PD-021 | Preserved | Unchanged | Pass |

## Merge Risk
Low

Reason:
F-1 to F-4 are fixed in code and covered by tests that kill every targeted mutant. F-5 was documentation-only and is now consistent with `runner.py` and DEC-13 across all four canonical artifacts. What remains is outside the repository: VM QA and the 28-day verdict, and a Mermaid render that was not available locally.
