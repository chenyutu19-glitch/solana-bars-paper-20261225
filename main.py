"""Solana 1H Bar Paper Sprint bot.

Final strategy: 24h momentum rotation, top 3 positive symbols, equal
cash split, sells use qty (protocol sell key), 300 bps slippage cap.
Deterministic: no clock, no randomness, sorted iteration everywhere.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars  # noqa: E402

LOOKBACK = 24        # bars of momentum (one day of hourly bars)
TOP_N = 3            # hold at most three symbols
SLIPPAGE_BPS = 300

history = {}  # symbol -> [close, ...]


def on_batch(state, batch):
    for bar in batch["bars"]:
        history.setdefault(bar["symbol"], []).append(int(bar["c"]))
    if state.warming_up:
        return []
    closes = {s: h for s, h in history.items() if len(h) > LOOKBACK and h[-1 - LOOKBACK] > 0}
    if not closes:
        return []
    momentum = {s: h[-1] / h[-1 - LOOKBACK] - 1.0 for s, h in closes.items()}
    ranked = sorted(momentum, key=lambda s: (-momentum[s], s))
    targets = [s for s in ranked[:TOP_N] if momentum[s] > 0.01]
    orders = []
    limit = state.hello["caps"]["max_orders_per_bar"]

    for symbol, holding in sorted(state.positions.items()):
        if symbol not in targets and holding.qty > 0 and len(orders) < limit:
            orders.append({
                "side": "sell", "symbol": symbol,
                "qty": holding.qty,
                "max_slippage_bps": SLIPPAGE_BPS,
            })

    if targets:
        budget = state.cash // max(len(targets), 1)
        for symbol in targets:
            if symbol in state.positions or len(orders) >= limit:
                continue
            amount = min(budget, state.weight_room(symbol))
            if amount > 0:
                orders.append({
                    "side": "buy", "symbol": symbol,
                    "notional_quote_units": amount,
                    "max_slippage_bps": SLIPPAGE_BPS,
                })
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
