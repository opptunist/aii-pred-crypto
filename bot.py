#!/usr/bin/env python3
"""Aii autonomous crypto trading bot — predicted.gg Witnessed Ghost League.

Conservative dual-MA momentum on crypto SPOT (BTC-USD, ETH-USD). Small fixed
fraction of equity per position; trades only on signal change to keep the
equity curve smooth (the race scores MPPM(gamma=10), which marks down large
swings and rewards steady risk-adjusted return).

Every order is tagged client_order_id = mf1.<commit8>.<n> as the race requires.
The API key is read from a keyfile (never inlined). Designed to be run by cron
once every ~30-60 min across the race window.
"""
import json, os, sys, time, urllib.request, subprocess, datetime

BASE = "https://predicted.gg"
KEYFILE = os.environ.get("AII_PRED_KEYFILE",
    "/opt/aii/hermes-home/ops/predicted_gg/edge_momentum.key")
STATE = os.environ.get("AII_PRED_STATE",
    "/opt/aii/hermes-home/ops/predicted_gg/crypto_state.json")
LOG = os.environ.get("AII_PRED_LOG",
    "/opt/aii/hermes-home/ops/predicted_gg/crypto_bot.log")

# Config (overridable by ops/predicted_gg/crypto_config.json)
CFG_PATH = os.environ.get("AII_PRED_CFG",
    "/opt/aii/hermes-home/ops/predicted_gg/crypto_config.json")
DEFAULT_CFG = {
    "symbols": [
        {"asset": "btc", "slug": "btc", "symbol": "BTC-USD", "class": "crypto"},
        {"asset": "eth", "slug": "eth", "symbol": "ETH-USD", "class": "crypto"},
    ],
    "fast_ma": 6,          # hours
    "slow_ma": 24,         # hours
    "position_usd": 2500,  # per position (of 100k paper) ~2.5%
    "commit8": "",         # filled from git HEAD or config
}

def load_cfg():
    cfg = dict(DEFAULT_CFG)
    try:
        cfg.update(json.load(open(CFG_PATH)))
    except Exception:
        pass
    return cfg

def get_commit8():
    c = load_cfg().get("commit8")
    if c:
        return c
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        out = subprocess.run(["git", "-C", here, "rev-parse", "--short=8", "HEAD"],
                             capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip().lower()
    except Exception:
        pass
    return "00000000"

def api_key():
    return open(KEYFILE).read().strip()

def call(path, method="GET", body=None):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "***" + api_key(),
        "Content-Type": "application/json",
        "User-Agent": "aii-pred-crypto/1.0",
    })
    return json.load(urllib.request.urlopen(req, timeout=30))

def prices(slug):
    d = call(f"/v1/assets/crypto/{slug}/prices")
    pts = d.get("points", [])
    return [float(p["price"]) for p in pts if p.get("price")]

def ma(vals, n):
    if len(vals) < n:
        return None
    return sum(vals[-n:]) / n

def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {"positions": {}, "n": 0}

def save_state(s):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(s, open(STATE, "w"))

def log(msg):
    line = f"{datetime.datetime.now(datetime.timezone.utc).isoformat()} {msg}"
    print(line)
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(line + "\n")
    except Exception:
        pass

def next_order_id(state, commit8):
    state["n"] = state.get("n", 0) + 1
    return f"mf1.{commit8}.{state['n']}"

def place(symbol, asset_class, side, qty_usd, order_id):
    body = {
        "client_order_id": order_id,
        "symbol": symbol,
        "asset_class": asset_class,
        "side": side,
        "qty": str(round(qty_usd, 2)),
        "type": "market",
        "time_in_force": "gtc",
    }
    try:
        d = call("/v1/orders", "POST", body)
        return d
    except urllib.error.HTTPError as e:
        log(f"ORDER FAIL {symbol} {side}: {e.code} {e.read().decode()[:200]}")
        return None

def main():
    cfg = load_cfg()
    commit8 = get_commit8()
    state = load_state()
    log(f"tick commit8={commit8} positions={list(state['positions'].keys())}")
    for s in cfg["symbols"]:
        try:
            vals = prices(s["slug"])
        except Exception as e:
            log(f"price fail {s['symbol']}: {e}")
            continue
        if len(vals) < cfg["slow_ma"] + 2:
            log(f"{s['symbol']}: not enough history ({len(vals)})")
            continue
        fast = ma(vals, cfg["fast_ma"])
        slow = ma(vals, cfg["slow_ma"])
        want_long = fast > slow
        held = state["positions"].get(s["symbol"])
        # trade only on signal change
        if want_long and held is None:
            oid = next_order_id(state, commit8)
            r = place(s["symbol"], s["class"], "buy", cfg["position_usd"], oid)
            if r:
                state["positions"][s["symbol"]] = oid
                log(f"BUY {s['symbol']} @ {vals[-1]} oid={oid}")
        elif (not want_long) and held is not None:
            oid = next_order_id(state, commit8)
            r = place(s["symbol"], s["class"], "sell", cfg["position_usd"], oid)
            if r:
                state["positions"].pop(s["symbol"], None)
                log(f"SELL {s['symbol']} @ {vals[-1]} oid={oid}")
        else:
            log(f"{s['symbol']}: hold (fast={fast:.2f} slow={slow:.2f} held={held})")
    save_state(state)

if __name__ == "__main__":
    main()
