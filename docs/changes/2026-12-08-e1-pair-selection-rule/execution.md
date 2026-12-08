# E1 variant 2 — pair selection by rule Execution

## Baseline
| Field | Value |
|---|---|
| Repository | `Polyquack/` (GitHub `sue-btis/PolyQuack`) |
| Branch | `feat/e1-pair-selection/josueDev` (no upstream) |
| Planned base | `38b5fc6` (`origin/dev`, M04 QA PR #10 merged) |
| Current start commit | `38b5fc6` |
| Working tree before edits | Clean except the untracked change folder |
| Pre-existing relevant changes | None |
| Untracked files before edits | `docs/changes/2026-12-08-e1-pair-selection-rule/` (`audit.md`, `spec.md`, this file) |
| Baseline gates | pytest 292 passed; mypy --strict, ruff check, ruff format --check clean |

## Preflight Verdict
Safe

Reason: branch and base match the spec's Stop Conditions; no overlapping work; the expected surface (`evaluation/{preregistration,readings,runner,migration}.py`, `storage/schema.sql`, tests, docs) exists as the audit describes; baseline gates green.

## Execution Topology
Sequential (one `implementer` subagent, integration and gates by the main thread)

## Executed Work
| Workstream / Task | REQ IDs | Status | Files Changed | Checks | Evidence |
|---|---|---|---|---|---|
| Single writer (`implementer` subagent) | R-1..R-6 | Completed | `src/polyquack/evaluation/preregistration.py`, `src/polyquack/evaluation/runner.py`, `src/polyquack/storage/schema.sql`, `tests/test_pair_selection.py` (new, 20 tests), `tests/evalkit.py` (`export_run` includes `groups`), `README.md`, `docs/design/{domain.md,data/schema.dbml,ux/flows.mmd}` | Gates below | Red first: parser tests failed on `ImportError: PairSelection`; runner tests failed with `'reverse' != 'close'`, `('open', None) != ('hold', 'not_selected')` and the ranking assertion |

Manual mutations (writer-run, each reverted): DEC-4 day count relaxed, DEC-6 group instant without decision minute, DEC-7 signed spread, absolute value negated, window start and end shifted one hour, tiebreak reversed, delisted pair ranked, DEC-2 held position closed on leaving, DEC-9 cause dropped. All 10 caught by `tests/test_pair_selection.py`.

## Integration Gates
| Gate | Owner | Diff Inspected? | Checks | Result |
|---|---|---:|---|---|
| Final | Main thread | Yes | `uv run mypy --strict src tests`; `uv run ruff check src tests`; `uv run ruff format --check src tests`; `uv run pytest`; `gitleaks detect --no-git --source . --redact --no-banner` | Pass: mypy 50 files clean, ruff clean, 50 formatted, 312 passed (292 pre-existing unchanged + 20 new), no leaks |

## Requirement Status
| Requirement | Implementation | Acceptance Evidence | Status |
|---|---|---|---|
| R-1 | `_only_keys` at every level, `_pair_selection`, `_integer` | AC-1 tests incl. variant 1 text (ASM-1, repo side) | Completed; VM read of variant 1 text pending (QA) |
| R-2 | `_ensure_group`, `_rank_and_store_group`, table `pair_group` | AC-2 seeded ranking with tie and short-history pair | Completed |
| R-3 | `_plan(selected=...)`, `_without_opening`, cause `not_selected` | AC-3 tests (leaving pair kept, hold, reverse→close) | Completed |
| R-4 | Ranking through its own `Reader` cut at the group instant | AC-4 test (post-instant extreme spreads; `future_data_violations`) | Completed |
| R-5 | Groups recomputed per run, exported | AC-5 two re-evaluations identical, groups included | Completed |
| R-6 | Defaults keep `selected=True`, `pair_selection=None` | AC-6: 292 pre-existing tests pass unchanged | Completed |

## Deviations
- The group is computed in `_evaluate_run` before each hour's decisions and `_decide` reads it back from `pair_group`, because `tests/test_evaluate.py` monkeypatches `_decide` with its 4-argument signature.
- An empty group (no pair ranked) stores no rows; it is re-ranked on each `evaluate` call until one is stored. Left to verification to judge.
- When an open is barred both by selection and by another bar (last instant, uncovered leg), the cause recorded is `not_selected`; the spec does not order causes.

## Canonical Design Synchronization
- `docs/design/domain.md` → updated (selection rule, group, `not_selected`)
- `docs/design/data/schema.dbml` → updated (`pair_group`, cause note)
- `docs/design/ux/flows.mmd` → updated (F-002 group check)
- `README.md` → updated (field, deploy before preregistering)
- PRD, ADRs, PD-021 → preserved

## Ownership / Contract Conflicts
- None

## Blockers
- None

## Independent Verification Readiness
Ready (repository scope; VM QA follows verification)

## Correction Rounds
### Round 1 — after verification pass 1 (2026-12-08)
- Findings addressed: F-1 (ranking limited to pairs paired by the group instant), F-2 (DEC-12: `pair_group_instant` written with the group in one transaction; an instant already recorded is never ranked again), F-3 (tests killing M1, M3, M4, M4b, M6 and the F-1 filter removal), F-4 resolved by the author as DEC-13 (`not_selected` only when selection alone barred the open).
- Files changed: `src/polyquack/evaluation/runner.py`, `src/polyquack/storage/schema.sql`, `tests/test_pair_selection.py` (28 tests; `build_world` now pairs at H0 − 60 h, no assertion changed), `tests/evalkit.py` (exports `group_instants`), `README.md`, `docs/design/data/schema.dbml`, `docs/design/domain.md`.
- Red evidence (writer-run, empty table added first): F-1 `[('ZZZ', 1, 0.01)] == [('AAA', 1, 0.0003)]`; F-2 `{0: [('AAA', 1, 0.0003)]} == {}`; DEC-13 `('hold', 'not_selected') == ('hold', None)`.
- Checks run (main thread): mypy --strict clean (50 files); ruff check clean; ruff format --check clean; pytest 320 passed; gitleaks no leaks; groma rescanned (created 0).
- New diff range: `git diff 38b5fc6` + untracked `tests/test_pair_selection.py` (working tree).
- Preflight delta: spec amended with DEC-12, DEC-13 and the F-1 clarification of DEC-7 (author's answers, 2026-12-08).

### Round 2 — after verification pass 2 (2026-12-08)
- Findings addressed: F-5 (`flows.mmd` F-002: `not_selected` only when selection alone barred the open; the barred reverse's close goes through V/W to record its trades).
- Files changed: `docs/design/ux/flows.mmd` (main thread).
- Checks run: documentation-only round; no code or test changed. Mermaid syntax not rendered locally (no Mermaid tool in the repo).
- New diff range: `git diff 38b5fc6` + untracked `tests/test_pair_selection.py` (working tree).
- Preflight delta: `verification.md` saved by the main thread from the pass-2 report (the reviewer had no write tool).
