[![make.fun](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/Absaa00/btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/Absaa00/btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)

# Slow-trend cbBTC bot: EMA 30/240, 2 trades, +$34.87 on the dev window

A paper-money trading bot for the [make.fun bounty "Race a BTC trading bot live for 24 hours"](https://make.fun/bounty/btc-race-24h-20261201-1800) (pot $100, top 50 paid). It trades Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute on-chain bars from the Orca Whirlpool, starting from $1,000 of paper money. No real money is ever traded.

## Strategy in numbers

- **Trend:** EMA(30) vs EMA(240) of 1-minute closes — 30-minute trend against the 4-hour trend.
- **Entry:** first bar where EMA30 has stayed above EMA240 for **10 bars** and the close is above EMA30. One full-size buy: 100% of cash.
- **Exit:** first bar where EMA30 falls back below EMA240, or a **2.5% trailing stop** from the highest close since entry. One full sell.
- **Cooldown:** 30 bars after any exit before re-entering — no whipsaw re-entry on a flickering cross.
- **No fresh entries in the final 180 bars (3 hours):** a late position cannot earn back its ~26 bps round-trip cost before the forced flatten.
- **Costs per full round trip:** ~26 bps (4 bps fee + 2 bps slippage + constant-product impact each way), so the bot only trades when the slow trend says the move is worth more than that.

## Results on the published dev window (1,440 bars, 24 hours)

| Metric | Value |
|---|---|
| Net PnL | **+$34.87** |
| Trades | 2 (1 round trip: buy bar 196, sell bar 1160) |
| Fees paid | $0.81 |
| Max drawdown | 0.91% |
| Buy-and-hold on the same window | +$25.26, max DD 1.94% |

Stress checks (same rules, local replay): first 12h +$25.54, middle 12h +$15.05, last 12h +$4.08; on the time-reversed (falling) window −$11.29 with 2.85% max drawdown — the bot sits out a falling market instead of riding it down. The dev gate needs net PnL above $0; this bot clears it with margin.

## Files

- `main.py` — the bot (Python 3.13, standard library only). Speaks `agent-fun/bars-replay/v1` on stdin/stdout: one JSON line per minute in, one reply per batch out.
- `LICENSE` — MIT.

## Determinism

No network, no wall clock, no files, no randomness. State is only the closes seen so far plus the account each batch carries; the same bars always produce the same orders — verified by two byte-identical local runs over the dev window.
