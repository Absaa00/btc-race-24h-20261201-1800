# SPDX-License-Identifier: MIT
"""Slow-trend cbBTC bot for make.fun btc-race-24h-20261201-1800.

Paper-money bot (no real money) trading Coinbase Wrapped BTC (CBBTC) on
1-minute on-chain bars from the Orca Whirlpool, under agent-fun/bars-replay/v1.

Strategy -- follow the slow trend, trade rarely, never fight it:
  * Trend: EMA(30) of 1-minute closes vs EMA(240) (30 min vs 4 hours).
  * Enter (flat only): the first bar where EMA30 has been above EMA240 for 10
    bars running AND the close is above EMA30 -- the trend has turned up,
    held for 10 minutes, and price confirms it. One full-size buy: 100% of
    cash, long only, no leverage.
  * Exit (long only): the first bar where EMA30 falls back below EMA240, or a
    2.5% trailing stop from the highest close since entry (crash insurance for
    a drop faster than the slow EMA can see). One full sell of the position.
  * After any exit, wait 30 bars before re-entering, so a flickering cross
    cannot whipsaw the bot straight back in.
  * No fresh entries in the final 180 bars (3 hours): a position opened that
    late has no time to earn back its ~26 bps round-trip cost before the
    window's forced flatten at the last close.

Costs: every full-size round trip pays ~26 bps (4 bps fee + 2 bps modelled
slippage + constant-product impact each way), so the bot only trades when the
slow trend says the move is worth more than that. On the published dev
window this made +$34.87 on 2 trades with 0.91% max drawdown (local replay).

Determinism: standard library only, no network, no wall clock, no files, no
randomness. All state is the closes seen so far plus the account each batch
carries; the same bars always produce the same orders.
"""

import json
import sys

SYMBOL = "CBBTC"

# Strategy parameters (bars are 1 minute).
EMA_FAST = 30          # 30-minute trend
EMA_SLOW = 240         # 4-hour trend
CONFIRM_BARS = 10      # trend must hold this many bars before entry
TRAIL_BPS = 250        # trailing stop: 2.5% below the peak close since entry
COOLDOWN_BARS = 30     # bars to wait after an exit before re-entering
NO_ENTRY_LAST = 180    # no fresh entries in the final 180 bars
WINDOW_BARS = 1440     # the competition window is 1,440 one-minute bars
MAX_SLIPPAGE_BPS = 200  # 2%: generous vs 1-minute moves, rejects gap fills


class Bot:
    """One run of the bot: hello, then one reply per batch, then done."""

    def __init__(self, hello):
        self.cash = int(hello["capital"]["quote_units"])
        self.warmup_bars = int(hello.get("warmup_bars", 0))
        self._next_id = 1
        self._ema_fast = None
        self._ema_slow = None
        self._k_fast = 2.0 / (EMA_FAST + 1)
        self._k_slow = 2.0 / (EMA_SLOW + 1)
        self._up_run = 0        # consecutive bars with fast EMA above slow EMA
        self._cool_until = -1   # first seq on which re-entry is allowed again
        self._peak = None       # highest close since the current position opened
        self._seq = -1

    def _client_id(self):
        cid = "o%d" % self._next_id
        self._next_id += 1
        return cid

    def on_batch(self, batch):
        """Decide the orders for one batch; returns a list of wire orders."""
        self._seq = batch["seq"]
        account = batch["account"]
        self.cash = int(account["cash_quote_units"])
        positions = account.get("positions", [])
        held_qty = 0
        for p in positions:
            if p["symbol"] == SYMBOL:
                held_qty = int(p["qty"])
        bars = [b for b in batch.get("bars", []) if b["symbol"] == SYMBOL]
        if not bars:
            return []
        close = int(bars[-1]["c"])

        # Update the two EMAs from this close (seeded on the first close).
        if self._ema_fast is None:
            self._ema_fast = float(close)
            self._ema_slow = float(close)
        else:
            self._ema_fast = close * self._k_fast + self._ema_fast * (1.0 - self._k_fast)
            self._ema_slow = close * self._k_slow + self._ema_slow * (1.0 - self._k_slow)

        up = self._ema_fast > self._ema_slow
        self._up_run = self._up_run + 1 if up else 0

        if held_qty > 0:
            if self._peak is None:
                self._peak = close
            elif close > self._peak:
                self._peak = close
        else:
            self._peak = None

        # Warm-up batches cannot be traded on; orders decided on them are rejected.
        if self._seq < self.warmup_bars:
            return []
        # The last batch's orders would be rejected (after_end): stay quiet.
        if self._seq >= self.warmup_bars + WINDOW_BARS - 1:
            return []

        if held_qty == 0:
            last_entry_seq = self.warmup_bars + WINDOW_BARS - NO_ENTRY_LAST
            if self._seq >= last_entry_seq:
                return []
            if self._seq < self._cool_until:
                return []
            if self._up_run >= CONFIRM_BARS and close > self._ema_fast and self.cash > 0:
                return [{
                    "side": "buy",
                    "client_id": self._client_id(),
                    "symbol": SYMBOL,
                    "notional_quote_units": str(self.cash),
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }]
            return []

        # Long: exit on a trend break, or on the trailing stop.
        if self._peak is not None and close * 10000 < self._peak * (10000 - TRAIL_BPS):
            self._cool_until = self._seq + COOLDOWN_BARS
            return [self._sell_order(held_qty)]
        if not up:
            self._cool_until = self._seq + COOLDOWN_BARS
            return [self._sell_order(held_qty)]
        return []

    def _sell_order(self, qty):
        return {
            "side": "sell",
            "client_id": self._client_id(),
            "symbol": SYMBOL,
            "qty": str(qty),
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }


def main():
    bot = None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch":
            orders = bot.on_batch(msg)
            reply = json.dumps(
                {"type": "reply", "seq": msg["seq"], "orders": orders},
                separators=(",", ":"),
            )
            sys.stdout.write(reply + "\n")
            sys.stdout.flush()
        elif kind == "done":
            return 0
        else:
            raise ValueError("unknown message type: %r" % (kind,))
    return 0


if __name__ == "__main__":
    sys.exit(main())
