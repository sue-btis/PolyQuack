"""Reproduce the numbers of funding-spread.md from a copy of the Polyquack database.

Usage: python funding-spread.py PATH_TO_DB
Reads only ingestion tables (pair, asset, instrument, platform, funding_reading).
"""

import sqlite3
import statistics as st
import sys
from collections import Counter

# Taker fee per trade on each platform (published schedules); open and close both legs.
FEES = 2 * (0.0004 + 0.00045)


def sign(x: float) -> int:
    return (x > 0) - (x < 0)


def rank(values: list[float]) -> list[int]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0] * len(values)
    for position, index in enumerate(order):
        ranks[index] = position
    return ranks


def autocorrelation(xs: list[float], lag: int) -> float:
    a, b = xs[:-lag], xs[lag:]
    ma, mb = st.mean(a), st.mean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
    return num / den if den else 0.0


def main(path: str) -> None:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)

    def hourly(instrument: int) -> dict[str, float]:
        rows = db.execute(
            "SELECT source_time, rate FROM funding_reading WHERE instrument_id = ?", (instrument,)
        )
        return {time[:13]: rate for time, rate in rows}

    pairs = db.execute(
        "SELECT a.symbol, p.polymarket_instrument_id, p.hyperliquid_instrument_id"
        " FROM pair p JOIN asset a ON a.id = p.asset_id ORDER BY a.symbol"
    ).fetchall()
    stats, everything = {}, []
    for symbol, polymarket, hyperliquid in pairs:
        pm, hl = hourly(polymarket), hourly(hyperliquid)
        hours = sorted(pm.keys() & hl.keys())
        spread = [pm[h] - hl[h] for h in hours]
        everything += spread
        absolute = [abs(x) for x in spread]
        same_state = sum(sign(x) == sign(y) for x, y in zip(spread, spread[1:]))
        stretches, current, previous = [], 0, 0
        for x in spread:
            s = sign(x)
            if s != 0 and s == previous:
                current += 1
            else:
                if current:
                    stretches.append(current)
                current = 1 if s != 0 else 0
            previous = s
        if current:
            stretches.append(current)
        half = len(spread) // 2
        mean = st.mean(spread)
        stats[symbol] = {
            "hours": len(spread),
            "first": hours[0],
            "last": hours[-1],
            "mean_abs": st.mean(absolute),
            "negative": sum(x < 0 for x in spread) / len(spread),
            "zero": sum(x == 0 for x in spread) / len(spread),
            "positive": sum(x > 0 for x in spread) / len(spread),
            "same_state": same_state / (len(spread) - 1),
            "mean_stretch": st.mean(stretches) if stretches else 0.0,
            "max_stretch": max(stretches) if stretches else 0,
            "ac24": autocorrelation(spread, 24),
            "first_half_abs": st.mean(absolute[:half]),
            "second_half_abs": st.mean(absolute[half:]),
            "breakeven_hours": FEES / abs(mean) if mean else float("inf"),
        }

    absolute = [abs(x) for x in everything]
    print(f"pairs {len(stats)}, pair-hours {len(everything)}")
    print(f"first hour {min(s['first'] for s in stats.values())}, last {max(s['last'] for s in stats.values())}")
    print(f"hours per pair {min(s['hours'] for s in stats.values())}-{max(s['hours'] for s in stats.values())}")
    print(f"mean spread {st.mean(everything):.3e}/h, mean |spread| {st.mean(absolute):.3e}, median |spread| {st.median(absolute):.3e}")
    for name in ("polymarket_perps", "hyperliquid"):
        rates = [
            rate
            for (rate,) in db.execute(
                "SELECT f.rate FROM funding_reading f JOIN instrument i ON i.id = f.instrument_id"
                " JOIN platform p ON p.id = i.platform_id WHERE p.name = ?",
                (name,),
            )
        ]
        mode, count = Counter(round(r, 9) for r in rates).most_common(1)[0]
        print(f"{name}: default rate {mode} in {count / len(rates):.0%}, negative {sum(r < 0 for r in rates) / len(rates):.0%}")
    values = list(stats.values())
    print(f"median pair: zero {st.median(s['zero'] for s in values):.0%}, negative {st.median(s['negative'] for s in values):.0%}")
    print("more positive than negative:", [k for k, s in stats.items() if s["positive"] > s["negative"]])
    print(f"same state as previous hour, median pair {st.median(s['same_state'] for s in values):.0%}")
    print(f"nonzero same-sign stretch: median pair {st.median(s['mean_stretch'] for s in values):.1f} h, best {max(s['mean_stretch'] for s in values):.1f} h, longest {max(s['max_stretch'] for s in values)} h")
    print(f"24 h autocorrelation {min(s['ac24'] for s in values):.2f} to {max(s['ac24'] for s in values):.2f}")
    a = rank([s["first_half_abs"] for s in values])
    b = rank([s["second_half_abs"] for s in values])
    n = len(a)
    print(f"rank correlation of halves {1 - 6 * sum((x - y) ** 2 for x, y in zip(a, b)) / (n * (n * n - 1)):.2f}")
    print(f"breakeven median {st.median(s['breakeven_hours'] for s in values):.0f} h, pairs within 72 h {sum(s['breakeven_hours'] <= 72 for s in values)}")
    for symbol, s in sorted(stats.items(), key=lambda item: -item[1]["mean_abs"]):
        print(f"{symbol:9} mean |spread| {s['mean_abs'] * 100:.5f}%/h, zero {s['zero']:.0%}, breakeven {s['breakeven_hours']:.0f} h")


if __name__ == "__main__":
    main(sys.argv[1])
