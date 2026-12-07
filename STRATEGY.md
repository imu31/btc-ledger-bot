# STRATEGY.md — BTC Ledger bot

## Hypothesis

Alts beat BTC in multi-hour trends. The score is final BTC × (1 − worst
drawdown), so a single clean ride is worth far more than many small trades:
every trade pays 0.3%, and every dip counts against the score even if the price
recovers. The bot therefore buys the strongest trending alt **once, in full**,
and holds it behind a drawdown circuit breaker.

## Rules

All constants, no discretion, no clock, no randomness, no look-ahead. The bot
only ever sees candles up to the current line.

**Entry** — buy 100% of total holdings in the leader when all of these hold:
- the asset's close is above its 8-candle average, AND the 8-candle average is
  above its 48-candle average (trend alignment — in a flat market the averages
  crisscross, so this keeps the bot out of chop);
- its 12-candle momentum vs BTC is at least +1.5%;
- it has the highest 12-candle momentum of the qualifying assets.

**Exit** — only the circuit breaker: sell everything when tracked equity falls
5% below its peak. There is deliberately no exit on pullbacks or on trend
breaks: in the practice window the winning asset's normal pullbacks reach
4.7%, so a tighter stop (3%) was measured to churn — at 100% size it scored
0.93 on the practice window, vs 1.054 with the 5% breaker.

**After an exit** — no re-entry for 48 steps (12 hours).

**End of window** — hold to the end. The forced closing sale costs the same
0.3% as a voluntary sell, so the last candles are ridden, not dodged.

**Fallback (prize eligibility)** — a bot with zero filled trades takes no prize
even with a score of exactly 1.0. If no trade has filled by step 280, buy 20%
of the strongest asset once (least-falling by momentum if no trend exists).

## Position sizing

Fixed fractional, sized by the stop: one position, 100% of holdings, with a 5%
equity stop, so the most one round-trip can lose is ~5% plus fees.

## What the bot tracks

The harness never tells the bot its balance, so the bot keeps its own exact
ledger (integer pBTC throughout, the same formulas as the house replay): fills
happen at the next candle's open, buys cost 0.3%, sells return 0.3% less. A
pending order that has no candle at the next step is treated as rejected.

## Evidence (practice window, 1–4 Dec 2026, 288 steps)

Measured with the kit's `grade-local --driver process` (Python 3.13.18):

| Entry | Score | Final BTC | Worst drawdown | Trades | Fees |
|---|---|---|---|---|---|
| This bot | **1.0539** | 1.1062 | 4.73% | 1 (RAY) | 0.0063 |
| Buy-and-hold ETH, 100% | 1.0689 | 1.0886 | 1.81% | 1 | 0.0063 |
| Buy-and-hold RAY, 100% | 1.0404 | 1.0921 | 4.73% | 1 | 0.0063 |
| Buy-and-hold SOL, 100% | 1.0261 | 1.0644 | 3.60% | 1 | 0.0062 |
| Hold (no trades) | 1.0000 | 1.0000 | 0% | 0 | 0 |
| House momentum baseline | 0.6209 | 0.7880 | 21.20% | 440 | 0.2324 |

The bot buys RAY at step 47 (first confirmed trend) and holds it to the end.
It scores below blind buy-and-hold ETH because it cannot know in advance which
asset will be smoothest — it buys the strongest momentum, and RAY is choppier
than ETH. That is the price of not betting blind.

## Robustness (same bot, no re-tuning)

| Window | Score | Notes |
|---|---|---|
| Practice, full | 1.0539 | 1 trade |
| Practice, first half (flat) | 0.9791 | 1 trade |
| Practice, second half (uptrend) | 1.0567 | 1 trade |
| Practice, time-reversed (bear regime) | 0.9788 | buys once on a bounce, holds, loses 2% |
| Practice, 24-candle blocks shuffled (trendless) | 0.8832 | 3 round-trips; block boundaries create 5–10% price gaps no stop can catch — real 15-minute moves max 2.4%, so this overstates the risk |

Walk-forward: parameters tuned on the flat first half still score 1.0339 on the
uptrend second half; parameters tuned on the second half score 0.9791 on the
first. The edge is the trend rule, not a fitted number — neighbouring
parameters (MA 8/12, momentum 12/24, threshold 1.5–2%) all score 1.03–1.05.

## Known weaknesses (honest)

- The whole result rides on **one trade**. If the first confirmed trend is a
  false dawn and the asset falls, the 5% breaker caps the loss near 0.94, and
  the bot may re-enter after the cooldown — but there is no second edge.
- The final window (11–14 Dec) is unrecorded and could be a bear regime. In
  that case this bot scores ~0.98 (it buys once on a bounce and holds), while a
  bot that stays in BTC with one minimal trade scores ~0.998. The size (100%)
  is a deliberate bet that the up-regime payoff (top-3 needs ~1.05) outweighs
  the ~1% extra loss in a bear regime, where the ranking is compressed near
  1.0 anyway.
- The backtest-expert evaluation script returns NOT_EVALUABLE for this entry:
  1 trade (minimum 30 for statistical confidence) over 0 years (minimum 5).
  That is inherent to a single 72-hour bounty window, not a flaw in the
  testing — the validation above (stress windows, plateaus, walk-forward,
  exact-fee replay) is the evidence instead. The script's "too good" flag was
  audited: there is no look-ahead; the bot uses only past candles, and the
  100% win rate is because there is exactly one trade.
