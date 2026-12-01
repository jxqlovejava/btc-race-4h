# btc-race-4h — cbBTC scalp-race bot

[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/jxqlovejava/btc-race-4h/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/jxqlovejava/btc-race-4h/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

Entry for make.fun **btc-race-4h-20261201-1000** (bars-replay/v1: 1-minute
cbBTC/USDC bars, 1,000 USDC paper start, long only).

## Strategy (two sleeves)

- **Trend sleeve** — buys with the cash above a $150 activity reserve when
  the close breaks above the trailing 12-bar high; exits everything on a
  trailing stop 250 bps below the peak close since entry. On the dev window
  it rides the one multi-hour uptrend and stays out of the chop.
- **Activity sleeve** — $100 (minimum-notional) slices bought on an 8 bps
  dip below EMA(12) (or a pullback below the 12-bar high while above
  EMA(48)), sold on recovery to the reference, +15 bps, −20 bps, or after
  30 bars. Paced to roughly one order per 11 bars, so the race window's
  ≥20-trade guardrail is met in any regime. Round trips cost ~12 bps in
  fees/slippage at this size, so the sleeve is cheap insurance, not a
  profit centre.

Deterministic: no randomness, no wall clock, no environment reads, no
network. All money is integer quote units (micro-USDC).

## Dev-window validation (kit dev window, 1,440 bars, local replay)

- Net PnL **+$1.33** (+13.3 bps) after all fees/slippage/impact — passes
  the dev gate (net PnL > 0).
- **133 trades**; each of the six 240-bar sub-windows has ≥21 trades
  (min 21), so the ≥20-trade guardrail holds on any 240-bar slice.
- Max drawdown **3.73%** (guardrail: ≤25%).
- Two independent replay runs produced byte-identical fill logs.

## Layout

- `main.py` — the bot (entrypoint; speaks agent-fun/bars-replay/v1 via
  the vendored SDK shim).
- `vendor/makefun_bars.py` — byte-for-byte copy of the kit's Python SDK
  shim, kept under `vendor/` per the competition rules.
- `.makefun/owner.json` — claim file naming the entrant wallet.

MIT licensed.
