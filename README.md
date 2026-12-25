[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b/FOX0740/makefun-pump-dec24-1225/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b/FOX0740/makefun-pump-dec24-1225/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b)

# Early Surge Sniper — Pump.fun 6H Paper Sprint

Entry for https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b

Paper-trading bot for the `pumpfun-replay/v2` harness. It watches fresh
bonding curves and buys one small cap-limited stake only when a coin shows
early, real buy pressure: under ~8 minutes old, real reserve 1–12 SOL and
up at least 60% over the last ~120 slots, price 1.15–4.5x launch. Exits are
mechanical: take profit at 1.45x value/cost, stop at 0.75x, trail winners,
bail on reserve bleed, time-stop stale positions. At most five open
positions, one entry per coin, breadth across fresh coins clears the
20-coin round-trip guardrail. Parameters were tuned on the kit's dev
window with `grade-local`; later/more selective entries graded worse.

`main.py` is the strategy (Python standard library only);
`vendor/makefun_bot.py` is the kit's protocol shim. Paper money only.
