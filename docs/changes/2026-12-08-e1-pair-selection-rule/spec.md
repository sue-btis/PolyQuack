# E1 variant 2 — pair selection by rule

Status: Ready for implementation
Approved by: the author, 2026-12-08, «Apruebo» (includes DEC-5 to DEC-11)
Size: medium
Reliability: strict
Implementation effort: medium
Parent: none (builds on `docs/changes/2026-11-11-M04-basis-liquidation-verdict/`, accepted 2026-12-08)

## Goal
A variant of E1 can preregister a pair-selection rule: each day, at a preregistered hour, the pairs are ranked by mean absolute funding spread over the last L days and only the top K may open positions until the next day; positions already open in a pair that leaves the group continue under the normal E1 rule. Variant 1, without the rule, keeps working exactly as before.

## Evidence and Current Behavior
See `audit.md` (2026-12-08). Summary:
- Entry points `src/polyquack/evaluation/preregistration.py:68-127`, `runner.py:289-346` (`_decide`, `_plan`, `may_open`).
- Covering tests `tests/test_preregistration.py`, `tests/test_evaluate.py`, `tests/test_reevaluation.py`, helpers `tests/evalkit.py`.
- Consumers of altered contracts: audit Evidence Facts (grep).
- Unknown preregistration keys are ignored today; opens are already barred through `may_open` (M04 F-4/F-8).

## Scope
Included:
- Optional `rules.pair_selection` in the preregistration; strict parsing (unknown keys rejected).
- Daily group computation, its storage, and the open bar for pairs outside the group.
- Docs and README.

Excluded:
- Any change to variant 1 or its records; size, leverage, horizon or criterion; maker orders; leverage changes; ingestion.
- Choosing K, L and the hour: the author preregisters them (CON-006).

## Decisions and Assumptions
Approved by the author (shaping and `audit.md`, 2026-12-08):
- DEC-1: the group is recomputed once a day.
- DEC-2: a pair that leaves the group keeps its open position until E1's exit rule; only new opens (and the open half of a reverse) are barred.
- DEC-3: the base rule is E1's (window, entry, exit) unchanged.
- DEC-4: a pair with fewer than L full days of spreads before the group instant cannot be selected.

Spec decisions (from the audit's proposed defaults; approved with the spec):
- DEC-5 (format): `rules.pair_selection = {"top_k": int ≥ 1, "lookback_days": int ≥ 1, "hour_utc": int 0–23}`, optional; absent means every pair may open (variant 1). The parser rejects any unknown key at any level, so no preregistration can be silently dropped.
- DEC-6 (group instant): the group for day D is computed at the decision instant of `hour_utc` on day D (H+21) and is in force for the decision instants from that one up to, not including, the next day's group instant. A run's decisions before its first group instant use the group computed at the latest group instant before the run's start.
- DEC-7 (ranking): for each pair, the spread per hour is PM rate − HL rate over the hours of the `lookback_days × 24` hours ending at the group hour H (reads with cutoff = the group instant, through a Reader of its own so decisions' `data_until` is unaffected); the score is the mean of the absolute spreads over the hours present; pairs that fail DEC-4 (fewer than `lookback_days × 24` hours with a spread) or are delisted at the group instant are not ranked; ties broken by asset symbol; the top `top_k` are selected.
- DEC-8 (storage): a new evaluation table `pair_group(run_id, group_instant, pair_id, rank, mean_abs_spread)` stores the selected pairs per run and group instant; it is written when first computed and read back afterwards; a re-evaluation computes and stores its own.
- DEC-9 (record): a decision whose open was barred because the pair is outside the group is stored as `hold` (or `close` for a reverse) with cause `not_selected`.
- DEC-10 (vocabulary): "selected"/"group"; "excluded" stays PD-021's gap exclusion, unchanged.
- DEC-11 (deployment order): the code is deployed to the VM before variant 2 is preregistered.

Decided by the author after verification pass 1 (2026-12-08):
- DEC-12 (computed groups): a new table `pair_group_instant(run_id, group_instant)` holds one row per group computed, even when no pair qualifies; `pair_group` keeps the selected pairs. A group instant with a `pair_group_instant` row is never ranked again in that run, so a day has exactly one group (amends DEC-8).
- DEC-13 (cause precedence): `not_selected` is recorded only when selection is the sole reason the open was barred; when the open is also barred by the last instant or an uncovered leg, the decision records what it records without selection.

Clarified after verification pass 1 (F-1): DEC-7 ranks only pairs that existed at the group instant (`paired_ms <=` the group instant), the same bound decisions use.

Assumptions:
- ASM-1: variant 1's stored preregistration has no unknown key, so strict parsing accepts it; checked by a test on its exact stored text and on the VM before deploy (the implementer parses the stored text from a fixture copied from `tests/evalkit.py` defaults; the VM check is a read of `variant.preregistration` for variant 1).

## Requirements and Acceptance
| ID | Required Behavior | Acceptance |
|---|---|---|
| R-1 | Parsing accepts the DEC-5 field and rejects unknown keys at any level with a clear error | AC-1: valid selection parses; `top_k` 0, `lookback_days` 0, `hour_utc` 24, extra keys and a misspelled `pair_selection` are each rejected; variant 1's text parses to the same values with no selection |
| R-2 | At each group instant the group is computed per DEC-7 and stored per DEC-8 | AC-2: on a seeded multi-pair world the selected pairs and ranks match a hand-computed ranking, including a tie and a pair with fewer than L days |
| R-3 | Outside the group a pair cannot open; a held position in a pair that leaves the group continues and closes under E1's exit rule | AC-3: a pair leaving the group keeps its position until the exit signal; a pair outside the group with an open signal records `hold` / `not_selected`; a reverse outside the group becomes `close` |
| R-4 | No future data: the ranking reads only readings with `source_time <=` the group instant | AC-4: seeding extreme spreads after the group instant changes no group; `future_data_violations` passes |
| R-5 | Reproducibility: a re-evaluation recomputes identical groups and decisions | AC-5: two re-evaluations of a variant with selection give identical exports, groups included |
| R-6 | Variant 1 and runs without selection behave exactly as before | AC-6: the full existing suite passes unchanged |

## Contracts and Risk Controls
- Preregistration JSON: optional `rules.pair_selection` (DEC-5); strict keys.
- Schema: new tables `pair_group` (DEC-8) and `pair_group_instant` (DEC-12); `decision.cause` gains `not_selected`.
- Preserved: variant 1's text and freeze, M04 arithmetic, ingestion.
- Risk: strict parsing must not reject variant 1 (ASM-1); deployment before preregistration (DEC-11).

## Canonical Design Impact
- Manifest: `docs/spec/manifest.yaml`
- Update: `docs/design/domain.md` (Preregistration may hold a selection rule; group, selected pair; `not_selected`); `docs/design/data/schema.dbml` (`pair_group`, cause note); `docs/design/ux/flows.mmd` (F-002: group check before opening); `README.md` (the field and the deployment order).
- Preserve: PRD, ADRs, PD-021 exclusion.

## Quality Obligations
- Tests first with red evidence (parser, ranking, open bar, no future data, reproducibility, variant 1 unchanged); manual mutations on DEC-4, DEC-6, DEC-7 (sign, absolute value, window edges, tiebreak), DEC-2 and DEC-9.
- Static/build: `uv run mypy --strict src tests`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run pytest`, `gitleaks detect --no-git --source . --redact --no-banner`.
- VM QA (`vm-qa-log.md`): deploy; read variant 1's stored text parses; the author preregisters variant 2 with K, L and the hour; first group stored; after 28 days, the verdict by re-evaluation (two identical).

## Done When
On the VM, variant 2 is preregistered after deploy, its daily groups are stored and its decisions bar opens outside the group, and after its 28-day horizon two re-evaluations give the same verdict, reporting 2 variants tested; tests and static gates pass.

## Change Surface
- Expected: `src/polyquack/evaluation/{preregistration,readings,runner}.py`, `src/polyquack/storage/schema.sql`, `src/polyquack/evaluation/migration.py` if the table needs it, `README.md`, `tests/**`, the docs above.
- Do not touch: ingestion, `verdict.py` arithmetic, variant 1's records, freeze triggers.

## Triggered Artifacts
| Artifact | Fired? | Reason |
|---|---|---|
| audit.md | Yes | reliability `strict` |
| plan.md | No | one writer |
| execution.md | Yes | implemented by a subagent and verified by another; the VM run and verdict come later |

## Stop Conditions
- Work goes on `feat/e1-pair-selection/josueDev` from `dev` (after the M04 QA PR is merged); no commit without the author's confirmation.
- Variant 1's stored text fails strict parsing.
- The implementation needs to change M04's verdict arithmetic, variant 1's records or ingestion.
