# E1 variant 2 — pair selection by rule — Audit

Status: Ready for specification
Size: medium
Reliability: strict
Audit trigger: strict

## Evidence Facts
| Fact | Evidence |
|---|---|
| Entry point | `src/polyquack/evaluation/runner.py:148-156` (`evaluate`), `:289-294` (`_decide`, `may_open`), `:317-346` (`_plan`); preregistration `src/polyquack/evaluation/preregistration.py:68-100` (`parse_preregistration`), `:103-127` (`preregister`) |
| Covering tests | `tests/test_preregistration.py` (`:23-57` parse and rejections, `:70-118` replace versus next number and freeze trigger, `:137-166` CLI), `tests/test_evaluate.py`, `tests/test_reevaluation.py`, helpers `tests/evalkit.py` (`prereg` `:27-44`, `fund_spread` `:57-63`, `run_hours` `:92-95`, `future_data_violations` `:181`, `export_run` `:234`) |
| Consumers of each altered contract | preregistration JSON / `Preregistration` dataclass (`preregistration.py:20-31`): `runner.py` (`_live_runs`, `_plan`, `reevaluate`), `verdict.py` (horizon, criterion), `render_variants`, tests above; `decision.cause` values (`runner.py:42-45`, free text, `schema.sql:159-162`): `verdict.py`, `status`/`verdict` rendering. Found with grep (`rg -n "parse_preregistration\|Preregistration\|cause" src tests`); no language server |

## Baseline
| Field | Value |
|---|---|
| Repository root | `C:\Users\Josue Escobar\Documents\projects\mine\Polyquack` |
| Branch | `docs/e1-verdict-qa/josueDev` (dev `eb1670d` plus the M04 QA docs, PR pending); the change will work on `feat/e1-pair-selection/josueDev` from `dev` |
| Commit SHA | `2cbab49` (code identical to `dev` `eb1670d`) |
| Working tree | Clean except this change folder |
| Relevant pre-existing changes | E1 variant 1: live run 1 `complete`, verdict `discard` (re-evaluations 5 and 6, 2026-12-08), 0.03% a year against 10%; gross funding ceiling ≈ 288 / 32,000 × 365 / 28 ≈ 11.7% a year |
| Audit date | 2026-12-08 |

## Desired Outcome and Constraints
- Outcome: a variant 2 of E1 with the same rule (moving mean of the spread, entry/exit hysteresis) that may open positions only on the top-K pairs by mean absolute spread over the last L days, the group recomputed once a day; positions in a pair that leaves the group stay open until the normal exit.
- Approved at shaping (author, 2026-12-08): recompute once a day; a pair leaving the group keeps its position until the exit rule (only new opens blocked); same base rule; a pair with less than L days of history cannot enter the group.
- Constraints: variant 1 frozen and unchanged; size, leverage 2x, horizon 28 days and criterion 10% unchanged; variant 2 is judged on new data (live from its registration, verdict by re-evaluation after its horizon), never on the past four weeks; K, L and the daily time preregistered by the author before the first run (CON-006).

## Current Behavior Trace
1. `parse_preregistration` reads known keys only and silently ignores unknown ones (`preregistration.py:68-100`); fixed fields are checked by `_fixed` (`:61-65`).
2. `preregister` replaces the latest variant while `first_run_at` is null, else inserts the next number (`:103-127`); the freeze trigger blocks edits after the first run (`schema.sql:235-240`).
3. `evaluate` starts a live run for every variant without one and evaluates every in-progress live run (`runner.py:148-207`); variant 1's run is complete, so it is skipped.
4. `_decide` sets `may_open = cutoff != last_instant and not _has_uncovered_leg(...)`; `_plan` turns OPEN into HOLD and REVERSE into CLOSE when opening is barred (`runner.py:289-294`, `:336-339`).
5. `Reader.funding_by_hour` reads one instrument's hourly rates with `source_time <= cutoff` (`readings.py:41-60`); spreads are `pm - hl` on common hours (`runner.py:326-335`).
6. `finish_run` judges gap exclusion (PD-021) on every pair with a non-empty period, regardless of trading; collateral counts opened positions only; `variants_tested` counts variants run (`verdict.py:152-298`).

## Canonical Design Facts
- Variant: any change to the preregistration creates a variant, each one attempt (`domain.md:17-19`, `:67-68`; FR-012 `prd.md:171`, BR-005 `prd.md:280`, CON-006 `prd.md:301`).
- Preregistration content: rules, parameters, metric, horizon, criterion, size, leverage (`domain.md:19`); a selection rule is part of `rules`.
- "Excluded pair" means gap exclusion only (`domain.md:28`, `:77`, PD-021); nothing defines pair selection.
- Verdict only from re-evaluation (`domain.md:20`); re-evaluation must reproduce the run (NFR-007, `domain.md:76`).

## Contradictions and Risks
- R-1 (safety): unknown keys are ignored, so a `pair_selection` field preregistered on the current deployed code would run variant 2 without the filter, silently.
- R-2 (no future data): the ranking must read with a cutoff at the daily instant, over the L×24 hours before it.
- R-3 (reproducibility): recomputing the group from stored readings with a pure function of the cutoff keeps live and re-evaluation consistent with the existing rules; a funding reading recovered later can change a past day's group in a re-evaluation exactly as it can change past decisions today (reads bound by `source_time`).
- R-4 (ties): equal means need a deterministic tiebreak.
- R-5 (vocabulary): "excluded" is taken by PD-021; the selection must use another word ("selected", "group").
- R-6 (report): pairs never selected are still judged for gap exclusion and may appear in `excluded_pair`; totals are unaffected.
- R-7 (`data_until`): the ranking reads must not move a decision's `data_until`; a separate Reader for the ranking avoids it.

## Author Decisions (2026-12-08)
- Recompute once a day; positions of a pair that leaves the group keep running until the exit rule, only new opens are blocked; the same base rule; a pair with less than L full days of history cannot enter the group.

Defaults proposed for the spec (not asked): the parser rejects unknown keys (variant 1's stored text has none) and the code is deployed before variant 2 is preregistered; the daily time is an hour of the day (UTC) whose H+21 decision instant recomputes the group, valid until the next one; ties broken by asset symbol; the group of each run and day is stored in a new table for auditing (recomputed identically by a re-evaluation); a barred open is recorded as `hold` with cause `not_selected`; gap exclusion (PD-021) unchanged.

## Candidate Ownership
| Workstream | May Read | Candidate Write Set | Coupling / Conflict Risk |
|---|---|---|---|
| single writer, sequential | all of `src/`, `tests/`, design docs | `src/polyquack/evaluation/{preregistration,readings,runner}.py`, `storage/schema.sql` (one evaluation table), `migration.py` if needed, `README.md`, `tests/**`, `domain.md`, `schema.dbml`, `flows.mmd` | `runner.py` shared with M04 logic |

## Do Not Touch
- Variant 1's preregistration, run and verdict; ingestion code and tables; M04 verdict arithmetic.

## Recommended Next Step
Write the spec.
