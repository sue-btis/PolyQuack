# Polyquack

Ingestion of hourly funding, per-minute mark and index prices and per-minute order book
snapshots from Polymarket Perps and Hyperliquid, for every paired pair that is not delisted
(optionally narrowed by a filter), and paper evaluation of preregistered methods on that data.
Design: `docs/`. Changes, with their specs and verification: `docs/changes/`. Public studies: `docs/studies/`.

## Development

```
uv sync
uv run mypy --strict src tests
uv run ruff check
uv run ruff format --check
uv run pytest
gitleaks detect --no-git --source .
```

Tests never touch the network.

## Running

```
uv run polyquack run      # ingestion service, logs to stderr
uv run polyquack status   # derived status of each pair, latest readings and gaps of the last 24 h
uv run polyquack completeness [--days N]   # share of hours with funding and minutes with a book snapshot (default 7 days)
uv run polyquack preregister FILE   # store a method's preregistration (JSON) as its next variant
uv run polyquack evaluate           # decide every due hour on paper; run hourly by the timer
uv run polyquack reevaluate VARIANT # re-decide a variant's live period over stored data, as a new run
uv run polyquack verdict RUN        # verdict, breakdown, excluded pairs and variants tested of a run
uv run polyquack variants           # variants registered and run, per method
uv run polyquack dashboard          # private dashboard on 127.0.0.1:8765 until Ctrl-C; read-only
uv run polyquack study FILE         # add or update a study from a text file whose first line is `# <title>`; private until published
uv run polyquack visibility method|study NAME public|private   # decide what the public view may show
uv run polyquack export DIR         # write the public site, DIR/index.html; reads the database read-only
```

The dashboard has no authentication and listens only on the VM's loopback interface. Reach it from your computer through an SSH tunnel and keep the session open while you browse `http://127.0.0.1:<free local port>`. The local port may already be in use on your computer; any free port works (for example 8765, or 8766 if that one is taken). Use the VM's address, not a hostname. The server port, 8765, stays as is:

```
ssh -t -L <free local port>:127.0.0.1:8765 <user>@<vm address> sudo -u polyquack env POLYQUACK_DB=/var/lib/polyquack/polyquack.db /opt/polyquack/app/.venv/bin/polyquack dashboard
```

When the set of pairs to ingest changes (a pair is added, delisted or leaves the filter), the service logs the change and exits with status 0; systemd restarts it with the new set.

Configuration is read from environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `POLYQUACK_DB` | `polyquack.db` | SQLite file |
| `POLYQUACK_ASSETS` | empty | optional comma-separated filter; when empty, every pair that is not delisted is ingested |
| `POLYQUACK_MIN_INTERVAL_POLYMARKET` | `0.8` | minimum seconds between REST requests |
| `POLYQUACK_MIN_INTERVAL_HYPERLIQUID` | `0.8` | minimum seconds between REST requests |

All APIs used are public and read-only; there are no credentials.

## Paper evaluation

`preregister` reads a JSON file and stores it verbatim as the method's next variant; while the
latest variant has not run, preregistering again replaces it. Fields: `method`, `rules`
(`window_hours`, `entry`, `exit`, with `0 <= exit < entry`), `metric`, and the fixed
`horizon_days` 28, `criterion.min_annual_net_return_on_collateral` 0.10, `size_per_leg_usd` 1000,
`leverage` 2, `decision_minute` 21, `snapshot_max_age_seconds` 120. The author chooses the rules
before the first run; from the variant's first run on, the database rejects any change to it.
Unknown keys at any level are rejected. `rules` may also hold
`pair_selection: {"top_k": K, "lookback_days": L, "hour_utc": H}`: once a day, at the decision
instant of hour H (UTC), the pairs are ranked by mean absolute funding spread over the last L days
(a pair with fewer than L full days, or delisted, is not ranked) and only the top K may open until
the next day; open positions of a pair that leaves the group continue under the normal exit rule.
A barred open is recorded as `hold` and a barred reverse as `close`, with cause `not_selected` when
selection alone barred it (at the last instant or beside an uncovered leg the decision is the same as
without selection). Only pairs paired by that instant are ranked. Each day's group is stored in
`pair_group` and the instant in `pair_group_instant`, even when no pair qualifies, so a day is ranked once. Deploy this code before preregistering a variant with
`pair_selection`: older code ignores unknown keys and would run the variant without the filter.

`evaluate` starts a live run for each variant without one and decides, for every in-progress run, each
hour not yet decided: at hour H plus 21 minutes it reads only data with a source time up to that
instant, then opens, holds, reverses or closes per pair, walking the stored order book with the
taker fee, and credits funding to open legs. An hour that cannot be decided is recorded as
`no_action` with a cause. Missed hours are decided on the next run. It exits 1 when a write was
deferred by lock contention; the next run decides it.

Before each decision it also processes every minute since the last one: for each open position and
minute it stores the basis (Polymarket mark minus Hyperliquid mark) and each leg's distance to its
liquidation level, and a leg whose mark crosses its level is liquidated in that minute (it loses its
isolated margin, `notional / leverage`) while the other leg is closed with a book walk, in that
minute or the first later one that can. Funding is `rate x quantity x price`: Hyperliquid's oracle
(`index_price`) and Polymarket's mark, from the latest reading at most 60 minutes old; a payment
without one is not credited and is counted as uncredited.

At its horizon (`starts_at` plus 28 days) a run closes its open positions at the last decision
instant and excludes the pairs with more than 5% of hours without funding or 10% of minutes without
snapshot (either platform counts). The live run stops there as `complete`. `reevaluate VARIANT`
(the variant number) decides the same period again over the stored data as a run of mode
`reevaluation`: before the horizon it stays `in_progress` as a partial result; after it, it issues
the verdict (`continue` at an annual return on the maximum collateral of at least 10%, `discard`
below, `investigate_further` with an undefined return when no position was opened). Two
re-evaluations over the same data are identical. `verdict RUN` prints the result.

## Public view

The public site is one static page, `index.html`, with the methodology (`src/polyquack/site/methodology.md`), the ingestion status (per platform and kind of data: latest reading, up to date or not, gaps of the last 24 h) and the studies marked public. It never shows a pair, price or rate, and it publishes nothing from any method, even a public one: the exporter reads only the ingestion tables and the public studies, and imports no evaluation code.

Studies and methods are born private. `study FILE` reads a UTF-8 text file: the first line is `# <title>` and the rest is the content (lines starting `# ` and `## ` are headings, blank-line-separated blocks are paragraphs, nothing else is interpreted and all text is escaped). Loading a file with the same title replaces the content and keeps its visibility. `visibility study TITLE public` makes a study appear on the next export; `visibility method NAME public|private` records the choice for a method, which publishes nothing yet.

Generate the site on the VM and copy it to your computer:

```
sudo -u polyquack env POLYQUACK_DB=/var/lib/polyquack/polyquack.db /opt/polyquack/app/.venv/bin/polyquack export /tmp/polyquack-site
scp <user>@<vm address>:/tmp/polyquack-site/index.html .
```

The page is a snapshot of the moment it was generated; export again to refresh it. Publishing is manual and needs no token on the VM. From a checkout on your computer, keep the site on a `gh-pages` branch that holds only the generated page (the first time, create it as an orphan branch in a separate worktree):

```
git worktree add --orphan -b gh-pages ../polyquack-pages     # first time only
cp index.html ../polyquack-pages/index.html
cd ../polyquack-pages
git add index.html
git commit -m "Update the public site"
git push -u origin gh-pages
```

Later publications repeat the last four commands from `../polyquack-pages`. Read the page before pushing: a published page cannot be withdrawn. One time only, in the GitHub repository settings, set Pages to deploy from the `gh-pages` branch, root folder; the site is then served at `https://<owner>.github.io/<repository>/`.

## Service on the VM

```
sudo useradd --system --create-home --home-dir /opt/polyquack --shell /usr/sbin/nologin polyquack
sudo -u polyquack -H sh -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
sudo -u polyquack -H git clone <repository> /opt/polyquack/app
cd /opt/polyquack/app
sudo -u polyquack -H /opt/polyquack/.local/bin/uv sync --no-dev
sudo install -m 644 /opt/polyquack/app/deploy/polyquack-ingestion.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now polyquack-ingestion
```

The service user owns its home `/opt/polyquack`, where it gets its own `uv` (and, if the VM has
no Python 3.12 or newer, a Python that `uv` downloads), the checkout in `/opt/polyquack/app` and the
`.venv`. If the tree is copied instead of cloned, run `sudo chown -R polyquack:polyquack /opt/polyquack/app`.
The unit creates `/var/lib/polyquack` for the database.

Restart the ingestion service on the new code before the first `evaluate`: it stores the Polymarket `crypto` fee row, and without it every open is recorded as `no_action` with cause `missing_fee`.

The evaluation runs hourly at minute 22 from a systemd timer next to the ingestion service:

```
sudo install -m 644 /opt/polyquack/app/deploy/polyquack-evaluation.service /etc/systemd/system/
sudo install -m 644 /opt/polyquack/app/deploy/polyquack-evaluation.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now polyquack-evaluation.timer
systemctl list-timers polyquack-evaluation.timer
```

Preregister on the VM with
`sudo -u polyquack env POLYQUACK_DB=/var/lib/polyquack/polyquack.db /opt/polyquack/app/.venv/bin/polyquack preregister FILE`.
Evaluation logs: `journalctl -u polyquack-evaluation`.

Logs: `journalctl -u polyquack-ingestion -f`. Status:
`sudo -u polyquack env POLYQUACK_DB=/var/lib/polyquack/polyquack.db /opt/polyquack/app/.venv/bin/polyquack status`.
