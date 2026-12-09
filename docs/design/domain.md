# Domain Model — Polyquack

## Ubiquitous Language

| Term | Definition | Related Requirements |
|---|---|---|
| Platform | Place where perpetuals are traded. In the MVP: Polymarket Perps and Hyperliquid. | CON-008 |
| Asset | What a perpetual tracks, for example BTC or ETHFI. It is the key for pairing. | FR-002 |
| Instrument | The perpetual of an asset on a platform, with its parameters: max leverage, maintenance margin, minimum notional and status. | FR-001, FR-003, FR-008 |
| Pair | Two instruments, one per platform, that track the same asset. | FR-002 |
| Reading | A data point stored exactly as the source reported it, with its time: a funding rate, a book snapshot, a mark price or an index price. | FR-004 to FR-007 |
| Gap | An interval in which a reading was expected and did not arrive. It is recorded with its source and, if known, its cause. | FR-010, BR-001 |
| Book snapshot | Summary of an instrument's order book at one minute: best bid, best ask and cumulative notional on each side up to 0.5% of the mid price, or up to the reach of the levels the platform delivers when they do not extend that far. The reach of a side is the relative distance to the mid price of the farthest level delivered; a volume truncated at its reach is read that way and what is missing is never completed or estimated (PD-022). | FR-006, PD-012 |
| Funding | Hourly payment between longs and shorts of an instrument. If the rate is positive, longs pay. | FR-004, BR-007 |
| Funding spread | Polymarket Perps rate minus Hyperliquid rate, for the same pair and the same hour. | FR-019, BR-008 |
| Cumulative spread | Of a pair in a run: the mean of the funding spread over the variant's window of hours ending at the latest decided hour, the figure the entry and exit rule compares with its thresholds. | M05 |
| Distance to liquidation of a pair | Of a pair's open position: the smaller of its two legs' latest distances, that is, how close the nearer leg is to its liquidation level. | M05 |
| Source | Platform and kind of reading (funding, book snapshot or price). It is stale when its latest book snapshot or price is more than 15 minutes old, or when, past the hour after its latest funding hour, the next funding is more than 15 minutes late. | M05 |
| Fee schedule | Taker and maker fees of a platform, with their effective date. | FR-009 |
| Method | A concrete way of looking for an edge, with rules and parameters, tested in isolation. E1 is the first. | FR-012 |
| Variant | A version of a method with its own preregistration. Changing any part of the preregistration creates a variant. | FR-013, FR-014, BR-005 |
| Preregistration | What is fixed for a variant before its first run: rules, parameters, metric, horizon, verdict criterion, reference size per leg and reference leverage. The rules may include a pair-selection rule (`top_k`, `lookback_days`, `hour_utc`); unknown keys are rejected. | FR-012, CON-006 |
| Group, selected pair | With a selection rule, the `top_k` pairs with the highest mean absolute funding spread over the last `lookback_days` days, computed once a day at the decision instant of `hour_utc` and valid until the next one (a run's first decisions use the previous day's). Only pairs paired at or before that instant are ranked; a pair with fewer than `lookback_days` full days of spreads, or delisted at that instant, is not ranked; ties go to the asset symbol. The group is stored per run, and the instant is recorded even when no pair qualified, so a day's group is never ranked twice. A pair outside the group cannot open (nor the open half of a reverse); its open position continues under the normal exit rule. A barred open is recorded as `hold`, a barred reverse as `close`, both with cause `not_selected`, but only when selection alone barred it: when the last instant or an uncovered leg also bars the open, the decision records what it records without selection. Not to be confused with an excluded pair (PD-021). | |
| Run | The execution of a variant over a data period, live or re-evaluated over stored data. A re-evaluation is a separate run of mode `reevaluation` that starts at the live run's start and decides the same instants over the stored data; only it issues the verdict. The live run stops at its horizon (`starts_at` plus `horizon_days`) as `complete`, without one. | FR-015, NFR-007 |
| Decision | What a run resolves for a pair at an hour: open, hold, reverse, close or no_action. It only uses readings with a source time at or before its decision instant, which is the hour plus 21 minutes (M03 DEC-5) and is what the decision stores as its hour. `hold` keeps the current state, flat or in a position. `no_action` means the hour could not be decided and records a cause: missing rate, no usable snapshot, thin book or missing fee; nothing is estimated, and no gap is written because gaps belong to ingestion. A reverse closes the position and opens the opposite one in the same decision. A pair decides an hour when its derived status as of the decision instant is not delisted and the pair already existed then, so a catch-up decides each hour with the pair set of that hour. A book snapshot is usable only if its source time is at or before the decision instant and at most 120 seconds older. | FR-020, BR-004 |
| Paper position | Two legs of opposite sides opened with the same notional, simulated without money. | BR-006 |
| Leg | Each side of the position, on one platform. | FR-021, FR-022 |
| Reference size | Notional per leg used to simulate slippage. In E1: 1,000 USD. | PD-014 |
| Reference leverage | Used to compute collateral and distance to liquidation. In E1: 2x. | PD-015 |
| Collateral | Of a position: the sum, over both legs, of the notional divided by the reference leverage. Of a run: the maximum collateral committed at the same time during the period. | BR-003, PD-020 |
| Funding accrual | Rule that decides which funding payments belong to a leg: only those the platform charges with a time strictly after the leg's opening and less than or equal to its close or liquidation. | FR-022, BR-004 |
| Excluded pair | A pair that exceeded the gap limit of PD-013 in a run. It is left out of the verdict and reported. Over the pair's period (from the later of its pairing and the run start until the earlier of its delisting and the horizon) an hour counts as without funding if either platform lacks a reading for it, and a minute as without snapshot if either lacks one; the pair is excluded when hours without funding exceed 5% or minutes without snapshot exceed 10%. A pair whose period is empty (paired after the horizon, or delisted before the run starts) plays no part in the run, so it neither is excluded nor counts as kept. | FR-018, PD-021 |
| Slippage | The difference between the best price and the average price obtained by walking the book snapshot for the reference size. | FR-021 |
| Basis | Polymarket mark price minus Hyperliquid mark price at a minute, and its change since the position's first measured minute that has both prices. Mark is the reference price on both platforms because both document it for margin, PnL and liquidation (resolves F-013). | FR-023 |
| Liquidation | Forced close of a leg when its mark price crosses its liquidation level. With isolated margin at leverage L and maintenance margin rate m effective at the minute, a long leg's level is `entry x (1 - 1/L) / (1 - m)` and a short leg's `entry x (1 + 1/L) / (1 + m)`, where entry is the leg's average open price; the distance is the fraction of the mark until the level. This is derived from equity equal to maintenance margin (it matches Hyperliquid's published isolated formula); Polymarket publishes none. The leg loses its whole isolated margin, `notional / leverage`, and no liquidation fee is added, so an unknown `liquidation_fee` does not affect it. The other leg is then closed in the same minute by walking the usable snapshot (the 120 s age rule against the end of that minute) with its taker fee and slippage; if none is usable or the book is thin, it stays uncovered and is closed at the first later minute that can. While a pair has an uncovered leg it opens nothing new: its decision is `hold`, because it is not flat. | FR-024, FR-025, BR-010 |
| Net profit | Funding collected, minus fees, minus slippage, plus or minus basis, minus liquidation losses. The basis effect is each closed leg's `(exit best price - entry best price) x quantity`, signed by side and zero for a liquidated leg. Funding payments without a price are not credited and are counted in the breakdown. | BR-002 |
| Verdict | Result of comparing a run against its criterion when the horizon is reached: continue if the annual return on collateral is at least the preregistered criterion, discard if below, investigate further with an undefined return when no position of the non-excluded pairs was opened (counted by positions, not by collateral; a position that opens and closes in the same instant still commits its collateral there). A decision at the last decision instant inside the horizon may hold or close but never opens (an open signal becomes hold, a reverse becomes a close). At that instant positions still open, including an uncovered leg, are closed by a simulated close; if it cannot fill, it is retried minute by minute with the same rule as the uncovered leg until the horizon end, and a position still open then is reported as unclosed. The run's collateral is the maximum, over time, of `2 x notional / leverage` of the open positions of non-excluded pairs. Variants tested counts the method's variants with a first run when the verdict is issued. | FR-017 |
| Methodology | The public text, kept in the repository (`src/polyquack/site/methodology.md`), that explains how data is collected and how a method is tested. It states no parameter value of any variant; the author approves it before it is published. | FR-032, CON-003 |
| Study | A text with a title that the author writes and loads with a command. Private by default; the public view shows only the studies marked public. | FR-031, FR-033 |
| Visibility | Whether a study or a method is public or private. Private by default. Only studies and methods have it; a variant has no visibility of its own and always takes that of its method. | FR-031, FR-033, CON-003 |

## Actors / Roles

- **Author**: sole operator. Preregisters methods, reviews the dashboard, decides visibility and decides what to do with each verdict.
- **Visitor**: only reads the public view.
- **Platforms** (external): Polymarket Perps and Hyperliquid. They deliver readings; Polyquack never sends them orders (NG-002).

## Core Concepts

### Pair
- Meaning: the same asset on the two platforms.
- Identity: the asset.
- Lifecycle: `active` → `close-only` (if either platform moves the instrument to close-only) → `delisted` (if either removes it).
- Status derivation: not stored. A pair is `delisted` if either instrument's latest `instrument_status` is `delisted`, otherwise `close-only` if either is `close_only`, otherwise `active`. An instrument without a status row is `active`.
- Lifecycle signals: Polymarket `close_only = true` is `close_only`; an instrument missing from the list becomes `delisted` only if querying it by `instrument_id` returns a `settlement`. Hyperliquid `isDelisted = true` is `delisted`; it publishes no close-only state. Any other absence changes no status.
- Invariants: has exactly one instrument per platform. An instrument without a counterpart is not a pair and is listed separately (FR-002).

### Reading
- Meaning: a data point from a source, at an hour.
- Identity: source + instrument + kind + source time.
- Lifecycle: it is appended and never edited or deleted.
- Invariants: never filled in, interpolated or carried forward (BR-001). A reading recovered later (FR-011) closes the gap that was waiting for it; it does not delete it.

### Gap
- Meaning: a hole in what was expected to be received.
- Identity: source + instrument + kind + interval.
- Lifecycle: `open` → `closed with real data` (funding only, per FR-011) or `final`. An open funding gap for hour h becomes `final` when a history response contains a payment later than h but none for h, and `closed with real data` when a payment for h is stored; otherwise it stays `open`. Book snapshots cannot be recovered later: their gap is final when the minute ends. A minute whose in-memory book is more than 120 seconds older than the minute's end is a gap with cause `stale_book`, not a snapshot: the live channel can stay open while the platform stops sending books. A gap always covers an expected, closed interval (the minute for book snapshots and prices, the hour for funding, the failed attempt for instruments); an ongoing hole is represented by the rows of the intervals already elapsed, so a gap never has an unknown end. Book snapshot and price gaps are born `final`; funding gaps are born `open`.
- Invariants: the dashboard and the evaluator treat it as "no data", never as zero (UX-002).

### Variant (of a method)
- Meaning: a method with its fixed preregistration.
- Identity: method + variant number.
- Lifecycle: `registered` → `running` → `with verdict`. From the first run, its preregistration does not change (FR-013).
- Invariants: the verdict criterion is fixed before running (BR-005). Each variant counts as one attempt of the method (FR-014).

### Run
- Meaning: a variant applied to a period.
- Identity: variant + period + mode (live or reevaluation).
- Lifecycle: `in progress` → `complete`, or `not qualifiable` if all its pairs ended up excluded (FR-018, PD-021).
- Invariants:
  - Each decision uses only readings with an earlier or equal time (BR-004, NFR-008).
  - Re-evaluating with the same data gives the same result (NFR-007).
  - The gap limit of PD-013 is measured per pair, only between its pairing and its delisting. A pair that exceeds it is excluded from the run, with its gaps as the reason. Its profit and its collateral do not enter the verdict (PD-021).
  - The run's collateral is the maximum committed at once by its non-excluded positions (PD-020).

### Paper position
- Meaning: two opposite legs of the same pair, with the same notional.
- Identity: run + pair + opening hour.
- Lifecycle: `open` → `closed` (a reverse closes it and opens a new position on the opposite side; there is no `reversed` state) | `leg liquidated` (one leg liquidated and the other uncovered) → `closed`.
- Invariants:
  - Opens with the same notional on both legs (BR-006).
  - **Funding accrual:** a leg only receives payments with a source time strictly greater than its opening and less than or equal to its close or its liquidation (FR-022). A position that opens at hour t does not receive the payment of hour t. One that closes at hour t does receive it, because it was open during that hour. The amount of a payment to a leg is the rate times the leg's quantity times a price, negative for a long leg when the rate is positive; amounts are rounded to 6 decimals (micro-USD) in one place. The price is Hyperliquid's oracle price (`index_price`, which its funding formula uses) and Polymarket's mark price, from the latest price reading of that instrument at or before the payment's minute and at most 60 minutes older; a payment with no such reading is not credited. Each leg stops accruing at its own closing or liquidation. Payments stored by the live run before M04 used the rate times the notional and are not recomputed. A live run stored before the measurement step existed is measured only after its latest decision instant, so deploying never rewrites minutes the earlier code had already decided; a re-evaluation measures from each opening.
  - A leg that crosses its liquidation level is recorded as liquidated (BR-010), see Liquidation.

## Relationships and Ownership

```mermaid
erDiagram
  ASSET ||--o{ INSTRUMENT : "has one per platform"
  ASSET ||--o| PAIR : "forms"
  INSTRUMENT ||--o{ READING : produces
  INSTRUMENT ||--o{ GAP : records
  METHOD ||--|{ VARIANT : has
  VARIANT ||--o{ RUN : executes
  RUN ||--o{ DECISION : makes
  RUN ||--o{ PAPER_POSITION : opens
  PAPER_POSITION ||--|{ LEG : "has two"
  RUN ||--o| VERDICT : issues
```

## State Transitions

Paper position:

```mermaid
stateDiagram-v2
  [*] --> open : decision "open"
  open --> open : funding payment after opening / "hold"
  open --> closed : decision "close"
  open --> closed : decision "reverse", and the opposite position is opened
  open --> leg_liquidated : the price crosses a leg's level
  leg_liquidated --> closed : "close" decision on the uncovered leg
  closed --> [*]
```

## Domain Boundaries / Modules

- **Ingestion**: platforms, instruments, pairs, readings, gaps and fee schedules. It owns the data exactly as it arrived; it does not interpret methods.
- **Evaluation**: methods, variants, runs, decisions, paper positions and verdicts. It only reads what Ingestion stored; it never modifies it.
- **Publishing**: visibility, studies, and which part of the Evaluation result is exported to the public view. In this version the exporter reads only the ingestion tables (for the ingestion status), the methodology and the studies marked public.

## Cross-Boundary Rules

- Evaluation reads readings only by source time and cut off at the decision hour (BR-004).
- Evaluation cannot turn a gap into a value (BR-001).
- Publishing only exports what is marked public and never parameters, positions or hourly series of private methods (FR-033). A variant's data is published only if its method is public; no other flag enables it. In this version a public method publishes nothing: the exporter never reads method, variant, run or result tables.
- Adding a new source only adds instruments and readings to Ingestion; it does not change already registered variants (NFR-012).
