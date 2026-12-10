# How large and how persistent is the funding spread between Polymarket Perps and Hyperliquid?

## Question

Both platforms charge an hourly funding rate on the same assets. If the two rates differ, a position long on one platform and short on the other collects the difference while its price exposure cancels out. This study measures that difference for the 38 assets listed on both platforms: how large it is, which way it points, how long it keeps its sign, and how long a typical difference would have to last to pay the trading fees of opening and closing both legs.

## Data

Hourly funding rates of the 38 pairs from 2026-09-03 to 2026-12-09 UTC: 86,370 pair-hours, between 2,161 and 2,351 hours per pair. Readings before the ingestion started were taken from each platform's funding history; later ones were recorded live. The spread of a pair at an hour is the Polymarket rate minus the Hyperliquid rate. Hours without a rate on either platform are left out, never filled. Rates are per hour, as a share of the position's notional; 0.001% per hour is about 8.8% per year.

## The spread is small and mostly points one way

Across all pair-hours the spread averages -0.0011% per hour: Polymarket funding is lower than Hyperliquid funding on average, by about 9.6% per year of notional. Its typical size is smaller than that average suggests. The mean absolute spread is 0.0017% per hour, but the median is 0.00035%, because in many hours both platforms sit at the same default rate of 0.00125% per hour (59% of Polymarket readings and 68% of Hyperliquid readings), which makes the spread exactly zero.

The sign is not balanced. In the median pair the spread is zero in 46% of the hours, negative in 36% and positive in the rest. In 34 of the 38 pairs it is negative more often than positive; the exceptions are BTC, ETH, HYPE and ADA. Polymarket funding goes below its default rate far more often than Hyperliquid's: 29% of its readings are negative, against 13% on Hyperliquid.

## Some assets are far apart, the largest ones are not

The mean absolute spread ranges from 0.0045% per hour (KAITO) to 0.00044% per hour (ETH), a factor of ten. The five widest pairs are KAITO, MORPHO, ETHFI, XMR and ARB, all between 0.0030% and 0.0045% per hour. The most traded assets are the closest: BTC, ETH, SOL and HYPE all stay below 0.0007% per hour on average, and BTC, ETH and HYPE have a spread of exactly zero in more than half of their hours.

## The spread keeps its sign for hours, not for days

Counting zero as its own state, the spread is in the same state as the hour before 84% of the time in the median pair. Once it moves away from zero, it keeps the same sign for about 5 hours on average in the median pair and about 12 hours in the most stable one; the longest stretch seen lasted 452 hours. Its size is less stable than its sign: the correlation between a pair's spread and its spread 24 hours later goes from 0.11 to 0.64. Which pairs are far apart is only partly stable over time: ranking the pairs by mean absolute spread in the first half of the period and in the second half gives a rank correlation of 0.54.

## Fees set a high bar

Opening and closing both legs as a taker costs about 0.17% of each leg's notional with the current fee schedules (0.04% per trade on Polymarket for crypto, 0.045% on Hyperliquid), before slippage and price differences between the legs. At its average spread, a pair needs between 41 hours (KAITO) more than a thousand hours (BTC, SOL, HYPE) of collecting to pay those fees; the median pair needs about 169 hours, a week. Only 5 of the 38 pairs would recover their fees in three days at their average spread.

## What this means

There is a real, persistent difference between the two platforms' funding, mostly because Polymarket funding falls below its default more often. But it is small next to the cost of trading: on most pairs a position has to hold for a week or more at the average spread just to break even, and the spread's size changes faster than that.

## Limits

The fees are the published taker fees; slippage, the difference in price between the two legs and the margin needed for leverage are not included here and only add to the cost. The period covers about three months; the default rates and fee schedules can change. Spreads are measured at the hour on which funding is charged, not in between.
