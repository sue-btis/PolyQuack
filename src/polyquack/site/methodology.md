# What this is
Polyquack records market data from two perpetual futures venues, Polymarket Perps and Hyperliquid, and tests on paper whether a funding-rate strategy would have made money after costs. Nothing here is advice, and no real money is traded.

# What is recorded
Every hour the funding rate of each instrument. Every minute the best bid and ask and the depth of the order book, and the mark and index prices. Only pairs listed on both venues are followed.

When a source fails to deliver, the missing interval is recorded as a gap with its cause. A gap is never filled with an estimate. The status table below shows, per venue and kind of data, the latest reading, whether it is up to date, and the gaps of the last day.

# How a method is tested
A method is a rule for opening and closing paired positions: short on the venue whose funding rate is higher and long on the other, so that price moves roughly cancel and the funding difference is collected. The rule is written down and registered before it runs. Once its first run starts, the registration is frozen and cannot be edited. A changed rule is a new variant, and every variant ever tested is counted against the result.

Each hour, at a fixed minute after the hour, the method looks at the funding spread between the two venues, the difference of their rates, averaged over a trailing window. It opens a position when the spread exceeds an entry threshold, closes it when the spread falls below a lower exit threshold, and reverses it when the spread exceeds the entry threshold on the opposite side. The two thresholds differ on purpose, so that a position does not flip on noise.

The decision uses only data that existed at that instant. Nothing recorded later is read.

# How a position is priced
Orders are filled as a taker, by walking the recorded order book level by level from the best price, so a larger order pays a worse average price. Each fill pays the venue's taker fee and is charged the slippage it incurred against the best price. Funding is credited or paid to each open leg at the rate and the price recorded for that hour.

Every minute, each open position records the basis, the difference between the mark prices of the two legs, and each leg's distance to its liquidation level. If a leg's mark price crosses its liquidation level, the leg loses its margin, and the other leg is closed through the book.

# How a result is decided
Each test runs for a fixed horizon of 28 days. At the end, the result is the annualised net return on the largest collateral committed at one time, where net means funding received minus fees, slippage, basis changes and liquidation losses. The criterion, fixed in advance, is a net return of at least 10% a year.

Pairs whose data has too many gaps in the period are excluded, and the exclusion is reported. The result can be recomputed at any time over the stored data, and two recomputations over the same data give the same answer.

# What is published
This page shows the methodology, the state of the data collection, and any studies the author chose to publish. The rules, parameters and results of the methods under test are not published.
