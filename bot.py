import os, requests
from datetime import datetime

API_KEY = os.environ["ALPACA_API_KEY"]
SECRET_KEY = os.environ["ALPACA_SECRET_KEY"]
TARGET, STOP, AMOUNT = 1.5, -1.5, 10
SYMBOLS = ["BTC/USD", "ETH/USD", "SOL/USD"]
H = {"APCA-API-KEY-ID": API_KEY, "APCA-API-SECRET-KEY": SECRET_KEY}
TRADE = "https://paper-api.alpaca.markets/v2"
DATA = "https://data.alpaca.markets/v1beta3/crypto/us/bars"
enabled = not os.path.exists("STOP")

def get_positions():
    r = requests.get(f"{TRADE}/positions", headers=H, timeout=15)
    print("positions status:", r.status_code)
    return {p["symbol"]: float(p["unrealized_plpc"]) * 100 for p in r.json()} if r.ok else {}

def get_closes(symbol):
    r = requests.get(DATA, headers=H, timeout=15,
                     params={"symbols": symbol, "timeframe": "1Min", "limit": 50})
    bars = r.json().get("bars", {}).get(symbol, []) if r.ok else []
    return [float(b["c"]) for b in bars]

def ema(values, n):
    k, e = 2 / (n + 1), values[0]
    for v in values[1:]:
        e = v * k + e * (1 - k)
    return e

def votes(symbol):
    c = get_closes(symbol)
    if len(c) < 30:
        return 0
    trend = ema(c, 9) > ema(c, 21)
    momentum = c[-1] > c[-6]
    gains = [max(c[i] - c[i-1], 0) for i in range(-14, 0)]
    losses = [max(c[i-1] - c[i], 0) for i in range(-14, 0)]
    rsi = 100 if sum(losses) == 0 else 100 - 100 / (1 + sum(gains) / sum(losses))
    return int(trend) + int(momentum) + int(45 < rsi < 70)

def buy(symbol):
    r = requests.post(f"{TRADE}/orders", headers=H, timeout=15, json={
        "symbol": symbol, "notional": str(AMOUNT),
        "side": "buy", "type": "market", "time_in_force": "gtc"})
    print("buy", symbol, r.status_code, r.text[:200])

def sell(symbol):
    r = requests.delete(f"{TRADE}/positions/{symbol.replace('/', '')}",
                        headers=H, timeout=15)
    print("sell", symbol, r.status_code, r.text[:200])

print(datetime.now(), "enabled:", enabled)
positions = get_positions()
for s in SYMBOLS:
    v = votes(s)
    profit = positions.get(s.replace("/", ""))
    if profit is not None and (profit >= TARGET or profit <= STOP):
        action = "SELL"; sell(s)
    elif profit is None and enabled and v >= 2:
        action = "BUY"; buy(s)
    else:
        action = "HOLD"
    print(s, f"{v}/3", "no position" if profit is None else f"{profit:+.3f}%", action)
