# M06 — Static public view without private data

Status: Ready for implementation
Approved by: the author, 2026-12-09, «Apruebo» (includes DEC-8 to DEC-12)
Size: medium
Reliability: critical
Implementation effort: high (critical profile: a published leak cannot be withdrawn)

## Goal
The author runs `polyquack export <dir>` on the VM and gets a static site — the methodology, the ingestion status and the public studies — that contains nothing from any method; the author copies it to a computer and publishes it by hand to the repository's `gh-pages` branch, served by GitHub Pages. The author marks studies and methods public or private with commands; everything is born private.

## Evidence and Current Behavior
See `audit.md` (2026-12-09). Summary:
- Entry point: `src/polyquack/cli.py:101` (`main`; write pattern `_preregister` :53-63; read-only DB-exists dispatch :136-157).
- Covering tests: none for export, studies or visibility; reusable helpers in `tests/conftest.py`, `tests/evalkit.py`, `tests/test_dashboard.py` (`_live_world`).
- Consumers of altered contracts (grep, see audit): the source-status helpers of `dashboard.py` → `dashboard.py`, `tests/test_dashboard.py`; `method.visibility` → none in `src/`.
- `method.visibility` defaults to `'private'` and nothing writes it; `study` is designed (`schema.dbml:271-277`) but not in `schema.sql`; schema changes apply through `CREATE TABLE IF NOT EXISTS` on writable opens (`db.py:62-65`).
- `dashboard.py` imports E1 evaluation code (`dashboard.py:10-20`); its source-status helpers do not need it.

## Scope
Included:
- `study` table; commands to add or update a study and to set the visibility of a method or a study.
- `export <dir>`: one static `index.html` with the methodology, the ingestion status and the public studies.
- An E1-free module for the ingestion source status, shared by the dashboard and the exporter.
- The methodology text, drafted for the author's approval.
- README (commands, export on the VM, manual publication to `gh-pages`, one-time Pages setup) and the canonical amendments below.

Excluded:
- Any publication of method, variant, run or result data, even for a public method (a later change).
- Automatic or scheduled publication, deploy tokens, CI workflows, a custom domain.
- Pair lists, prices, rates or instrument identifiers on the public page.
- Markdown beyond headings and paragraphs; any new dependency.
- Changes to ingestion, evaluation, verdict or the dashboard's output.

## Decisions and Assumptions
Approved by the author (shaping and audit, 2026-12-09):
- DEC-1 (PD-019 for this version): the site publishes the methodology and the ingestion status, plus public studies; E1 stays private.
- DEC-2: publication is manual from the author's computer; no token or credential on the VM.
- DEC-3: the site is generated on demand by a command, not on a schedule.
- DEC-4: a public method publishes nothing in this version; the exporter never reads `method`, `variant`, `run`, `decision`, `pair_group_instant`, `pair_group`, `paper_position`, `paper_trade`, `paper_funding_payment`, `position_measurement`, `excluded_pair` or `verdict`.
- DEC-5: studies are included: `study(id, title, content, visibility default 'private', updated_at)` as designed (`schema.dbml:271-277`), with commands to load them and change visibility; the exporter publishes the title and content of public studies.
- DEC-6: the methodology is drafted from `README.md:54-95` with no parameter value, and the author approves it before the first publication.
- DEC-7: GitHub Pages serves from a `gh-pages` branch holding only the generated site.

Spec decisions (approved with the spec):
- DEC-8: commands:
  - `polyquack study FILE` adds a study from a UTF-8 text file whose first line is `# <title>`; the rest is its content. If a study with that title exists, its content and `updated_at` are replaced and its visibility is kept. A new study is private.
  - `polyquack visibility method|study NAME public|private` sets the visibility of the method with that name or the study with that title; an unknown name fails with a message and exit 1, changing nothing.
  Both open the database for writing, like `preregister`.
- DEC-9: `polyquack export DIR` opens the database read-only, creates `DIR` if needed and writes `DIR/index.html` (and nothing else); a missing `study` table counts as no studies. It reads only ingestion tables (`platform`, `asset`, `instrument`, `instrument_status`, `pair`, `funding_reading`, `book_snapshot`, `price_reading`, `gap`) through the shared source-status module, and `study` rows whose visibility is `public`.
- DEC-10: the methodology lives in the package as `src/polyquack/site/methodology.md`. Methodology and study content are rendered by one minimal renderer: lines starting `# `/`## ` become headings, blank-line-separated blocks become paragraphs, and every piece of text goes through `html.escape`; no raw HTML from content reaches the page.
- DEC-11: the public ingestion status shows, per platform × source kind (funding, book, price): latest reading time, up to date or not (the dashboard's rule), and the gaps of the last 24 h merged as the dashboard does; plus "data as of" and the generation time. No pair, instrument, rate or price.
- DEC-12: the exporter module must not import anything from `polyquack.evaluation` or `polyquack.dashboard`; the source-status helpers move to a new E1-free module that `dashboard.py` imports, leaving the dashboard's output unchanged.

Assumptions:
- ASM-1: the shared source-status queries over the VM database finish in seconds (the dashboard's took 0.26–0.52 s for the whole page); measured in VM QA.
- ASM-2: the author enables GitHub Pages on the `gh-pages` branch once; until then the site is not served. Checked in VM QA.

## Requirements and Acceptance
| ID | Required Behavior | Acceptance |
|---|---|---|
| R-1 | Methods and studies are born private; the author changes their visibility with a command (DEC-8) | AC-1 (plan AC-030): a new study and a newly preregistered method read `private`; `visibility study T public` and `visibility method M public|private` change exactly that row; an unknown name exits 1 and changes nothing |
| R-2 | Studies are added and updated from a file (DEC-8) | AC-2: adding a file creates a private study with that title and content; adding the same title again replaces content and `updated_at` and keeps visibility; a file without a `# ` first line is rejected with exit 1 |
| R-3 | `export DIR` writes one `index.html` with the methodology, the ingestion status and the public studies (DEC-9, DEC-10, DEC-11) | AC-3 (plan AC-031): the page contains the methodology headings, a row per platform × source kind with its latest time and state, "data as of", and the title and content of each public study; private studies are absent; a database without a `study` table exports with no studies |
| R-4 | Nothing from any method reaches the site, whatever its visibility (DEC-4) | AC-4 (plan AC-032, TST-022): with a method (private and, separately, public) seeded with marker values — method name, rule values in the preregistration, a live run with decisions, a position, trades and a verdict — no marker appears in any exported file; a private study's marker is absent too |
| R-5 | The exporter cannot reach method code or tables (DEC-12) | AC-5: importing the exporter module loads no `polyquack.evaluation` or `polyquack.dashboard` module; its SQL names only the tables of DEC-9 |
| R-6 | All text is escaped (DEC-10) | AC-6: hostile text (`<script>`, quotes, `&`) in a study title, study content and a gap cause appears escaped and never as markup |
| R-7 | The dashboard is unchanged by the extraction | AC-7: the full existing suite passes unchanged, including `tests/test_dashboard.py` |
| R-8 | No credentials in the repository | AC-8 (plan AC-033, TST-023): `gitleaks detect --no-git --source . --redact --no-banner` finds nothing; no token or Pages credential is added anywhere |

## Contracts and Risk Controls
- Public output: only `DIR/index.html`; content limited to methodology, DEC-11 status and public studies.
- Leak controls: allow-list of tables (DEC-9) and an import boundary (DEC-12), both tested; marker-based leak test covers private and public methods.
- Schema: additive `study` table; no change to existing tables.
- Read-only export; write commands follow `preregister`'s pattern and error handling.

## Canonical Design Impact
- Manifest: `docs/spec/manifest.yaml`
- Update:
  - `docs/design/architecture/architecture.dsl`: exporter is an on-demand CLI command on the VM; the author publishes the generated site to the static hosting from a computer; the exporter reads ingestion tables, the packaged methodology and public studies; the CLI writes visibility and studies.
  - `docs/design/architecture/adr/ADR-005-dashboard-and-public-view.md`: an amendment note recording DEC-2, DEC-3 and DEC-7 (the decision itself, Option B, stands).
  - `docs/product/prd.md`: PD-019 records the author's decision for this version (DEC-1, DEC-4) and stays open for later studies and method results; SC-006 noted as pending a published study.
  - `docs/design/review.md`: F-011 resolved by this change (writer of visibility and studies; unflagged data the exporter may read).
  - `docs/design/domain.md`: Methodology and Study terms if missing; the Publishing rule's exporter boundary.
  - `docs/design/data/schema.dbml`: `study` matches the implemented table.
  - `README.md`.
- Preserve: ADR-005's decision, FR-031 to FR-033, the dashboard.
- Operational baseline: unchanged (no standing service, no secret).
- Design increment: none (static hosting and exporter already in `architecture.dsl:11,18`; no new secret or host the system calls).

## Other Repositories
- GitHub repository settings (`sue-btis/PolyQuack`): Pages enabled from `gh-pages`, by the author; verified in VM QA by loading the published URL.

## Quality Obligations
- Tests first with red evidence for R-1 to R-6; the leak test (R-4) and the import/table boundary test (R-5) are mandatory.
- Manual mutations: exporter reads a method table; a private study exported; visibility default changed to public; escaping removed from the renderer; the stale rule shared incorrectly; `visibility` changes the wrong row.
- Static/build: `uv run mypy --strict src tests`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run pytest`, `gitleaks detect --no-git --source . --redact --no-banner`.
- Methodology approval: the author reads `src/polyquack/site/methodology.md` and approves it before the first publication.
- VM QA (`vm-qa-log.md`): deploy; `export` on the VM; copy to the author's computer; grep the exported file for the real E1 values and the variant 2 parameters (none found); publish to `gh-pages`; Pages serves it.

## Done When
On the VM, `sudo -u polyquack env POLYQUACK_DB=/var/lib/polyquack/polyquack.db /opt/polyquack/app/.venv/bin/polyquack export /tmp/polyquack-site` writes `index.html`; after the author copies it and pushes it to `gh-pages`, `https://sue-btis.github.io/PolyQuack/` shows the approved methodology and the ingestion status and no E1 content; tests (including the leak test) and static gates pass.

## Change Surface
- Expected edits: `src/polyquack/cli.py`; `src/polyquack/storage/schema.sql` (`study`); new exporter module; new shared source-status module; `src/polyquack/dashboard.py` (import the shared module only); `src/polyquack/site/methodology.md`; `tests/**`; `README.md`; the canonical docs listed above. Packaging config only if the methodology file is not included in the build by default.
- Do not touch: ingestion, evaluation, verdict, existing tables, `deploy/`, any credential or CI configuration.

## Triggered Artifacts
| Artifact | Fired? | Reason |
|---|---|---|
| audit.md | Yes | reliability `critical` |
| plan.md | No | one writer |
| execution.md | Yes | implemented by a subagent and verified by another; VM QA and publication follow |

## Stop Conditions
- A requirement needs reading any method, variant, run or result table.
- The extraction would change the dashboard's output.
- Publication would need a token or credential on the VM or in the repository.
- The methodology would need a parameter value to be understood.
