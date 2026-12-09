# M06 — Static public view without private data Audit

Status: Ready for specification
Size: medium
Reliability: critical
Audit trigger: critical (publication is irreversible; private method data must never reach the site)

## Evidence Facts
| Fact | Evidence |
|---|---|
| Entry point | New commands in `src/polyquack/cli.py` (`choices` tuple :104-117; single positional `file` :118-123; write pattern `_preregister` :53-63; read-only DB-exists tuple :136-147) |
| Covering tests | None for export or visibility. Reusable: `tests/conftest.py` (`db` :31, `seed_pairs` :66), `tests/evalkit.py` (`prereg_text` :43 with overrides for marker values, `seed_world` :47, `run_hours` :92), `tests/test_dashboard.py` (`_live_world` :59-71 seeds a live run with a position; source tests :188-216, :224, :509) |
| Consumers of each altered contract | Source-status helpers in `dashboard.py` (`Source` :41, `_is_stale` :109, `_sources` :118, `_source_row` :309, `_moment` :279, `_text` :259, `NO_DATA` :31) if moved to a shared module: `dashboard.py` itself and `tests/test_dashboard.py`; `method.visibility`: no reader or writer in `src/` — found with grep `grep -rn "visibility\|_sources\|_is_stale\|_source_row" src tests` |

## Baseline
| Field | Value |
|---|---|
| Repository root | `Polyquack/` |
| Branch | `feat/public-view/josueDev` (from `dev` `3d84e7c`, no upstream) |
| Commit SHA | `3d84e7c` |
| Working tree | Clean except this change folder |
| Relevant pre-existing changes | None |
| Audit date | 2026-12-09 |

## Desired Outcome and Constraints
- Outcome: `polyquack export <dir>` writes a static site with the methodology and the ingestion status, and nothing from any private method; the author publishes it by hand to GitHub Pages.
- Approved at shaping (author, 2026-12-09): first version publishes only the methodology and the ingestion status (PD-019 for this version), E1 stays private; manual publication from the author's computer, no token on the VM; generated on demand.
- Required by plan M06 regardless: every method or study is born private and the author changes it with a command (AC-030); no credentials in the repository (AC-033).

## Current Behavior Trace
1. `method.visibility text NOT NULL DEFAULT 'private'` (`schema.sql:128-132`); methods are created only by `preregister` (`preregistration.py:159`), so every method is born private. Nothing reads or writes visibility.
2. No `study` table in `schema.sql`; the design defines `study(id, title, content, visibility default 'private', updated_at)` (`schema.dbml:271-277`).
3. Schema changes apply by `executescript(schema.sql)` (`CREATE TABLE IF NOT EXISTS`) on every writable open (`db.py:62-65`); a read-only open skips it (`db.py:59-61`), so a read-only `export` would not create `study`.
4. Ingestion status for a page exists in `dashboard.py` (`_sources` etc.), whose helpers are E1-free but live in a module that imports `evaluation.readings`, `runner` and `verdict` (`dashboard.py:10-20`). `status.py` and `completeness.py` import only `storage.db` and `times`.
5. No exporter, template, site folder, Pages config or workflow exists. GitHub (read-only check, 2026-12-09): repository public, `has_pages: false`, branches `dev` and `master`, default `master`.

## Relevant Surface
| Path / Area | Role | Evidence | Confidence |
|---|---|---|---|
| `src/polyquack/cli.py` | `export`, visibility and study commands | :53-63, :104-147 | High |
| `src/polyquack/storage/schema.sql` | add `study` | :128-142 | High |
| `src/polyquack/dashboard.py` | source-status helpers to share | :31-41, :109-150, :259-309 | High |
| `src/polyquack/status.py` | `latest_readings`, `recent_gaps` | :50, :71 | High |
| New exporter module and site template | generation | — | Medium |
| New methodology text | published content | no methodology text exists; nearest: `README.md:54-95` (E1 mechanics, field names, no values) | Medium |
| `README.md` | commands, VM export, manual publish | :23-39, :97-130 | High |
| `docs/design/architecture/architecture.dsl`, ADR-005, `docs/product/prd.md` (PD-019, SC-006), `docs/design/review.md` (F-011) | canonical amendments | see Contradictions | High |

## Contracts and Boundaries
| Contract / Boundary | Current Shape | Consumers | Change Risk |
|---|---|---|---|
| Public site content | none | the internet | High: irreversible once published |
| Tables the exporter may read | n/a | exporter | High: must exclude `method`, `variant`, `run`, `decision`, `pair_group_instant`, `pair_group`, `paper_position`, `paper_trade`, `paper_funding_payment`, `position_measurement`, `excluded_pair`, `verdict` (`schema.sql:128-248`) |
| Ingestion tables | `platform`, `asset`, `instrument`, `instrument_status`, `instrument_parameters`, `pair`, `fee_schedule`, `funding_reading`, `book_snapshot`, `price_reading`, `gap` (`schema.sql:3-107`) | ingestion, dashboard, status | Low: no table mixes ingestion and method data |
| `study` table | missing | new commands, exporter | Medium: additive, `IF NOT EXISTS` |
| Module boundary | `dashboard.py` imports E1 code | — | Medium: the exporter must not import E1 code |

## Tests and Validation
| Test / Command | Covers | Gap | Prerequisite |
|---|---|---|---|
| `uv run pytest`, mypy, ruff, format | existing 364 | no export tests | — |
| TST-022 leak test | a private method seeded with marker values (method name, rule values, positions) appears in no exported file | new | seed via `prereg_text(rules=…)` and `_live_world` pattern |
| TST-023 | no credentials in the repository | `gitleaks detect --no-git --source .` exists as a dev step (`README.md:16`) | gitleaks installed |
| AC-030 | new method/study private; command changes it | new | — |

## Candidate Ownership
| Workstream | May Read | Candidate Write Set | Coupling / Conflict Risk |
|---|---|---|---|
| Single writer | `src/**`, `tests/**`, docs | `cli.py`; `schema.sql` (`study`); new exporter module and template; a shared ingestion-status module extracted from `dashboard.py` (and `dashboard.py` to import it); `tests/**`; `README.md`; methodology text; canonical docs listed above | Low; sequential |

## Integration and Generated-File Hotspots
| File / Area | Why Shared | Required Control |
|---|---|---|
| `dashboard.py` | source helpers move out | dashboard output byte-identical; its tests unchanged |
| `schema.sql` | applied on every writable open on the VM | additive `CREATE TABLE IF NOT EXISTS` only |
| Generated site folder | must not be committed to source branches | export outside the checkout, or ignore it |

## Supported Options
| Option | Evidence | Pros | Cons | Approval Status |
|---|---|---|---|---|
| Exporter reads only ingestion tables plus public `study` rows, never any method/variant/run table, even for a public method | leak surface above; E1 private | FR-033 holds by construction; leak test is simple | publishing method results needs a later change | Not approved |
| Move source-status helpers to a new E1-free module used by dashboard and exporter | `dashboard.py:10-20` | exporter never imports E1 code | touches `dashboard.py` | Not approved |
| Methodology as a reviewed text file in the repo, rendered escaped | no existing text; `README.md:54-95` | author controls every public word; no new dependency | must be written | Not approved |
| `export` opens read-only and treats a missing `study` table as no studies | `db.py:59-61` | export never writes | one existence check | Not approved |
| Pages from a dedicated `gh-pages` branch holding only the generated site | `has_pages: false`; default branch `master` | source branches stay clean; publish = replace that branch's files | author sets Pages once | Not approved |
| Pages from `/docs` on `master` | — | no extra branch | generated files mixed with design docs | Not approved |

## Material Decisions Needed
| ID | Decision | Why It Matters | Supported Options | Blocking? |
|---|---|---|---|---|
| DEC-Q1 | What a public method publishes in this version | Visibility of a method exists (FR-031) but publishing a method's results is undefined; E1 stays private | (a) nothing: the visibility command exists, the exporter never reads method data in this version; (b) build method-result pages now | Yes |
| DEC-Q2 | Studies in this version | AC-030 needs studies born private with a command; F-011 needs a writer; no study exists yet | (a) add `study` and its commands; the exporter publishes public studies' title and content (zero today); (b) defer studies to a later change | Yes |
| DEC-Q3 | Who writes the methodology text | It is public prose; nothing exists | (a) drafted from `README.md:54-95` without parameter values, the author approves it before the first publish; (b) the author writes it | Yes |
| DEC-Q4 | Where Pages serves from | Repository settings are the author's | (a) `gh-pages` branch; (b) `/docs` on `master` | No (README procedure only) |

## Assumptions
| ID | Assumption | Validation | Stop If False |
|---|---|---|---|
| ASM-1 | Platform, source kind, latest reading time, stale flag and gap intervals are public under CON-003 | author's PD-019 decision for this version | Yes |
| ASM-2 | Instrument symbols of the ingested pairs may appear publicly (ingestion is public) | ask if the status page lists pairs | Yes if the author objects |

## Contradictions and Risks
- `architecture.dsl:18` ("scheduled task") and ADR-005:27 ("every hour or every day") vs on-demand; `architecture.dsl:27,39` (exporter publishes over HTTPS from the VM) vs manual publication from the author's computer. Amend in this change.
- `architecture.dsl:26` "Reads only what is marked public" vs methodology and ingestion status, which have no flag — this is F-011 (`review.md:282-299`, OPEN): the change must state that the exporter may read ingestion tables and the methodology file, and that the CLI writes visibility and studies.
- `prd.md:365` PD-019 is OPEN; the author's decision covers this version only. `prd.md:332` SC-006 ("at least one published study") stays unmet after this change.
- Private values exist in committed docs (`docs/changes/2026-11-09-M03-…/vm-qa-log.md:8`, `…M04…/audit.md:22`, `…2026-12-08-e1-pair-selection-rule/vm-qa-log.md:4,8`); they are in the public repository already (CON-003 makes code public, not parameters). Out of scope here, but the exporter must never read `docs/`.
- `.gitleaksignore:1-2` refers to a file that does not exist (pre-existing, out of scope).
- `README.md:6` "Current change" points to M03 (pre-existing, stale).

## Do Not Touch
- Ingestion, evaluation and verdict behavior; dashboard output; method/variant/run tables; any credential or deploy configuration on the VM.

## Decisions Obtained (author, 2026-12-09)
- DEC-Q1: a public method publishes nothing in this version; the visibility command exists, and the exporter never reads method, variant or run data.
- DEC-Q2: studies are included: `study` table and commands to load them and change their visibility; the exporter publishes the title and content of public studies (none today).
- DEC-Q3: the methodology text is drafted from `README.md:54-95` without any parameter value, and the author approves it before the first publication.
- DEC-Q4: GitHub Pages serves from a dedicated `gh-pages` branch that holds only the generated site.
- ASM-1/ASM-2 resolved by the spec's minimal surface: the public ingestion status shows platform × source kind (latest reading time, up to date or not, gaps), without listing pairs.

## Recommended Next Step
`writing-change-spec`.
