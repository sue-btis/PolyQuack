# M06 — Public view VM QA log

## Deploy and export, 2026-12-09
- The author switched the VM checkout to `feat/public-view/josueDev` (`3b7b7fe`), exported to `/tmp/polyquack-site`, ran the two leak greps (real E1 values and variant 2 parameters; variant 2 group pairs), copied `index.html` to the computer, read it, and published it to a new orphan `gh-pages` branch. The author reported «todo bien»; the command output was not pasted, so the export time (ASM-1) is not recorded.

## Published site, checked by the main thread (2026-12-09)
- `gh api repos/sue-btis/PolyQuack/pages`: `status` `built`, source branch `gh-pages`, path `/`, `html_url` `https://sue-btis.github.io/PolyQuack/` (ASM-2).
- `gh-pages` tree: `["index.html"]` only.
- `curl https://sue-btis.github.io/PolyQuack/`: `200`, 6072 bytes.
  - Sections: What this is, What is recorded, How a method is tested, How a position is priced, How a result is decided, What is published, Ingestion status, Studies.
  - `Data as of 2026-12-09T22:06:00.000Z · page generated 2026-12-09T22:06:29.115Z`.
  - `grep -cE '0\.00002|0\.000005|2e-05|5e-06|top_k|lookback_days|hour_utc|window_hours'`: `0`.
  - `grep -cE 'KAITO|LDO|XMR|VVV|VIRTUAL|LTC|AAVE'`: `0`.

## Not captured
- Export duration on the VM (ASM-1) and the VM-side grep output; the same greps on the published page returned 0.
