# E1 variant 2 — VM QA log

## Deploy (commit `472aab1`), 2026-12-08
- Checkout switched to `feat/e1-pair-selection/josueDev`, `uv sync --no-dev`; ingestion not restarted (its code did not change). The backup and switch output was not pasted; the deployed code is confirmed by the parser returning `pair_selection=PairSelection(top_k=5, lookback_days=7, hour_utc=0)`, which the previous code cannot produce.
- ASM-1: variant 1's stored `variant.preregistration` (read on the VM with `sqlite3`) parses with the new strict parser to the same values and `pair_selection=None` (parsed locally with the branch code from the VM's text; the on-VM parse of all variants was not pasted).

## Preregistration of variant 2, 2026-12-08 (after deploy)
- Author's parameters: `top_k` 5, `lookback_days` 7, `hour_utc` 0; window, entry, exit and fixed fields as variant 1 (`window_hours` 24, `entry` 0.00002, `exit` 0.000005).
- First preregistration used `"metric": "net_return_on_collateral"` instead of variant 1's `"annual net return on collateral"` (the field is validated but not used). Before variant 2's first run (`first_run_at` empty) it was preregistered again with variant 1's metric: `Preregistered E1 variant 2 (replaced; it had not run yet)`. The stored texts now differ only in `rules.pair_selection` and whitespace.
- `pair_group_instant` empty before the first run, as expected.

## First runs, read 2026-12-09
- Run 7 (variant 2). Group instants stored: `2026-12-08T00:21:00.000Z` (latest before the run's start) and `2026-12-09T00:21:00.000Z`, five pairs each:
  - 12-08: KAITO 6.09e-05, LDO 4.55e-05, XMR 4.21e-05, LTC 3.69e-05, VVV 3.59e-05.
  - 12-09: KAITO 6.18e-05, LDO 5.22e-05, VVV 4.42e-05, XMR 3.99e-05, VIRTUAL 3.95e-05 (LTC left, VIRTUAL entered).
- Decisions so far: `hold` 528, `hold`/`not_selected` 112, `open` 5, `close` 1 (646 = 38 pairs × 17 hours); no `no_action`, no `reverse`.
- Run 7: `variant_id` 2, `live`, `starts_at` `2026-12-08T22:21:00.000Z`; horizon ends 28 days later, `2027-01-05T22:21Z`.
- Every open, reverse and close checked against the group in force at its hour: opens VVV, KAITO, LDO, XMR (12-08 22:21, group 12-08) and VIRTUAL (12-09 00:21, group 12-09), all in their group; XMR closed at 12-09 11:21 while still in the group. No open outside the group.
- Not yet observed on the VM: a held position in a pair that leaves the group (LTC left on 12-09 but had no position). Covered by `test_ac3_*` in the repository.

## Verdict
- Pending: after the horizon, two re-evaluations with identical verdicts, reporting 2 variants tested. Variant 1's verdict needed ingestion stopped for ~12 min to avoid deferred writes.
