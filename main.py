"""Pump.fun 6H paper sprint bot: early-momentum entries, hard exits.

Idea: most new bonding curves die quietly, but a coin whose real SOL reserve
grows fast in its first minutes (many distinct trade events, reserve several
SOL deep, price a few multiples above launch but not yet vertical) has real
buy pressure behind it. We buy a small, cap-limited stake in such coins only,
then leave mechanically: take profit on a strong multiple, cut on a drawdown
from entry or a reserve bleed from the peak, and time-stop anything stale.
At most five positions (the harness cap), one entry per coin ever, no
re-entries, so the >=20-coin round-trip guardrail is met by breadth of fresh
coins rather than by churn on a few. Paper money only; deterministic.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- entry filter -----------------------------------------------------------
MIN_REAL_SOL = 1.0          # reserve must already hold this much real SOL
MAX_REAL_SOL = 12.0         # later than this the easy multiple is gone
MIN_TRADES = 4              # trade events seen on the curve
MAX_AGE_SLOTS = 1200        # ~8 min after creation (slot ~0.4s): dev grading
                            # showed later entries are mostly exit liquidity
MIN_LAUNCH_MULT = 1.15      # price vs launch price: demand proven
MAX_LAUNCH_MULT = 4.5       # but not already vertical
GROWTH_WINDOW = 120         # slots back to measure reserve growth
MIN_GROWTH = 0.6           # real reserve up >=60% over that window
STAKE_SOL = 0.06            # desired stake; the 1%-of-reserve cap usually binds
MIN_STAKE_SOL = 0.012       # stay above the 0.01 SOL round-trip guardrail
BUY_SLIPPAGE_BPS = 2500
SELL_SLIPPAGE_BPS = 4000

# --- exit rules -------------------------------------------------------------
TAKE_PROFIT = 1.45          # value/cost multiple
STOP_LOSS = 0.75
TRAIL_ARM = 1.25            # once up this much, trail the peak value
TRAIL_GIVEBACK = 0.72       # sell if value falls to 72% of peak value
RESERVE_BLEED = 0.62        # sell if real reserve falls to 62% of its peak
MAX_HOLD_SLOTS = 3000       # ~20 min time stop
STALE_SLOTS = 600           # no reserve growth for ~4 min while underwater


class Coin:
    __slots__ = ("born", "launch_price", "hist", "bought", "entry_slot",
                 "peak_value_mult", "peak_real", "last_growth_slot", "done")

    def __init__(self, slot, price):
        self.born = slot
        self.launch_price = price
        self.hist = deque()          # (slot, real_quote_lamports)
        self.bought = False
        self.entry_slot = None
        self.peak_value_mult = 0.0
        self.peak_real = 0
        self.last_growth_slot = slot
        self.done = False


coins = {}


def price_of(curve):
    if curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def track(state, batch):
    """Fold this batch's events into per-coin history; return touched mints."""
    touched = []
    for e in batch["events"]:
        mint = e["mint"]
        curve = state.curves.get(mint)
        if curve is None:
            continue
        coin = coins.get(mint)
        if coin is None:
            coin = Coin(e["slot"] if e["event"] == "CreateEvent" else None,
                        price_of(curve))
            coins[mint] = coin
        if e["event"] == "CreateEvent":
            coin.born = e["slot"]
            coin.launch_price = price_of(curve)
        elif e["event"] == "TradeEvent":
            rq = curve.real_quote_reserves
            if coin.hist and rq > coin.hist[-1][1] * 1.02:
                coin.last_growth_slot = e["slot"]
            coin.hist.append((e["slot"], rq))
            while coin.hist and coin.hist[0][0] < e["slot"] - GROWTH_WINDOW - 50:
                coin.hist.popleft()
            touched.append(mint)
        elif e["event"] == "CompleteEvent":
            coin.done = True
    return touched


def growth(coin, slot, real_now):
    """Fractional real-reserve growth since ~GROWTH_WINDOW slots ago."""
    old = None
    for s, rq in coin.hist:
        if s <= slot - GROWTH_WINDOW:
            old = rq
        else:
            break
    if old is None or old <= 0:
        # No observation that far back: use the oldest we have if it is
        # at least a third of the window old.
        if coin.hist and coin.hist[0][0] <= slot - GROWTH_WINDOW // 3:
            old = coin.hist[0][1]
        else:
            return None
    if old <= 0:
        return None
    return real_now / old - 1.0


def exit_orders(state, slot):
    orders = []
    for mint, holding in list(state.positions.items()):
        coin = coins.get(mint)
        curve = state.curves.get(mint)
        if coin is None or curve is None or curve.complete:
            continue
        if coin.entry_slot is None:
            coin.entry_slot = slot
        value = holding.token_amount * price_of(curve)
        mult = value / holding.cost_lamports if holding.cost_lamports else 0.0
        coin.peak_value_mult = max(coin.peak_value_mult, mult)
        coin.peak_real = max(coin.peak_real, curve.real_quote_reserves)
        age = slot - coin.entry_slot
        reason = (
            mult >= TAKE_PROFIT
            or mult <= STOP_LOSS
            or (coin.peak_value_mult >= TRAIL_ARM
                and mult <= coin.peak_value_mult * TRAIL_GIVEBACK)
            or (coin.peak_real > 0
                and curve.real_quote_reserves <= coin.peak_real * RESERVE_BLEED)
            or age >= MAX_HOLD_SLOTS
            or (mult < 1.0 and slot - coin.last_growth_slot >= STALE_SLOTS
                and age >= STALE_SLOTS)
        )
        if reason:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": holding.token_amount,
                           "max_slippage_bps": SELL_SLIPPAGE_BPS})
            coin.done = True
    return orders


def entry_orders(state, batch, touched, slots_free, free_cash):
    orders = []
    seen = set()
    for mint in touched:
        if slots_free <= 0 or len(orders) >= 8:
            break
        if mint in seen or mint in state.positions:
            continue
        seen.add(mint)
        coin = coins[mint]
        curve = state.curves.get(mint)
        if coin.bought or coin.done or curve is None or curve.complete:
            continue
        slot = batch["slot"]
        if coin.born is not None and slot - coin.born > MAX_AGE_SLOTS:
            continue
        real_sol = curve.real_quote_reserves / SOL
        if not (MIN_REAL_SOL <= real_sol <= MAX_REAL_SOL):
            continue
        if curve.trades < MIN_TRADES:
            continue
        if coin.launch_price > 0:
            mult = price_of(curve) / coin.launch_price
            if not (MIN_LAUNCH_MULT <= mult <= MAX_LAUNCH_MULT):
                continue
        g = growth(coin, slot, curve.real_quote_reserves)
        if g is None or g < MIN_GROWTH:
            continue
        cap = state.max_buy_lamports(mint)
        amount = min(cap, int(STAKE_SOL * SOL))
        if amount < int(MIN_STAKE_SOL * SOL):
            continue
        if free_cash < amount + state.tx_fee_lamports():
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": BUY_SLIPPAGE_BPS})
        coin.bought = True
        coin.entry_slot = slot
        coin.peak_real = curve.real_quote_reserves
        coin.last_growth_slot = slot
        free_cash -= amount + state.tx_fee_lamports()
        slots_free -= 1
    return orders


def on_batch(state, batch):
    touched = track(state, batch)
    orders = exit_orders(state, batch["slot"])
    caps = state.hello["caps"]
    slots_free = caps["max_open_positions"] - state.committed_position_count()
    # Sells decided now do not free a slot until they fill; stay conservative.
    room = caps["max_orders_per_batch"] - len(orders)
    if slots_free > 0 and room > 0:
        buys = entry_orders(state, batch, touched, slots_free,
                            state.free_cash_lamports())
        orders.extend(buys[:room])
    # Periodic housekeeping so dead coins do not accumulate all window.
    if batch["seq"] % 2000 == 1999:
        for mint in [m for m, c in coins.items()
                     if c.done and m not in state.positions]:
            del coins[mint]
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
