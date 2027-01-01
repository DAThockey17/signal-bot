"""Rules shared by the live bot and the backtest, so both test the same strategy."""

MAX_AGE_MIN = 60          # a coin must be younger than this when it is chosen
DROP_FROM_ATH = 0.70      # alert and enter once price is this far below its high
WATCH_HOURS = 24          # stop waiting for the dip after this
MIN_DIP_LIQUIDITY = 15000 # below this at the dip, treat it as a dead or pulled pool
FEE_PCT = 3.0

STOP_LOSS = -0.35                    # sell everything left
TAKE_PROFITS = [(1.0, 0.50), (3.0, 0.25)]  # (gain, fraction of the position to sell)
TRAIL = 0.40                         # after the first take profit, sell the rest this far off the peak
MAX_HOLD_HOURS = 24


def drawdown(price, ath):
    return 1 - price / ath if ath else 0.0


def new_position(entry, opened):
    return {"entry": entry, "opened": opened, "peak": entry, "left": 1.0,
            "realized": 0.0, "targets_hit": 0, "exits": []}


def _sell(p, frac, price, reason, now):
    frac = min(frac, p["left"])
    p["left"] = round(p["left"] - frac, 6)
    p["realized"] += frac * (price / p["entry"] - 1)
    p["exits"].append({"reason": reason, "price": price, "fraction": round(frac, 3),
                       "minutes": round((now - p["opened"]) / 60)})


def step(p, price, now, stop=STOP_LOSS, targets=TAKE_PROFITS, trail=TRAIL):
    """Apply one price observation. Returns True once the position is fully closed."""
    if p["left"] <= 0:
        return True
    gain = price / p["entry"] - 1
    if p["targets_hit"] == 0 and gain <= stop:
        _sell(p, p["left"], price, "stop loss", now)
    elif p["targets_hit"] and price <= p["peak"] * (1 - trail):
        _sell(p, p["left"], price, "trailing stop", now)
    else:
        p["peak"] = max(p["peak"], price)
        while p["targets_hit"] < len(targets) and gain >= targets[p["targets_hit"]][0]:
            _sell(p, targets[p["targets_hit"]][1], price, "take profit", now)
            p["targets_hit"] += 1
        if p["left"] > 0 and now - p["opened"] >= MAX_HOLD_HOURS * 3600:
            _sell(p, p["left"], price, "time limit", now)
    return p["left"] <= 0


def result_pct(p):
    return round(max(p["realized"] * 100 - FEE_PCT, -100.0), 2)
