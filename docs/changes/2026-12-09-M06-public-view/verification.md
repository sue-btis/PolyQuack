# M06 — Static public view without private data Verification

Verdict: Pass
Acceptance: Pending — the author's acceptance of the change; VM QA (export on the VM, ASM-1 timing, grep for the real E1/variant 2 values) and the Pages setup and first publication (ASM-2), both assigned to VM QA by the spec
Verified by: reviewer subagent (high)
Open limitations: None

Size: medium
Reliability: critical

## Pass History
- Pass 1 (2026-12-09): Fail — F-1 open (defect: no test asserts the read-only export open; mutant M12 survived); F-2 decision pending (four untested failure paths).
- Pass 2 (2026-12-09): Pass — F-1 and F-2 fixed in Round 1 (tests only); methodology approved by the author per execution.md («Aprobar tal cual»); acceptance pending.

## Baseline
| Field | Value |
|---|---|
| Repository | `Polyquack/` (branch `feat/public-view/josueDev`) |
| Declared base | `3d84e7c` (HEAD; nothing committed) |
| Verified head / working tree | `3d84e7c` + uncommitted changes: 10 modified tracked files (`README.md`, ADR-005, `architecture.dsl`, `schema.dbml`, `domain.md`, `review.md`, `prd.md`, `cli.py`, `dashboard.py`, `schema.sql`) and untracked `src/polyquack/publishing.py`, `src/polyquack/source_status.py`, `src/polyquack/site/methodology.md`, `tests/test_public_view.py` |
| Untracked before edits | `docs/changes/2026-12-09-M06-public-view/` (`audit.md`, `spec.md`, `execution.md`); `groma/` is excluded locally and not part of the change |
| Diff range | `git diff 3d84e7c` + `git ls-files --others --exclude-standard`, minus the change folder |
| Diff since pass 1 (Round 1) | `tests/test_public_view.py` only: +10 tests, additions only; all `src/` files unchanged since pass 1 |
| Verification date | 2026-12-09 |

## Deviations
- The study and visibility writers live in `publishing.py` next to the exporter. Accepted as reasonable: DEC-12 constrains imports only, and the export path calls no writer.
- The CLI accepts an extra positional argument `more` only for `visibility`; invalid `visibility` arguments exit 2 and an unknown name exits 1. This is consistent with AC-1. `status extra` is still accepted and ignores `extra`, which is unchanged from the base (`file` was already `nargs="?"`).
- `dashboard.py` line endings were normalized to LF. `git ls-files --eol` shows `i/lf w/lf`, so there is no content change beyond the imports.
- Red evidence: all 23 tests failed at collection, with no red run per group. The mutation evidence below compensates.
- The reviewer subagent had no write tool; the main thread saved this file from its report verbatim.

## Findings
| ID | Type | Finding | Evidence | Status |
|---|---|---|---|---|
| F-1 | defect | Untested invariant (the read-only contract of the export command): no test asserts that `polyquack export` opens the database read-only (DEC-9; "Read-only export" in Contracts and Risk Controls). A mutant that drops `read_only=True` passes the whole focused suite. Behavior is currently correct: a CLI export on a database without `study` left the table absent, while a writable open would create it. | `src/polyquack/cli.py:97`; `tests/test_public_view.py:295-304` (the CLI export test asserts only the file list); mutation M12 SURVIVED (23 passed). Round 1: `test_the_export_command_opens_the_database_read_only` (`tests/test_public_view.py:307-319`); pass 2: M12 KILLED | Fixed (Round 1) |
| F-2 | decision | Failure paths without tests: export `OSError` → exit 1 (`src/polyquack/cli.py:102-104`), extra arguments rejected (`cli.py:177`), `visibility` usage error → exit 2 (`cli.py:185`), `ValueError` for an invalid visibility (`src/polyquack/publishing.py:47`, unreachable from the CLI). All four were checked by hand and behave as described. Changed-branch coverage is below the critical reference of 90%. None of these paths can leak data. | Tracer coverage run (see Quality Metrics); manual run: `export <file>` → 1 "Cannot export: [WinError 183] …"; `visibility study T publik` → 2; `export DIR extra` → 2. Author decided «Sí, escribirlos (Recommended)»; Round 1 tests at `tests/test_public_view.py:436-491`; pass 2 mutants M21, M22, M23, M23b, M23c, M23d, M24 all KILLED | Fixed (Round 1) |

## Requirement Compliance
| Requirement / AC | Implementation Evidence | Independent Check | Result |
|---|---|---|---|
| R-1 / AC-1 | `schema.sql` `study.visibility DEFAULT 'private'`; `publishing.py:44-49` `set_visibility` (parameterized `WHERE name/title = ?`, `rowcount`); `cli.py:86-91` | `test_ac1_*` pass; mutants M8, M9, M18 and M19 killed | Pass |
| R-2 / AC-2 | `publishing.py:24-41` (`parse_study`; upsert `ON CONFLICT (title)` that keeps visibility); `cli.py:74-83` | `test_ac2_*` pass (4 rejection inputs, plus a missing file); M10 killed | Pass |
| R-3 / AC-3 | `publishing.py:70-132`: methodology, a status row per platform × kind, "Data as of", generation time, public studies; missing `study` table → no studies; only `DIR/index.html` is written | `test_ac3_*` pass; M3, M11 and M13 killed; my own seeded export showed 6 status rows, 6 methodology `<h2>`s, and no pair, rate or price | Pass |
| R-4 / AC-4 (TST-022) | The exporter reads only DEC-9 tables plus public `study` rows | Leak test, parametrized private/public: markers are distinctive (`ZQX-*`, `0.0003217`, `8.9e-05`, `0.000713`, `0.123456789`) and asserted present in `iterdump()` before export; decisions, positions and trades are asserted to be more than 0; a verdict is inserted; there is a private study marker; every file under DIR is scanned (`rglob`); asset `AAA` is absent. M2 and M15 killed | Pass |
| R-5 / AC-5 | `publishing.py` imports `source_status`, `storage.db` and `times` only; `source_status.py` imports `ingestion.service`, `status`, `storage.db` and `times` | Import-closure check: `polyquack.{ingestion.*, publishing, source_status, status, storage.db, times}`, with no evaluation or dashboard module. The `sqlite3` authorizer test captures every `SQLITE_READ` (including the empty-column reads of `count(*)`/`EXISTS`) during `export_site`; the allowed set is exactly the DEC-9 tables plus `study`, `sqlite_master` and `sqlite_schema`. M1 and M17 killed | Pass |
| R-6 / AC-6 | `html.escape` on every interpolated text: `publishing.py:60,66,98,110,124-131`; renderer only emits `<h*>`/`<p>` | `test_ac6_*` pass; M4, M5, M6, M7 and M20 killed. `state` is a fixed literal | Pass |
| R-7 / AC-7 | `dashboard.py` changes imports only and calls `gather_sources`/`SOURCE_KIND_OF_GAP` | No existing test was modified; 387 passed; `render_page` output is byte-identical between the base (`git archive 3d84e7c`) and the change, over 4 pages (fresh, stale +20 min, +3 h, asset filter) with gaps and hostile causes; M14 (`>`→`>=` in the shared stale rule) killed by `test_dashboard.py` | Pass |
| R-8 / AC-8 (TST-023) | No token or credential added; the README procedure needs no token on the VM | `gitleaks detect --no-git --source . --redact --no-banner`: no leaks found | Pass |
| DEC-9 read-only (contract) | `cli.py:97` `read_only=True` → `PRAGMA query_only = ON` | `test_the_export_command_opens_the_database_read_only`; M12 killed | Pass |

## Automated Checks
| Command / Check | Result | Covers | Evidence / Notes |
|---|---|---|---|
| `uv run mypy --strict src tests` | Pass | types | "Success: no issues found in 55 source files" |
| `uv run ruff check src tests` | Pass | lint | "All checks passed!" |
| `uv run ruff format --check src tests` | Pass | format | "56 files already formatted" |
| `uv run pytest` | Pass | whole suite | Pass 2: "397 passed in 140.75s" (387 + 10) |
| `gitleaks detect --no-git --source . --redact --no-banner` | Pass | AC-8 | "no leaks found" (~297 MB scanned) |
| Dashboard byte comparison (scratch, base vs change) | Pass | R-7 | `cmp` identical |
| Import closure of `polyquack.publishing` | Pass | R-5 | no `polyquack.evaluation*` / `polyquack.dashboard*` |
| `uv build --wheel --out-dir <scratch>` | Pass | packaging | wheel contains `polyquack/site/methodology.md`; repository status unchanged |
| Manual CLI failure paths (scratch DB) | Pass | F-2 paths | exits 2/2/2/2/1 as designed; a non-UTF-8 study file raises an uncaught `UnicodeDecodeError`, the same as `preregister` |

## QA
1. Seeded the leak world (`_marked_world`) in a scratch DB and exported it.
Expected: methodology, 6 status rows, no method data, no pair.
Actual: 6 methodology `<h2>` sections, "Ingestion status" with 6 rows showing platform, kind, time and state only, and "No public studies yet."; no marker and no `AAA`.
2. Ran a CLI export on a DB whose `study` table was dropped.
Expected: read-only, no schema applied.
Actual: exit 0, and the `study` table is still absent afterwards.
3. Methodology review (`src/polyquack/site/methodology.md`).
Expected: no variant parameter value, no pair list.
Actual: the only numbers are "28 days" and "10%", fixed product constants enforced for every variant and public in `prd.md` (PD-009, BR-009) and `README.md:91-96`. No entry, exit, window, top_k, lookback, hour or decision-minute value and no pair symbol. Note for the author's approval: the "What is published" paragraph says "The rules … are not published", while "How a method is tested" describes the shape of E1's rule (entry/exit/reverse on a trailing average spread), as DEC-6 allows.
4. README publication procedure.
Expected: no token on the VM; nothing but the page reaches `gh-pages`.
Actual: `git worktree add --orphan -b gh-pages ../polyquack-pages` is valid on git 2.53; the orphan worktree starts empty and only `index.html` is added and pushed; `scp` copies only `index.html`; no credential appears.
Not run: VM QA (export on the VM, timing ASM-1, grep for the real values), the author's methodology approval, the Pages setup (ASM-2), the publication.

## Ownership and Scope
| Workstream | Assigned Write Set | Actual Files | Compliant? |
|---|---|---|---:|
| Single writer | `cli.py`, `schema.sql`, new exporter module, new source-status module, `dashboard.py` (imports only), `site/methodology.md`, `tests/**`, `README.md`, the listed canonical docs | Exactly those; no change to `pyproject.toml`, `uv.lock`, `deploy/`, ingestion, evaluation, or existing tables | Yes |

## Contract / Integration Review
- Frozen contract fidelity: DEC-8 to DEC-12 implemented as written. DEC-9 holds by inspection: only `DIR/index.html` is written, the open is read-only, and the table allow-list is enforced by the authorizer test; the read-only part lacks a test (F-1). DEC-11 holds: no pair, instrument id, rate or price is rendered; `latest_readings` reads the rate and price columns but only the time is used. Residual risk, not a finding: gap causes are free-text exception reprs from ingestion (`ingestion/service.py:258,320`); they are escaped, but their real content on the VM was not inspected.
- Integration gate: the CLI is wired for `study`, `visibility` and `export`; existing commands behave as at the base.
- Generated/migration/project/lockfile review: additive `CREATE TABLE IF NOT EXISTS study`; no lockfile or pyproject change; the methodology is packaged by `uv_build` by default.
- Other repositories: GitHub Pages on `sue-btis/PolyQuack` is assigned to VM QA by the spec; not verified here.

## Quality Metrics
- Changed-line coverage (no repository tool; `sys.settrace` script over `test_public_view.py` + `test_dashboard.py`): `publishing.py` 84/85 (missed :47), `source_status.py` 50/50; new CLI lines missed: :102-104, :177, :185. Roughly 96% of the changed executable lines.
- Changed-branch coverage: no tool. By hand, 4 new failure branches are untested (F-2), below the 90% reference.
- Mutation pass 2 (manual, fresh scratch copy): 8 written / 8 killed — M12 read-only dropped; M21 `except OSError` neutralized; M22 extra-argument rejection removed; M23 visibility usage check removed and M23b-d (each clause dropped); M24 `ValueError` check removed. Cumulative 27 of 28 distinct mutants killed; the pass-1 survivor M12 is now killed.
- Mutation pass 1 (manual, scratch copy): 20 written / 19 killed / 0 equivalent / 1 survived (M12 → F-1). Killed: M1 exporter reads `method`, M2 renders method names, M3 private studies exported, M4–M7 and M20 escaping removed, M8 and M18 visibility `WHERE` ignored, M9 study default `public`, M10 re-save resets visibility, M11 extra file written, M13 missing-table check inverted, M14 stale `>`→`>=`, M15 asset symbols rendered, M16 funding rate rendered, M17 exporter imports the dashboard, M19 unknown name reports success.
- Flaky/skipped tests affecting scope: none observed.

## Accepted Limitations
| ID | Finding | Accepted by | Date | Follow-up |
|---|---|---|---|---|

## Canonical Design Synchronization
| Artifact | Expected | Observed | Status |
|---|---|---|---|
| `architecture.dsl` | on-demand CLI exporter; author copies and publishes from a computer; exporter reads ingestion tables and public studies; CLI writes visibility and studies | lines 18, 26-29 updated; the exporter → hosting relationship was removed | Pass |
| ADR-005 | amendment note only (DEC-2, DEC-3, DEC-7) | note appended; decision text unchanged | Pass |
| `prd.md` | PD-019 decision for this version, still Open; SC-006 pending | as expected | Pass |
| `review.md` F-011 | resolved by this change | `RESOLVED`; acceptance pending the author | Pass |
| `domain.md` | Methodology and Study terms; exporter boundary in the Publishing rule | added | Pass |
| `schema.dbml` vs `schema.sql` | `study` matches | id pk, title unique not null, content not null, visibility default 'private', updated_at not null | Pass |
| `README.md` | commands, VM export, manual `gh-pages` publication, one-time Pages setup | present | Pass |

## Merge Risk
Low

Reason:
No path in the export reads or renders method data, shown by the table authorizer, the import closure, a leak test covering private and public methods, and the mutation runs. The read-only open and the four failure paths are now pinned by tests that kill every mutant written against them. Everything left before closure is on the author's side: accepting the change, VM QA and the first Pages publication.
