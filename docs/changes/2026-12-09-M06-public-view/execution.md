# M06 — Static public view without private data Execution

## Baseline
| Field | Value |
|---|---|
| Repository | `Polyquack/` |
| Branch | `feat/public-view/josueDev` (from `dev`, no upstream) |
| Planned base | `3d84e7c` (`dev`, PR #12 merged) |
| Current start commit | `3d84e7c` |
| Working tree before edits | Clean except the untracked change folder |
| Pre-existing relevant changes | None |
| Untracked files before edits | `docs/changes/2026-12-09-M06-public-view/` (`audit.md`, `spec.md`, this file) |
| Baseline gates | `src/` and `tests/` identical to `1f99089` (M05 pass 4): pytest 364 passed; mypy --strict, ruff check, ruff format --check, gitleaks clean |

## Preflight Verdict
Safe

Reason: spec approved 2026-12-09; branch from `dev`; no overlapping work; the surface named in the audit exists.

## Execution Topology
Sequential (one `implementer` subagent at high effort; integration and gates by the main thread)

## Executed Work
| Workstream / Task | REQ IDs | Status | Files Changed | Checks | Evidence |
|---|---|---|---|---|---|
| Single writer (`implementer`, high effort) | R-1..R-8 | Completed | new `src/polyquack/publishing.py` (study/visibility writers, renderer, `export_site`), new `src/polyquack/source_status.py` (moved from `dashboard.py`), new `src/polyquack/site/methodology.md` (draft), new `tests/test_public_view.py` (23 tests); `cli.py`; `schema.sql` (`study`); `dashboard.py` (imports only); `README.md`; `architecture.dsl`, ADR-005 (amendment note), `prd.md`, `review.md`, `domain.md`, `schema.dbml` | Gates below | Red: all 23 failed at collection (`ModuleNotFoundError: polyquack.publishing`); no per-group red run. Behavioral evidence from mutations |

Manual mutations (writer-run, each restored): exporter reads `method`; exporter renders method names; private study exported; `study.visibility` default `'public'`; renderer escaping removed; `visibility` without a real WHERE; stale rule `>`→`>=` in the shared module. All 7 caught.

Packaging: `uv_build` includes `polyquack/site/methodology.md` in the wheel by default (writer built a wheel); `pyproject.toml` and `uv.lock` unchanged.

## Integration Gates
| Gate | Owner | Diff Inspected? | Checks | Result |
|---|---|---:|---|---|
| Final | Main thread | Yes (file list, PD-019 row) | `uv run mypy --strict src tests`; `uv run ruff check src tests`; `uv run ruff format --check src tests`; `uv run pytest`; `gitleaks detect --no-git --source . --redact --no-banner` | Pass: mypy 55 files clean, ruff clean, 56 formatted, 387 passed (364 + 23), no leaks. Main thread corrected the PD-019 quote to the author's shaping answer «Metodología + ingesta (Recommended)» (the writer had cited «Apruebo») |

## Requirement Status
| Requirement | Implementation | Acceptance Evidence | Status |
|---|---|---|---|
| R-1..R-8 | see Executed Work | `tests/test_public_view.py` (AC-1..AC-6), existing suite (AC-7), gitleaks (AC-8) | Completed (repository scope); methodology approval and VM QA pending |

## Deviations
- Study and visibility writers live in `publishing.py` with the exporter (one new module besides `source_status.py`); the export path stays read-only and imports no evaluation or dashboard code.
- CLI: a second positional `more` (`nargs="*"`) is accepted only for `visibility`; other commands reject extra arguments with argparse's message. Invalid `visibility` arguments exit 2 (usage error); an unknown name exits 1.
- `dashboard.py` line endings normalized to LF by ruff (content diff is imports only).
- F-011 marked resolved in `review.md` with acceptance pending the author's acceptance of M06.

## Canonical Design Synchronization
- `architecture.dsl`, ADR-005 (amendment note), `prd.md` (PD-019, SC-006), `review.md` (F-011), `domain.md`, `schema.dbml`, `README.md` → updated

## Ownership / Contract Conflicts
- None

## Blockers
- None

## Independent Verification Readiness
Ready (repository scope; methodology approval and VM QA follow)

## Correction Rounds
### Round 1 — after verification pass 1 (2026-12-09)
- Findings addressed: F-1 (test that `export` opens the database read-only: a DB with `study` dropped keeps it absent after a CLI export); F-2 per the author's decision «Sí, escribirlos (Recommended)»: tests for export to an unwritable path (exit 1), extra arguments outside `visibility` (exit 2, for `export`, `status`, `study`), malformed `visibility` arguments (exit 2, nothing changed; four forms), invalid visibility value (`ValueError`, nothing changed).
- Methodology: approved by the author as drafted, 2026-12-09, «Aprobar tal cual».
- Files changed: `tests/test_public_view.py` only (main thread).
- Mutations (main thread, each restored `cmp`-identical): `read_only=True` dropped in `_export` → new read-only test fails; extra-argument check disabled and visibility value check disabled → 4 failed.
- Checks run: mypy --strict clean (55 files); ruff check clean; ruff format applied to the test file, then `--check` clean; gitleaks no leaks; pytest 397 passed (387 + 10).
- New diff range: `git diff 3d84e7c` + untracked files (working tree).
