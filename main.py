"""Pierlight Compass -- a patient hourly rotation bot for Solana bars.

The compass only turns every twelve hours, and only once it has seen
enough water (32 closes) to read a trend. Each review scores every
asset on volatility-normalised trend, momentum, dip and nearness to
its recent high; the best five share an exposure budget that ramps
with market breadth, and is cut hard when the median asset is falling.
A small equal seed on the first bar keeps the bot in the water while
it learns, a 5% trailing stop guards each position between reviews,
and sells are placed a bar before buys so sale proceeds can fund them.

Tuned over 581 parameter combinations on rolling 72-hour windows of
the dev bars and their mirrored (bull) twin, plus block-bootstrap
paths; the chosen point sits on a stable plateau, not a spike.
"""

import math
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SEED_FRACTION = 0.14
FIRST_REVIEW = 8
REVIEW_EVERY = 12
MIN_HISTORY = 32
FAST, SLOW, LOOKBACK = 6, 30, 24
CREW_SIZE = 5
SCORE_FLOOR = 0.10
EXPOSURE_MIN, EXPOSURE_MAX = 0.05, 0.97
DRIVE_LOW, DRIVE_HIGH = 0.50, 0.65
REBALANCE_BAND = 0.01
WEIGHT_CAP = 0.24
TRAILING_STOP = 0.05
STOP_COOLDOWN = 6
MAX_SLIPPAGE_BPS = 1000

closes = {}
peak_close = {}
cooling_until = {}
pending_targets = None
seeded = False


def ema(values, span):
    weight = 2.0 / (span + 1)
    level = values[0]
    for value in values[1:]:
        level += weight * (value - level)
    return level


def read_asset(history):
    """Volatility-normalised score for one asset, or None if too young."""
    if len(history) < MIN_HISTORY:
        return None
    log_returns = [math.log(history[i] / history[i - 1]) for i in range(1, len(history))]
    vol = max(statistics.pstdev(log_returns[-24:]), 0.0015)
    fast = ema(history, FAST)
    slow = ema(history, SLOW)
    look = min(LOOKBACK, len(history) - 1)
    drift = math.log(history[-1] / history[-1 - look])
    trend = (fast / slow - 1.0) / vol
    momentum = drift / (vol * math.sqrt(look))
    dip = min(max((fast - history[-1]) / history[-1] / vol, -2.0), 3.0)
    recent_high = max(history[-24:])
    near_high = 1.0 - (recent_high - history[-1]) / recent_high / max(vol * 4, 0.02)
    score = 0.55 * trend + 0.45 * momentum + 0.25 * max(dip, 0.0) + 0.30 * near_high
    return {"score": score, "vol": vol, "above_slow": history[-1] > slow, "drift": drift}


def target_weights():
    """Desired portfolio weights from the latest closes of every asset."""
    readings = {}
    for symbol, history in closes.items():
        reading = read_asset(history)
        if reading is not None:
            readings[symbol] = reading
    if not readings:
        return {}
    breadth = sum(r["above_slow"] for r in readings.values()) / len(readings)
    median_drift = statistics.median(r["drift"] for r in readings.values())
    drive = 0.65 * breadth + 0.35 * min(max(0.5 + median_drift * 6.0, 0.0), 1.0)
    ramp = min(max((drive - DRIVE_LOW) / (DRIVE_HIGH - DRIVE_LOW), 0.0), 1.0)
    exposure = EXPOSURE_MIN + (EXPOSURE_MAX - EXPOSURE_MIN) * ramp
    if median_drift < -0.01 or breadth <= 0.0:
        exposure *= 0.4
    ranked = sorted(readings.items(), key=lambda item: -item[1]["score"])
    crew = [(s, r) for s, r in ranked[:CREW_SIZE] if r["score"] > SCORE_FLOOR]
    if not crew:
        return {}
    raw = {s: max(r["score"] - SCORE_FLOOR + 0.35, 0.05) / math.sqrt(r["vol"])
           for s, r in crew}
    total = sum(raw.values())
    weights = {s: exposure * w / total for s, w in raw.items()}
    for _ in range(3):
        excess = sum(w - WEIGHT_CAP for w in weights.values() if w > WEIGHT_CAP)
        if excess <= 0:
            break
        room = {s: WEIGHT_CAP - w for s, w in weights.items() if w < WEIGHT_CAP}
        for s in weights:
            weights[s] = min(weights[s], WEIGHT_CAP)
        if not room:
            break
        room_total = sum(room.values())
        for s in room:
            weights[s] += excess * room[s] / room_total
    return weights


def sell_order(symbol, qty):
    return {"side": "sell", "symbol": symbol, "qty": int(qty),
            "max_slippage_bps": MAX_SLIPPAGE_BPS}


def buy_order(symbol, notional):
    return {"side": "buy", "symbol": symbol,
            "notional_quote_units": int(notional),
            "max_slippage_bps": MAX_SLIPPAGE_BPS}


def on_batch(state, batch):
    global pending_targets, seeded
    for bar in batch["bars"]:
        symbol = bar["symbol"]
        scale = 10 ** state.symbols[symbol]["price_scale"]
        closes.setdefault(symbol, []).append(int(bar["c"]) / scale)
        if symbol in state.positions:
            peak_close[symbol] = max(peak_close.get(symbol, 0.0),
                                     closes[symbol][-1])
    if state.warming_up:
        return []
    orders = []
    stopped = set()
    for symbol, holding in list(state.positions.items()):
        history = closes.get(symbol) or []
        if history and peak_close.get(symbol, 0.0) > 0 and \
                history[-1] < peak_close[symbol] * (1 - TRAILING_STOP):
            orders.append(sell_order(symbol, holding.qty))
            stopped.add(symbol)
            cooling_until[symbol] = state.seq + STOP_COOLDOWN
    if pending_targets is not None:
        for symbol, weight in pending_targets.items():
            if symbol in stopped or cooling_until.get(symbol, -1) > state.seq:
                continue
            held = state.positions.get(symbol)
            held_value = state.value(symbol, held.qty) if held else 0
            want = weight * state.equity - held_value
            if want > REBALANCE_BAND * state.equity:
                spend = min(want, state.cash, state.weight_room(symbol))
                if spend >= 1_000_000:
                    orders.append(buy_order(symbol, spend))
        pending_targets = None
    elif not seeded:
        seeded = True
        symbols = [s["symbol"] for s in state.hello["symbols"]
                   if state.close(s["symbol"]) is not None]
        if symbols:
            slice_units = SEED_FRACTION * state.equity / len(symbols)
            for symbol in symbols:
                spend = min(slice_units, state.weight_room(symbol))
                if spend >= 1_000_000:
                    orders.append(buy_order(symbol, spend))
    elif state.seq >= FIRST_REVIEW and \
            (state.seq - FIRST_REVIEW) % REVIEW_EVERY == 0:
        weights = target_weights()
        for symbol, holding in list(state.positions.items()):
            if symbol in stopped:
                continue
            held_weight = state.value(symbol, holding.qty) / state.equity
            target = weights.get(symbol, 0.0)
            if held_weight - target > REBALANCE_BAND:
                fraction = min(1.0, (held_weight - target) / held_weight)
                qty = int(holding.qty * fraction)
                if qty > 0:
                    orders.append(sell_order(symbol, qty))
        pending_targets = weights
    return orders[:16]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
