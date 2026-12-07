# BTC Ledger trading bot — make.fun "BTC Ledger: Trade 3 Assets, Keep the Most BTC".
#
# Hypothesis (one sentence): alts beat BTC in multi-hour trends, so buy the strongest
# trending alt once, in full, and hold it; the score (final BTC x (1 - drawdown))
# rewards a single clean ride far more than many small trades, because every trade
# pays 0.3% and every dip counts against the score.
#
# Rules (all constants, no discretion, no clock, no randomness):
#   - Entry: only when the asset's close is above its 8-candle average AND the
#     8-candle average is above its 48-candle average (trend alignment), AND its
#     12-candle momentum is at least +1.5% vs BTC. The leader is the qualifying
#     asset with the highest 12-candle momentum. Buy 100% of total holdings.
#   - Exit: only the circuit breaker — sell everything when tracked equity falls
#     5% below its peak. No exit on pullbacks: in the practice window the winner's
#     normal pullbacks reach 4.7%, so a tighter stop churns.
#   - After any exit, no re-entry for 48 steps (12 hours).
#   - Hold to the end: the forced closing sale costs the same 0.3% as a voluntary
#     sell, so the last candles are ridden, not dodged.
#   - Fallback for prize eligibility: if no trade has filled by step 280, buy 20%
#     of the strongest asset once (a bot with zero filled trades takes no prize
#     even with a score of exactly 1.0).
#
# The bot tracks its own ledger exactly (integer pBTC throughout, same formulas
# as the house replay): fills happen at the next candle's open, buys cost 0.3%,
# sells return 0.3% less. It never sees its balance from the harness, so it
# recomputes it from the fills it has seen. All arithmetic is integer-exact;
# there is no float, no time, no randomness, no file or network access, so two
# runs on the same candles give byte-identical decisions.
#
# Practice window (1-4 Dec 2026, grade-local): score 1.0539, final 1.1062 BTC,
# worst drawdown 4.73%, 1 filled trade, 0.0063 BTC fees. Baselines on the same
# window: hold 1.0000 (0 trades, ineligible for a prize), house momentum 0.6209.

import json
import sys

PBTC = 10 ** 12
STEP_MS = 15 * 60_000
UNIVERSE = ("ETH", "SOL", "RAY")

MA_S = 8          # short average, candles
MA_L = 48         # long average, candles (trend must be aligned: MA_S > MA_L)
MOM_N = 12        # momentum lookback, candles
MOM_ENTRY_NUM = 1015   # momentum >= +1.5%: close * 1000 >= close_ago * 1015
MOM_ENTRY_DEN = 1000
BUY_PCT = 100     # entry size, percent of total holdings
DD_NUM = 95       # circuit breaker: exit when equity * 100 < peak * 95 (5% drawdown)
DD_DEN = 100
COOLDOWN = 48     # steps without re-entry after any exit
FALLBACK_STEP = 280
FALLBACK_PCT = 20

HOLD = '{"action":"hold"}'


class Bot:
    def __init__(self):
        self.closes = {a: [] for a in UNIVERSE}
        self.qty = {a: 0 for a in UNIVERSE}
        self.btc = PBTC
        self.pending = {}        # asset -> (side, amount, step); buy amount = spend pBTC, sell amount = qty
        self.peak = PBTC
        self.trades_filled = 0
        self.cooldown_until = -1
        self.t0 = None
        self.step = 0

    def apply_fill(self, asset, step, open_):
        """A pending order decided at step-1 fills at this line's open; a later line
        means it was rejected (the asset had no candle at the next step)."""
        p = self.pending.get(asset)
        if p is None:
            return
        side, amount, pstep = p
        if step == pstep + 1:
            if side == "buy":
                q = ((amount * 9970 // 10000) * PBTC) // open_
                if q > 0:
                    self.btc -= amount
                    self.qty[asset] += q
                    self.trades_filled += 1
            else:
                gross = (amount * open_) // PBTC
                self.btc += gross * 9970 // 10000
                self.qty[asset] -= amount
                self.trades_filled += 1
            del self.pending[asset]
        elif step > pstep + 1:
            del self.pending[asset]

    def equity(self):
        e = self.btc
        for a in UNIVERSE:
            if self.qty[a] > 0 and self.closes[a]:
                e += (self.qty[a] * self.closes[a][-1]) // PBTC
        return e

    def average(self, asset, n):
        c = self.closes[asset]
        if len(c) < n:
            return None
        return sum(c[-n:]) // n

    def momentum_ok(self, asset):
        """12-candle momentum >= +1.5%, integer-exact: c/c0 >= 1.015."""
        c = self.closes[asset]
        if len(c) < MOM_N + 1:
            return False
        return c[-1] * MOM_ENTRY_DEN >= c[-1 - MOM_N] * MOM_ENTRY_NUM

    def momentum_cmp(self, a, b):
        """Compare 12-candle momentum of a vs b, integer-exact cross-multiplication.
        Returns 1 if a's is higher, -1 if b's is, 0 if equal."""
        ca, cb = self.closes[a], self.closes[b]
        left = ca[-1] * cb[-1 - MOM_N]
        right = cb[-1] * ca[-1 - MOM_N]
        return (left > right) - (left < right)

    def trend_up(self, asset):
        ma_s = self.average(asset, MA_S)
        if ma_s is None or self.closes[asset][-1] <= ma_s:
            return False
        ma_l = self.average(asset, MA_L)
        return ma_l is not None and ma_s > ma_l

    def leader(self):
        """Strongest qualifying asset, or None. Qualifying = trend aligned and
        momentum >= +1.5%."""
        best = None
        for b in UNIVERSE:
            if not self.momentum_ok(b) or not self.trend_up(b):
                continue
            if best is None or self.momentum_cmp(b, best) > 0:
                best = b
        return best

    def busy(self):
        return any(self.qty[a] > 0 for a in UNIVERSE) or any(
            s == "buy" for (s, _, _) in self.pending.values())

    def buy(self, asset, eq, pct):
        avail = self.btc - sum(a for (s, a, _) in self.pending.values() if s == "buy")
        spend = min(eq * pct // 100, avail)
        if spend <= 0:
            return HOLD
        p = spend * 100 // eq
        if p < 20:
            return HOLD
        if p > 100:
            p = 100
        self.pending[asset] = ("buy", spend, self.step)
        return '{"action":"buy","pct":%d}' % p

    def sell(self, asset):
        self.pending[asset] = ("sell", self.qty[asset], self.step)
        self.cooldown_until = self.step + COOLDOWN
        return '{"action":"sell","pct":100}'

    def decide(self, asset, t, open_, close):
        if self.t0 is None:
            self.t0 = t
        self.step = (t - self.t0) // STEP_MS
        self.apply_fill(asset, self.step, open_)
        self.closes[asset].append(close)
        eq = self.equity()
        if eq > self.peak:
            self.peak = eq

        if self.qty[asset] > 0:
            # Circuit breaker only: exit everything on a 5% equity drawdown.
            if eq * DD_DEN < self.peak * DD_NUM:
                return self.sell(asset)
            return HOLD

        if not self.busy() and self.step > self.cooldown_until:
            lead = self.leader()
            if lead == asset:
                return self.buy(asset, eq, BUY_PCT)
            if (self.step >= FALLBACK_STEP and self.trades_filled == 0
                    and not self.pending):
                if lead is None:
                    # No trend anywhere: buy the least-falling asset by momentum.
                    # Rank on a COMMON window (every asset truncated to the shortest
                    # history): within a step, later assets' lines have not arrived
                    # yet, and ranking on mixed freshness always favours the next
                    # asset in line order, so the fallback would never fire.
                    n = min(len(self.closes[b]) for b in UNIVERSE)
                    best = None
                    for b in UNIVERSE:
                        cc = self.closes[b][:n]
                        if len(cc) < MOM_N + 1:
                            continue
                        if best is None:
                            best = b
                        else:
                            bc = self.closes[best][:n]
                            if cc[-1] * bc[-1 - MOM_N] > bc[-1] * cc[-1 - MOM_N]:
                                best = b
                    lead = best
                if lead == asset:
                    return self.buy(asset, eq, FALLBACK_PCT)
        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        decision = HOLD
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            c = None
        if isinstance(c, dict):
            asset, t = c.get("asset"), c.get("t")
            open_, close = c.get("open"), c.get("close")
            if (isinstance(asset, str) and asset in UNIVERSE and type(t) is int
                    and isinstance(open_, str) and open_.isascii() and open_.isdigit()
                    and isinstance(close, str) and close.isascii() and close.isdigit()
                    and len(open_) <= 20 and len(close) <= 20):
                decision = bot.decide(asset, t, int(open_), int(close))
        out.write(decision + "\n")
        out.flush()


main()
