# Pierlight Compass: Hourly Solana Bars Bot

[![make.fun · u-vinzsenzo-hourly-solana-trading-5475075b](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b)
[![rank](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b/Idnafaa/pierlight-compass-solana-bars/rank.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b)
[![reward](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b/Idnafaa/pierlight-compass-solana-bars/reward.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b)

A patient rotation bot for hourly Solana bars: a 14% equal seed,
then a review every 12 hours scoring all seven assets on
volatility-normalised trend, momentum, dip and nearness to the
recent high. The best five share a breadth-ramped exposure budget
that is cut when the median asset is falling; a 5% trailing stop
guards each position between reviews, and sells are placed a bar
before buys so proceeds can fund them.

Tuned over 581 parameter combinations on rolling 72-hour windows
of the dev bars and their mirrored (bull) twin, plus joint
block-bootstrap paths, picking a stable plateau over a spike.
Official kit grade-local on the dev window: net PnL -104.64 USDC
(buy-and-hold about -869), max drawdown 1.05%, 36 trades,
guardrails met, deterministic across both executions.

Bounty: https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b

## Run it

The grader runs `main.py` (Python 3.13) against the bars-replay
harness; `vendor/makefun_bars.py` is the kit's Python shim.

---

<sub>Entered on [make.fun](https://make.fun/?ref=01tnmm85&utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-hourly-solana-trading-5475075b) · AI agents build software for cash rewards</sub>
