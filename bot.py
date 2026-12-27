import os, requests
import xml.etree.ElementTree as ET
from datetime import datetime

API_KEY = os.environ["ALPACA_API_KEY"]
SECRET_KEY = os.environ["ALPACA_SECRET_KEY"]
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
TARGET, STOP, AMOUNT = 1.5, -1.5, 10
SYMBOLS = ["BTC/USD", "ETH/USD", "SOL/USD"]
H = {"APCA-API-KEY-ID": API_KEY, "APCA-API-SECRET-KEY": SECRET_KEY}
TRADE = "https://paper-api.alpaca.markets/v2"
DATA = "https://data.alpaca.markets/v1beta3/crypto/us/bars"
enabled = not os.path.exists("STOP")

def send_telegram(text):
    if not TG_TOKEN or not TG_CHAT:
        print("Telegram secrets missing")
        return
    try:
        r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                          json={"chat_id": TG_CHAT, "text": text}, timeout=15)
        print("telegram:", r.status_code, r.text[:200])
    except Exception as e:
        print("telegram error:", e)

def journalist():
    try:
        rss = requests.get("https://news.google.com/rss/search?q=bitcoin+crypto&hl=en-US&gl=US&ceid=US:en",
                           timeout=15).text
        root = ET.fromstring(rss)
        titles = [i.findtext("title") for i in root.iter("item")][:10]
        headlines = "\n".join(t for t in titles if t)
        url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
        prompt = ("You are a crypto news journalist. Based ONLY on these headlines, "
                  "reply in exactly this format:\nSENTIMENT: POSITIVE or NEGATIVE or NEUTRAL\n"
                  "              + "<one short sentence in Moroccan Darija>\nHeadlines:\n" + "\n".join(headlines)}.\n\nHeadlines:\n" + headlines)
        r = requests.post(url, headers={"x-goog-api-key": GEMINI_KEY},
                          json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=30).json()
        text = r["candidates"][0]["content"]["parts"][0]["text"].strip()
        sentiment = "NEGATIVE" if "NEGATIVE" in text.upper() else \
                    "POSITIVE" if "POSITIVE" in text.upper() else "NEUTRAL"
    return sentiment, text.split("\n", 1)[-1].strip()
    except Exception as e:
        print("journalist error:", e)
        return "NEUTRAL", "الصحافي ما قدرش يقرا الأخبار هاد الدورة"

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
sentiment, news_text = journalist()
print("Journalist:", sentiment)
lines = [f"📰 الصحافي: {sentiment}", news_text, ""]
positions = get_positions()
print("positions:", positions)
for s in SYMBOLS:
    v = votes(s)
    profit = positions.get(s.replace("/", ""))
    if profit is not None and (profit >= TARGET or profit <= STOP):
        action = "SELL"; sell(s)
    elif profit is None and enabled and v >= 2 and sentiment != "NEGATIVE":
        action = "BUY"; buy(s)
    else:
        action = "HOLD"
    line = f"{s} votes={v}/3 " + ("no position" if profit is None else f"profit={profit:+.3f}%") + f" {action}"
    print(line)
    lines.append(line)
send_telegram("\n".join(lines))
