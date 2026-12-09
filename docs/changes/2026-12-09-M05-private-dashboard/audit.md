# M05 — Private dashboard over an SSH tunnel Audit

Status: Ready for specification
Size: medium
Reliability: strict
Audit trigger: strict

## Evidence Facts
| Fact | Evidence |
|---|---|
| Entry point | New command in `src/polyquack/cli.py:101` (`main`, `choices` tuple at :101-115; DB-reading commands guarded at :134-144; read-only open at :151) |
| Covering tests | None for a dashboard. Reusable: `tests/conftest.py` (`db`, `seed_pairs`), `tests/evalkit.py` (`seed_world`, `run_hours`, `fund_spread`, `standard_books`, `seed_prices`); status text covered in `tests/test_service.py:217,236` and `tests/test_lifecycle.py:290-291`; verdict arithmetic in `tests/test_verdict_rules.py`, `tests/test_evaluate.py` |
| Consumers of each altered contract | CLI command set: README command list (`README.md:23-31`). `verdict._position_amounts` (private; may need to become public): only `verdict.py:240`. `status.py` helpers (if refactored to return data): `cli.py:156`, `tests/test_service.py:217,236`, `tests/test_lifecycle.py:290-291` — found with grep `grep -rn "_position_amounts\|render_status\|_target_lines\|_gap_lines" src tests` |

## Baseline
| Field | Value |
|---|---|
| Repository root | `Polyquack/` |
| Branch | `feat/private-dashboard/josueDev` (from `dev`, no upstream) |
| Commit SHA | `2f2416a7d26a80361fc0311f7802956f65ddde58` |
| Working tree | Clean except this change folder |
| Relevant pre-existing changes | None |
| Audit date | 2026-12-09 |

## Desired Outcome and Constraints
- Outcome: the author runs `polyquack dashboard` inside the SSH session that opens the tunnel and sees, in a browser, per-pair E1 state (FR-027), per-source ingestion state with a >15 min warning (FR-028, FR-029), and verdict progress for each in-progress live run plus finished runs' verdicts (FR-030), at most 5 minutes behind the latest stored reading (NFR-009).
- Approved at shaping (author, 2026-12-09): standard library only (`http.server`, server-rendered HTML); on demand, no systemd unit, listening only on 127.0.0.1; FR-030 shows every in-progress live run and the verdicts of finished runs.
- Excluded: the public view and exporter (FR-031 to FR-033, later milestone); any write to the database; ingestion and evaluation behavior.

## Current Behavior Trace
1. `cli.py:main` — fixed `choices`; read commands open `Database(config.db_path, read_only=True)` (`cli.py:151`) after an existence check (`cli.py:142`).
2. `storage/db.py:53-69` — `read_only=True` sets `PRAGMA query_only = ON` and returns before WAL, schema or inserts; the connection uses the default `check_same_thread=True`.
3. `status.py:7-83` — `render_status` returns text: latest funding/book/price per instrument (`_target_lines`, inline SQL mixed with formatting) and gaps of the last 24 h (`_gap_lines`, not filtered on `status='open'`).
4. `evaluation/verdict.py` — `Amounts` (:109-136) and private `_position_amounts` (:172-216) compute the breakdown (funding, fees, slippage, realized basis, liquidations); `annual_return` (:23-24), `max_collateral` (:31-52) are public; verdicts are stored only for re-evaluations (`_insert_verdict`, :273-317); `render_verdict` (:320-379) reads the `verdict` row.
5. No HTTP server, no dashboard, no staleness rule exists in `src/`.

## Relevant Surface
| Path / Area | Role | Evidence | Confidence |
|---|---|---|---|
| `src/polyquack/cli.py` | New `dashboard` command | :101-166 | High |
| `src/polyquack/storage/db.py` | Read-only connection; thread affinity | :53-69 | High |
| `src/polyquack/status.py` | Latest readings and gaps per target (text only) | :7-83 | High |
| `src/polyquack/evaluation/verdict.py` | Net profit breakdown, annual return, collateral, stored verdicts | :23-52, :109-216, :320-379 | High |
| `src/polyquack/evaluation/runner.py` | Live runs (`mode='live' AND status='in_progress'`), `horizon_end_ms` | :90-92, :194-208 | High |
| `src/polyquack/storage/schema.sql` | `decision.funding_spread`, `paper_position`, `paper_trade`, `paper_funding_payment`, `position_measurement` (basis, per-leg liquidation distance per minute), `gap`, `verdict`, `pair_group` | :97-107, :155-248 | High |
| `README.md` | Commands and VM operation | :23-31, :90-125 | High |
| New module (e.g. `src/polyquack/dashboard.py`) and tests | Server, views | — | Medium |

## Actual Problem / Change Location
Purely additive: a new read-only command and module. The data the dashboard needs is stored (spreads per decided hour, positions, trades, payments, per-minute basis and liquidation distance, gaps, verdicts). Two pieces of existing logic are not reusable as they stand: `status.py` mixes queries with text formatting, and the breakdown arithmetic is the private `_position_amounts`. Reusing them without copying rules needs a small refactor of each (return data; make the function public), which touches the covering tests listed above only if signatures change.

## Contracts and Boundaries
| Contract / Boundary | Current Shape | Consumers | Change Risk |
|---|---|---|---|
| Listening address | None today | AC-025, TST-019 | High: binding anything other than 127.0.0.1 exposes private positions on the LAN |
| CLI command set | Fixed `choices` tuple | README | Low |
| `verdict._position_amounts` | Private | `verdict.py:240` | Low if made public unchanged |
| `status.py` helpers | Private, text output | `cli.py:156`, two test files | Medium if refactored; `render_status` output must stay identical |
| SQLite read path | `query_only`, WAL on the writer side | Ingestion and evaluation writers | Low: WAL readers do not block the writer; no write possible |
| Thread affinity | `check_same_thread=True` | — | Medium: `ThreadingHTTPServer` with a shared `Database` raises `ProgrammingError` |

## Tests and Validation
| Test / Command | Covers | Gap | Prerequisite |
|---|---|---|---|
| `uv run pytest` | Existing behavior (292 + 28 tests at `dev`) | No dashboard tests | none |
| `uv run mypy --strict src tests`, `ruff check`, `ruff format --check`, `gitleaks detect --no-git --source . --redact --no-banner` | Gates | — | gitleaks installed |
| New TST-019 | Server bound to 127.0.0.1 | — | Bind to `("127.0.0.1", 0)` and assert `server_address`, or assert the constant |
| New TST-020 | Gap renders as "no data", not 0 | — | Seed a NULL basis / missing funding hour |
| New TST-021 | Displayed "data as of" vs latest stored reading | — | Seeded readings with a fixed clock |
| VM QA | Screenshots with real data through the tunnel | — | Author runs the tunnel |

## Candidate Ownership
| Workstream | May Read | Candidate Write Set | Coupling / Conflict Risk |
|---|---|---|---|
| Single writer | `src/**`, `tests/**`, docs | `src/polyquack/cli.py`, new `src/polyquack/dashboard.py` (or a package), `src/polyquack/status.py` and `evaluation/verdict.py` only for reuse refactors, `tests/**`, `README.md`, `docs/design/architecture/architecture.dsl`, `docs/design/domain.md` (glossary terms decided below), `docs/design/ux/flows.mmd` (optional dashboard flow) | Low; sequential |

## Integration and Generated-File Hotspots
| File / Area | Why Shared | Required Control |
|---|---|---|
| `pyproject.toml`, `uv.lock` | Dependencies | Must not change (standard library only) |
| `status.py` | Shared by `status` command | `render_status` output byte-identical; existing tests unchanged |
| `verdict.py` | Verdict arithmetic | No change to arithmetic; only visibility |

## Supported Options
| Option | Evidence | Pros | Cons | Approval Status |
|---|---|---|---|---|
| Single-threaded `http.server.HTTPServer`, one read-only `Database` per request | `db.py:53-69`, single user (CON-002) | No thread issue; fresh read each load (NFR-009) | One request at a time (fine for one user) | Not approved |
| `ThreadingHTTPServer` with a per-request `Database` | same | Parallel requests | More moving parts for no current need | Not approved |
| Expose `_position_amounts` as public and call it per open/closed position | `verdict.py:172-216` | One breakdown rule | Unclosed legs add no basis (`verdict.py:197`), so open positions show realized amounts only | Not approved |
| Refactor `status.py` into data-returning queries used by both the text and the dashboard | `status.py:27-83` | No duplicated staleness/gap queries | Touches a shared module | Not approved |
| Fixed port constant plus optional `--port` | `cli.py:122` (only `--days` exists) | Simple | New option | Not approved |

## Material Decisions Needed
| ID | Decision | Why It Matters | Supported Options | Blocking? |
|---|---|---|---|---|
| DEC-Q1 | What "cumulative spread" is (FR-027) | Undefined in `domain.md` (only per-hour spread at :15) and in code | (a) sum of `decision.funding_spread` for the pair since the run started; (b) since the current position opened; (c) E1's moving mean over `window_hours` | Yes |
| DEC-Q2 | What single "distance to liquidation" FR-027 shows | Code stores one per leg (`schema.sql:223-224`) | (a) the smaller of the two legs (the closest to liquidation); (b) both legs | Yes |
| DEC-Q3 | What a "source" is for FR-028/FR-029, and how the 15-minute rule applies to hourly funding | Code has per-leg `Target`s and three kinds; funding arrives once an hour, so ">15 min without data" would fire constantly | (a) source = platform × kind; book and price warn after 15 min without a minute; funding warns when the expected hour is more than 15 min late (matches the ingestion funding deadline, `ingestion/service.py:26`); (b) per pair-leg | Yes |
| DEC-Q4 | Interim "cumulative annual net return" for an in-progress live run (FR-030) | The verdict annualizes over `horizon_days` (`verdict.py:23-24, :292`) and is issued only by re-evaluation | (a) annualize over elapsed days, labeled as an estimate of the live run; (b) annualize over the full horizon (equals the final formula on partial data, understated early) | Yes |
| DEC-Q5 | Value of open positions in the interim net | `_position_amounts` adds basis only for closed legs (`verdict.py:196-197`) | (a) realized amounts plus funding received, open basis shown separately from `position_measurement`; (b) mark open legs to market | Yes |

## Assumptions
| ID | Assumption | Validation | Stop If False |
|---|---|---|---|
| ASM-1 | The `polyquack` user can open the database read-only while ingestion writes (WAL) without causing deferred writes | Test with a writer thread (pattern in `tests/test_concurrency.py`); VM QA during ingestion | Yes |
| ASM-2 | Per-request queries over 38 pairs answer well under NFR-009 on a ~2 GB database | Time a page load on the VM | No (ADR-002:70 tripwire: review storage) |

## Contradictions and Risks
- `architecture.dsl:28` labels the author → dashboard relation "HTTPS over SSH"; with the approved design it is HTTP inside an SSH tunnel (ADR-005:36 only says "through an SSH tunnel"). Wording; update the DSL.
- FR-027 "cumulative spread" and the single "distance to liquidation" are not defined in `domain.md` (DEC-Q1, DEC-Q2); UX-003 requires domain language (`plan.md:342`, review F-015 → `domain.md`).
- FR-028 "open gaps": only funding gaps are born `open`; book and price gaps are born `final` (`domain.md:62`). The dashboard should say which gaps it lists.
- FR-030's "28" and "10%" are per-variant preregistration values (`runner.py:204`, `verdict.py:293`); do not hard-code them.
- No dashboard flow in `docs/design/ux/flows.mmd`.

## Do Not Touch
- Ingestion and evaluation behavior; `verdict.py` arithmetic; schema; `pyproject.toml` / `uv.lock`; `render_status` output.

## Decisions Obtained (author, 2026-12-09)
- DEC-Q1: cumulative spread = E1's moving mean of the spread over the variant's `window_hours` (the figure the rule decides on).
- DEC-Q2: distance to liquidation = the smaller of the two legs' distances.
- DEC-Q3: source = platform × kind; book and price warn after 15 minutes without a new minute; funding warns when the expected hour is more than 15 minutes late.
- DEC-Q4/DEC-Q5: an in-progress live run's annual net return is annualized over elapsed days and labeled as an estimate; net = realized amounts plus funding received (the verdict's breakdown rule); open-leg basis shown separately from `position_measurement`.

## Recommended Next Step
`writing-change-spec`.
