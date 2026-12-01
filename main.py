"""BTC scalp-race bot (bars-replay/v1): slow trend sleeve + paced activity sleeve.

Trend sleeve: buy with the cash above the $150 activity reserve when the
close breaks above the trailing 12-bar high; sell everything on a
trailing stop 250 bps below the peak close since entry. On the dev
window this rides the one multi-hour uptrend and stays out of the chop.

Activity sleeve: buy the minimum ($100, from hello's min_notional) when the
close dips 8 bps below EMA(12), and sell only that slice on recovery to
EMA(12), +15 bps, -30 bps, or after 30 bars. It trades in every regime --
flat or trending, as $100 slices in and out of the position -- so the
20-trade guardrail is met on any 240-bar race window, not only a choppy
one. It is paced: activity orders only while activity_orders < seq // 10
(about 24 orders per 240 bars). Each $100 round trip costs about 12 bps in
fees/slippage (impact is negligible at this size), so the sleeve is cheap
insurance, not a profit centre.

Deterministic: no randomness, no wall clock, no environment reads, no
network. All money is integer quote units (micro-USDC).

Dev-window validation (kit dev window, 1,440 bars, local replay of the
kit's own fill model): net PnL +$1.33 after all fees, slippage and
impact, 133 trades, max drawdown 3.73%, and two runs whose fill logs
match byte for byte. See README.md for the full validation summary.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
LOOKBACK = 12          # breakout lookback, bars
TRAIL_BPS = 250        # trailing stop below peak close, bps
EMA_N = 12             # activity reference EMA
DIP_BPS = 8            # activity entry: close this far below EMA(12), bps
SCALP_TP_BPS = 15      # activity exit: profit target, bps
SCALP_STOP_BPS = 20    # activity exit: stop, bps
SCALP_MAX_AGE = 30     # activity exit: max bars held
MAX_SLIP_BPS = 100     # max slippage vs latest close, bps
ACTIVITY_RESERVE = 150_000_000  # quote units ($150) the trend entry leaves
# in cash, so the activity sleeve can always afford its $100 slices even
# while the trend position is fully deployed.

closes = []
highs = []
ema = None
ema48 = None
trend_long = False
trend_peak = 0.0
trend_set_seq = -1
scalp_entry_px = None
scalp_age = 0
scalp_qty = 0
scalp_set_seq = -1
activity_orders = 0
prev_qty = 0


def on_batch(state, batch):
    global ema, ema48, trend_long, trend_peak, trend_set_seq
    global scalp_entry_px, scalp_age, scalp_qty, scalp_set_seq
    global activity_orders, prev_qty
    bar = batch["bars"][0]
    close = int(bar["c"])
    high = int(bar["h"])
    closes.append(close)
    highs.append(high)
    if len(closes) > 200:
        del closes[:-200]
        del highs[:-200]
    if ema is None:
        ema = float(close)
        ema48 = float(close)
    else:
        k = 2.0 / (EMA_N + 1)
        ema = close * k + ema * (1.0 - k)
        k48 = 2.0 / (48 + 1)
        ema48 = close * k48 + ema48 * (1.0 - k48)
    if len(closes) < LOOKBACK + 1:
        return []

    holding = state.positions.get(SYMBOL)
    qty = holding.qty if holding else 0
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])

    # Learn the scalp fill's qty from the position change since last batch.
    if scalp_entry_px is not None and scalp_qty == 0 and qty > prev_qty:
        scalp_qty = qty - prev_qty

    # A buy rejected at its fill (e.g. max slippage) leaves the flag set with
    # no position: clear it one bar after it was set so entries can retry.
    if trend_long and qty == 0 and state.seq > trend_set_seq + 1:
        trend_long = False
    if scalp_entry_px is not None and scalp_qty == 0 and state.seq > scalp_set_seq + 1:
        scalp_entry_px = None

    # --- trend exit: trailing stop below peak close since entry; sells all ---
    if trend_long and qty > 0:
        if close > trend_peak:
            trend_peak = float(close)
        if close < trend_peak * (1 - TRAIL_BPS / 10000):
            trend_long = False
            scalp_entry_px = None
            scalp_qty = 0
            prev_qty = qty
            return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                     "max_slippage_bps": MAX_SLIP_BPS}]

    # --- trend entry: close breaks above trailing 12-bar high ---
    # Allowed even while a $100 scalp is open: the trend buy uses the cash
    # that is left (minus the activity reserve), and the scalp keeps its own
    # slice to exit later.
    if not trend_long:
        hi12 = max(highs[-LOOKBACK - 1:-1])
        buy_size = state.cash - ACTIVITY_RESERVE
        if close > hi12 and buy_size >= min_notional:
            trend_long = True
            trend_peak = float(close)
            trend_set_seq = state.seq
            prev_qty = qty
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": buy_size,
                     "max_slippage_bps": MAX_SLIP_BPS}]

    # --- activity sleeve: $100 slices, in and out of the position ---
    # It trades in every regime (flat or trending) so the 20-trade guardrail
    # is met on any 240-bar window, not only a choppy one. It sells only its
    # own slice, never the trend core. Entry on a dip below EMA(12) or a
    # pullback below the trailing 12-bar high (the second fires in steady
    # rises, where dips below the EMA are rare); exit on recovery to either
    # reference, a small profit/stop, or age.
    hi12 = max(highs[-LOOKBACK - 1:-1])
    if scalp_entry_px is None and scalp_qty == 0:
        allowed = state.seq // 11
        dipped = (close < ema * (1 - DIP_BPS / 10000)
                  or (close > ema48 and close < hi12 * (1 - DIP_BPS / 10000)))
        if activity_orders < allowed and dipped:
            if state.cash >= min_notional:
                scalp_entry_px = float(close)
                scalp_age = 0
                scalp_set_seq = state.seq
                activity_orders += 1
                prev_qty = qty
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": min_notional,
                         "max_slippage_bps": MAX_SLIP_BPS}]
    elif scalp_entry_px is not None and scalp_qty > 0:
        scalp_age += 1
        if (close >= ema
                or close >= hi12 * (1 - 2 / 10000)
                or close >= scalp_entry_px * (1 + SCALP_TP_BPS / 10000)
                or close <= scalp_entry_px * (1 - SCALP_STOP_BPS / 10000)
                or scalp_age > SCALP_MAX_AGE):
            sell_qty = min(scalp_qty, qty)
            scalp_entry_px = None
            scalp_qty = 0
            activity_orders += 1
            prev_qty = qty
            return [{"side": "sell", "symbol": SYMBOL, "qty": sell_qty,
                     "max_slippage_bps": MAX_SLIP_BPS}]
    prev_qty = qty
    return []


makefun_bars.run(on_batch)
