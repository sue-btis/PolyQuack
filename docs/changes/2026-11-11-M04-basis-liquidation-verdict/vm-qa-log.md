# M04 — VM QA log

VM `duma-sidon`. The author ran the commands on the VM and pasted their outputs into the session; excerpts below are copied from them.

## Deploy (commit `24b5532`), 2026-11-17
- Checkout switched to `feat/basis-liquidation-verdict/josueDev`, `uv sync --no-dev`; ingestion not restarted (its code did not change). Backup `.backup /var/lib/polyquack/pre-m04.db` taken before the re-evaluation.
- The 18:22 UTC timer run already used the M04 code: `run` 1 shows `live|in_progress|2026-11-17T18:22:00.000Z` (`measured_from` = the minute after its last decision, F-6), so the migration added `measured_from` (and `loss`, and the new tables) without error.
- A manual `evaluate` at 18:50: `0 runs started, 0 decisions, 0 deferred` (no decision instant due); `position_measurement`: 0 rows, as minutes are measured only before a due decision.
- Disk: `/` 293G, 211G used, 67G available (77%).

## Partial re-evaluation of variant 1, 2026-11-17
- `time … polyquack reevaluate 1`: `Re-evaluation run 2: in_progress, 7258 decisions, 0 deferred`, `real 12m26.333s`.
- Runs: `1|live|in_progress|7258`, `2|reevaluation|in_progress|7258` (191 decision hours × 38 pairs); positions: `live|41`, `reevaluation|41`; `position_measurement`: 134630 rows (all from the re-evaluation at that point).
- Ingestion during the re-evaluation: no `gap` row starting at or after 2026-11-17T18:50.
- ASM-2: 8 days took 12 min 26 s; by linear extrapolation (not measured) 28 days take about 45 minutes, above the spec's 15 minutes. Ingestion lost no minute. Accepted by the author as a limitation (verification L-3); optimization (profiling, possibly an index) goes to the database-growth change.

## E1 verdict, 2026-12-08
Run by the author on the VM with the session of `docs/changes/2026-11-18-snapshot-index-storage-capacity/` (dev at that point included M04, the snapshot index and the stale-book gap fix); summary relayed by that session and pasted by the author.
- Horizon: run 1 (live) `complete`, 2026-11-09T22:21 → 2026-12-07T22:21.
- Run 4, `reevaluate 1` with ingestion running: `in_progress`, 24268 decisions, 4 deferred by `database is locked`, 12 min 18 s; no verdict.
- Ingestion service and evaluation timer stopped from 15:53:47 to 16:05:32 UTC to avoid lock contention (about 12 minutes of ingestion not collected).
- Run 5: `complete`, 25536 decisions (672 hours × 38 pairs), 0 deferred, 7 min 35 s. Run 6: `complete`, 25536 decisions, 0 deferred, 1 min 41 s.
- Verdict (runs 5 and 6 identical except `issued_at`): **discard**; annual return on collateral 0.03%; maximum collateral 32,000 USD; net 0.62 USD = funding 287.92 − fees 200.20 − slippage 50.19 + basis −36.91 − liquidations 0; 0 uncredited payments; 0 unclosed positions; 0 excluded pairs; 1 variant tested.
- Runs 5 versus 6: decisions 0 differences both ways; trades 480/480 with fees 200.199583, slippage 50.189204 and loss 0 in both; verdict and exclusions 0 differences (funding payments and measurements compared afterwards, below).
- Backups: `pre-verdict.db` was not taken (`.backup` kept restarting while ingestion wrote and was cancelled); book and price gaps at 15:00–15:04 on 2026-12-08 happened during that attempt, cause not proven. `pre-dev.db` has a `-journal` beside it and is probably incomplete.

- Runs 5 versus 6, compared by pair and opening time (ids differ per run) with `EXCEPT` both ways: funding payments (pair, opening, platform, source time, amount) `0|0`; per-minute measurements (pair, opening, minute, basis, basis change, both distances) `0|0`. With the comparisons above, the two re-evaluations are identical (AC-7).

## Not reported
- Live-run measurements from `measured_from` on.
