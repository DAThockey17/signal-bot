"""Replay the dip strategy on 1-minute candles for every token in the ledger.

Run from GitHub Actions (backtest workflow) or locally: python backtest.py
"""
import json
import statistics
import time

import requests

import dip

GECKO = "https://api.geckoterminal.com/api/v2/networks/solana"
DROPS = [0.60, 0.70, 0.80]
STOPS = [-0.25, -0.35, -0.50]
CACHE = "candles.json"


def get(url):
    for wait in (6.5, 30, 60):
        time.sleep(wait)
        r = requests.get(url, timeout=30)
        if r.status_code != 429:
            r.raise_for_status()
            return r.json()
    raise RuntimeError("rate limited")


def pool_candles(pool, opened):
    before, rows = int(opened + 2 * dip.WATCH_HOURS * 3600), []
    for _ in range(3):  # page back toward the coin's creation
        d = get(f"{GECKO}/pools/{pool}/ohlcv/minute?aggregate=1&limit=1000"
                f"&currency=usd&token=base&before_timestamp={before}")
        page = d["data"]["attributes"]["ohlcv_list"]
        rows += page
        if len(page) < 1000:
            break
        before = int(min(r[0] for r in page)) - 1
    return rows


def candles(address, opened):
    pools = get(f"{GECKO}/tokens/{address}/pools")["data"]
    if not pools:
        return []
    first = min(pools, key=lambda p: p["attributes"].get("pool_created_at") or "9")
    merged = {}
    # launch pool first, then the main pool (coins move pools when they graduate)
    for p in (first, pools[0]):
        merged.update({r[0]: r for r in pool_candles(p["attributes"]["address"], opened)})
    return [merged[ts] for ts in sorted(merged)]


def replay(rows, chosen_at, drop, stop):
    """One trade's return in percent, or None if the dip never triggered."""
    ath, pos, last = 0.0, None, None
    for ts, o, high, low, close, _vol in rows:
        if pos is None:
            ath = max(ath, high)
            # no entry before the bot had chosen the coin (avoids look-ahead)
            if ts >= chosen_at and ts - chosen_at <= dip.WATCH_HOURS * 3600 and dip.drawdown(close, ath) >= drop:
                pos = dip.new_position(close, ts)
        else:
            # low before high: assume the bad move came first inside a candle
            dip.step(pos, low, ts, stop=stop)
            # take profits fill at the target price, not at the top of the candle
            for gain, _frac in dip.TAKE_PROFITS[pos["targets_hit"]:]:
                target = pos["entry"] * (1 + gain)
                if high >= target:
                    dip.step(pos, target, ts, stop=stop)
            if pos["left"] > 0:
                pos["peak"] = max(pos["peak"], high)
            if dip.step(pos, close, ts, stop=stop):
                return dip.result_pct(pos)
        last = (ts, close)
    if pos is None:
        return None
    dip._sell(pos, pos["left"], last[1], "data ended", last[0])
    return dip.result_pct(pos)


def summary(v):
    if not v:
        return "no trades"
    return (f"n={len(v)} avg {statistics.mean(v):+.1f}% median {statistics.median(v):+.1f}% "
            f"win {sum(x > 0 for x in v) / len(v):.0%} 2x+ {sum(x >= 100 for x in v)}")


def main():
    with open("paper_trades.json") as f:
        trades = [t for t in json.load(f)["trades"] if t.get("strategy") != "dip70"]
    try:
        with open(CACHE) as f:
            cache = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        cache = {}
    for i, t in enumerate(trades, 1):
        if t["address"] not in cache:
            try:
                cache[t["address"]] = candles(t["address"], t["opened"])
            except Exception as e:
                print(t["symbol"], "skipped:", e)
                continue
            with open(CACHE, "w") as f:
                json.dump(cache, f)
        print(f"{i}/{len(trades)}", end="\r", flush=True)

    trades = sorted((t for t in trades if cache.get(t["address"])), key=lambda t: t["opened"])
    cut = int(len(trades) * 0.6)
    young = [t for t in trades if t.get("age_hours") is not None and t["age_hours"] < 1]
    lines = [f"Candle data found for {len(trades)} tokens"]
    for label, group in (("older 60%", trades[:cut]), ("newer 40%", trades[cut:]), ("under 1h only", young)):
        lines.append(f"\n== {label} ==")
        for drop in DROPS:
            for stop in STOPS:
                v = [r for t in group if (r := replay(cache[t["address"]], t["opened"], drop, stop)) is not None]
                lines.append(f"drop {drop:.0%} stop {stop:.0%}: {summary(v)}")
    report = "\n".join(lines)
    print(report)
    with open("backtest_report.txt", "w") as f:
        f.write(report + "\n")


if __name__ == "__main__":
    main()
