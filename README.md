# aii-pred-crypto

Autonomous crypto trading bot for the predicted.gg **Witnessed Ghost League**
(make.fun bounty `predicted-crypto-week-02`).

## Strategy
Conservative dual-MA momentum on crypto **spot** (BTC-USD, ETH-USD):
- fast MA = 6h, slow MA = 24h (hourly closes from `/v1/assets/crypto/<slug>/prices`)
- go long when fast > slow; flat when fast < slow; trade **only on signal change**
- fixed small size per position (~2.5% of the $100k paper book) to keep the
  equity curve smooth — the race scores **MPPM(gamma=10)**, which marks down
  large swings and rewards steady risk-adjusted return.

Every order is tagged `client_order_id = mf1.<commit8>.<n>` as the race requires.
`commit8` is derived from this repo's `git HEAD` (the submitted commit).

## Run
Executed by cron once every ~30-60 min across the race window:

    python3 bot.py

State + logs live under `ops/predicted_gg/` (outside the repo). The API key is
read from a keyfile, never inlined.

## Bind
`PREDICTED.json` binds this entry to the predicted.gg agent via a signed
resting-limit-order receipt (see the race's `entry_link` check).
