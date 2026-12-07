# TEST_LOG — BTC Ledger bot (bounty-03)

Built 7 Dec 2026. All numbers below are measured, not estimated. The simulator
(`dev/sim.py`) is an integer-exact replica of the house replay (`ledger.ts`);
it was validated against the kit's own baselines before any sweep.

## 0. Simulator validation (dev/validate_sim.py)

| Bot | Simulator | Kit's own measurement (RESEARCH.md) |
|---|---|---|
| hold | score 1.000000000000, 0 trades | 1.000000000000, 0 trades — EXACT |
| momentum baseline | score 0.620892344722, final 0.787967, DD 21.20%, 440 trades, fees 0.232408 | 0.620892344722, final 0.788, DD 21.20%, 440 trades, fees 0.232 — EXACT |

The simulator is faithful. All sweep scores below come from it; the finalist
was re-verified with the kit's own `grade-local` (§6).

## 1. Data facts that shaped the strategy (dev/explore.py)

- Practice window 1–4 Dec 2026: first half FLAT (ETH +0.06%, SOL −0.88%,
  RAY +0.39%), second half UP (ETH +9.44%, SOL +8.04%, RAY +9.43%).
- 24-candle momentum in the flat half never exceeded +1% for ETH/SOL
  (max +0.93%/+1.11%); RAY is noisier (51/120 steps above +1%, max +4.25%).
- Max single 15-minute move: ETH 1.81%, SOL 2.40%, RAY 1.69% — this matters
  for §5: the block-shuffled stress test creates 5–10% gaps that cannot happen
  in real 15-minute data.

## 2. Sweep stages (all on full + first-half + second-half + reversed + shuffled)

**v1 — plain trend bot** (entry on close > MA + momentum > 0, trend-break exit,
no threshold, no cooldown). Best full 0.957, worst-case 0.913, 26–36 trades.
FAILED: churned in the flat half, lost 8% in the bear (reversed) test.
Lesson: react to every candle and the fee + whipsaw eats the rally.

**v2 — threshold entry + cooldown + anti-martingale** (momentum ≥ 1–3%,
48-step cooldown, halve size after 2 losing round-trips). Best worst-case
0.982, best full 0.982–1.023, 6 trades. Better in bear (0.984) but still
below target: the trend-break exit fired on a 1-candle pullback at step 254
and the cooldown then missed the rest of the rally; the size-halving kicked in
after two tiny (~0.7%) noise losses, right before the real trend arrived.

**v3 — trend alignment + no trend-break exit** (close > MA8 > MA48, momentum
≥ 1.5%, exits only on drawdown). Best worst-case 0.955, best full 1.0455
(100% size), 2 trades. The plateau is wide: MA 8/12, momentum 12/24,
threshold 1.5–2% all score 1.03–1.05 — the edge is the rule, not a fitted
number.

**v4 — refinement around the plateau** (size × end-exit). Holding to the end
beats exiting at step 280/284 (forced sale costs the same 0.3%): full 1.0332
at 60%, 1.0437 at 80%, 1.0539 at 100%.

**Rank-mode test** — ranking by risk-adjusted momentum (momentum/volatility)
gave byte-identical results to raw momentum: at the entry moment only one
asset ever qualifies, so the ranking never chooses between assets. Dropped.

**Size decision (the judgement call).** Full / reversed / shuffled:
- 60%: 1.0332 / 0.9873 / 0.9555
- 80%: 1.0437 / 0.9830 / 0.8827
- 100%: 1.0539 / 0.9788 / 0.8731

Chosen: **100%**. Reasoning: in a bear/flat final window the winner stays in
BTC (~0.998) and this bot misses top-3 at any size (0.979–0.987), so the ~1%
extra bear loss costs almost nothing in ranking terms; in an up window the
prize is decided at the top and 100% (1.054) is the only size plausibly in the
top 3 (ceiling: blind buy-and-hold ETH 1.069). A 3% drawdown stop at 100% size
was tested and is a disaster (full 0.93, 7–11 trades — RAY's normal pullbacks
reach 4.7%), which is why the breaker is 5%.

## 3. Chosen parameters (locked, in main.py)

MA short 8, MA long 48, momentum lookback 12, momentum entry ≥ +1.5%,
buy 100%, drawdown breaker 5%, cooldown 48 steps, hold to end, fallback buy
20% at step 280. No rotation, no trailing stop, no momentum exit, no
trend-break exit.

## 4. Stress + walk-forward validation of the chosen config

| Window | Score | Final | Drawdown | Trades |
|---|---|---|---|---|
| Practice full | 1.0539 | 1.1062 | 4.73% | 1 |
| Practice first half (flat) | 0.9791 | 1.0109 | 3.15% | 1 |
| Practice second half (uptrend) | 1.0567 | — | — | 1 |
| Practice time-reversed (bear) | 0.9788 | 0.9963 | 1.75% | 1 |
| Practice blocks shuffled (trendless) | 0.8832 | 0.9548 | 7.50% | 6 |

Walk-forward (skill `walk-forward-validation`): parameters tuned on the flat
first half score 1.0339 on the uptrend second half; parameters tuned on the
second half score 0.9791 on the first. No collapse out-of-sample. Caveat,
stated honestly: the 288-step window contains a single regime change, so no
split can validate the trend rule on unseen data of the same kind; the stress
windows above are the real validation.

Backtest-expert evaluation script (`evaluate_backtest.py`, 1 trade, 100% win
rate, +9.7% avg win, 4.73% max drawdown, 0 years, 5 parameters, slippage
modelled exactly by the ledger): **quality 63/100, decision NOT_EVALUABLE**,
blocking reasons small_sample, short_test_period, too_good. Expected: the
skill's gates need 30+ trades over 5+ years; this bounty is one 72-hour window
with 1 trade by design. The "too_good" flag was audited for look-ahead bias:
none — the bot uses only past candles (verified by code inspection and by the
gap test, where removing a candle changes nothing it should not).

## 5. main.py end-to-end tests (dev/test_main.py, dev/test_fallback.py)

- **Determinism**: two runs over the 864 protocol lines give byte-identical
  decisions. `grade-local` also reproduced the run byte for byte (L1 regrade).
- **Full window via the real main.py as a subprocess**: score 1.053932,
  final 1.106236, DD 4.73%, 1 trade, fees 0.0063, 0 rejected — identical to
  the simulator, so the integer-only port is behaviourally identical to the
  swept design (no float anywhere in main.py).
- **Gap test** (RAY's candle removed at step 100): 863 decisions, no crash,
  lockstep kept, score 1.0539.
- **Fallback tests**: flat series → 1 trade, buy at step 280, score 0.9976;
  down series (−0.1%/step) → 1 trade, buy at step 280, score 0.9943;
  divergent-down series → fallback picks ETH (least-falling), score 0.9971.
- **First-half-only test** (144 steps): the 1 trade is the entry buy (100%
  RAY at step 47), not the fallback — the fallback only fires at step 280,
  which a 144-step window never reaches.
- **Bug found and fixed during testing**: the first fallback ranked assets on
  mixed-freshness windows (later assets' lines had not arrived yet in the
  step), so the "leader" was always the next asset in line order and the
  fallback never fired in a down market (0 trades, score 1.0000, ineligible).
  Fixed by ranking on a common window (all assets truncated to the shortest
  history). The fix is behaviour-preserving on the main path: full-window
  score unchanged at 1.053932.

## 6. Official grade-local (kit CLI, --driver process, Python 3.13.18)

```
bot       /tmp/btc-bot-test @ worktree@b8e1be7d047e
status    finished
score     1053931551778 pBTC
final BTC 1106236021719 pBTC, worst drawdown 47281 millionths
trading   1 trades (ETH 0, SOL 0, RAY 1), 0 of 864 decisions rejected, fees 6328694148 pBTC
bar       met (trades ok)
L1 regrade reproduced byte for byte
eligible  ranked yes
```

Note from the run: `result_sha256` cannot equal the server's because this VM
runs node v24.22.1 vs the server's v26.13.1 — that moves the hash, not the
score (the entry runs in the pinned python3.13 image on the server).

## 7. What was NOT done / remaining weaknesses

- The dev leaderboard was not checked (no browser access in this session) —
  the top-3 practice scores of other entries are unknown, so 1.0539 cannot be
  calibrated against the actual competition.
- The final window (11–14 Dec) is unrecorded; the strategy is one trade on one
  trend. If the first confirmed trend is a false dawn, the 5% breaker caps the
  loss near 0.94.
- `makefun check` (transcript gate) has not been run — that is the parent
  agent's step at submission, with the transcript bundle.
- Repo name used in README badges: `btc-ledger-bot` (proposed; the parent
  agent creates the repo — the badges must match the real repo name).
