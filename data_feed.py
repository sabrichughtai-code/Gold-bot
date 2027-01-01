import requests, numpy as np, pandas as pd, yfinance as yf, pytz

PKT = pytz.timezone("Asia/Karachi")

def get_exness_spot(offset=0.0):
    price, src = None, "Fallback"
    try:
        r = requests.get("https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/XAU/USD", timeout=1.5)
        if r.status_code == 200:
            p = r.json()[0].get("spreadProfilePrices", [])[0]
            bid, ask = float(p.get("bid", 0)), float(p.get("ask", 0))
            if bid > 1500:
                price, src = round((bid + ask) / 2.0 if ask > 0 else bid, 2), "Swissquote Spot"
    except Exception:
        pass
    if price is None:
        try:
            r = requests.get("https://api.gold-api.com/price/XAU", timeout=1.5)
            p = float(r.json().get("price", 0))
            if p > 1500:
                price, src = round(p, 2), "Gold-API Spot"
        except Exception:
            pass
    if price is None:
        try:
            r = requests.get("https://data-api.binance.vision/api/v3/ticker/price?symbol=PAXGUSDT", timeout=1.2)
            p = float(r.json().get("price", 0))
            if p > 1500:
                price, src = round(p, 2), "Binance Proxy"
        except Exception:
            pass
    return (round(price + float(offset), 2), src) if price else (None, src)

def fetch_candles(tf="5m", limit=150, auto_cal=True, offset=0.0):
    b_map = {"1m":"1m","3m":"3m","5m":"5m","15m":"15m","30m":"30m","1h":"1h","4h":"4h","1d":"1d"}
    df, feed = pd.DataFrame(), "Binance Vision"
    if tf in b_map:
        try:
            r = requests.get(f"https://data-api.binance.vision/api/v3/klines?symbol=PAXGUSDT&interval={b_map[tf]}&limit={limit}", timeout=2.0)
            if r.status_code == 200:
                df = pd.DataFrame(r.json(), columns=["ts","Open","High","Low","Close","Volume","ct","qv","tr","tb","tq","ig"])
                df["Time"] = pd.to_datetime(df["ts"], unit="ms", utc=True).dt.tz_convert(PKT)
                for c in ["Open","High","Low","Close","Volume"]: df[c] = df[c].astype(float)
                df = df[["Time","Open","High","Low","Close","Volume"]]
        except Exception:
            df = pd.DataFrame()
    if df.empty:
        o_map = {"1m":"1m","3m":"3m","5m":"5m","15m":"15m","30m":"30m","1h":"1H","4h":"4H","1d":"1D"}
        try:
            r = requests.get(f"https://www.okx.com/api/v5/market/candles?instId=XAUT-USDT&bar={o_map.get(tf,'5m')}&limit={min(limit,300)}", timeout=2.0)
            if r.status_code == 200:
                raw = r.json().get("data", [])[::-1]
                df = pd.DataFrame(raw, columns=["ts","Open","High","Low","Close","Volume","vc","vq","cf"])
                df["Time"] = pd.to_datetime(df["ts"].astype(float), unit="ms", utc=True).dt.tz_convert(PKT)
                for c in ["Open","High","Low","Close","Volume"]: df[c] = df[c].astype(float)
                df = df[["Time","Open","High","Low","Close","Volume"]]
                feed = "OKX Spot"
        except Exception:
            df = pd.DataFrame()
    if df.empty:
        try:
            yf_tf = "2m" if tf == "2m" else ("5m" if tf in ["1m","3m","5m"] else "15m")
            h = yf.Ticker("GC=F").history(period="5d", interval=yf_tf).reset_index()
            if not h.empty:
                tc = "Datetime" if "Datetime" in h.columns else "Date"
                df = h.rename(columns={tc:"Time"})[["Time","Open","High","Low","Close","Volume"]]
                df["Time"] = (df["Time"].dt.tz_localize("UTC") if df["Time"].dt.tz is None else df["Time"]).dt.tz_convert(PKT)
                feed = "Yahoo Fallback"
        except Exception:
            pass
    spot, s_src = get_exness_spot(0.0)
    if not df.empty:
        delta = ((spot - float(df["Close"].iloc[-1])) + float(offset)) if (auto_cal and spot) else float(offset)
        if abs(delta) > 0:
            for c in ["Open","High","Low","Close"]: df[c] = (df[c] + delta).round(2)
    live = float(df["Close"].iloc[-1]) if not df.empty else (spot or 0.0)
    return df, live, f"{feed} | {s_src}"

def get_macro_smt(gold_df):
    syms = {"DXY":"DX-Y.NYB","US10Y":"^TNX","WTI_OIL":"CL=F","NATGAS":"NG=F","SILVER":"SI=F"}
    macro, dxy_h = {}, pd.DataFrame()
    for k, s in syms.items():
        try:
            h = yf.Ticker(s).history(period="2d", interval="15m")
            if not h.empty:
                c, p = float(h["Close"].iloc[-1]), float(h["Close"].iloc[0])
                macro[k] = {"price": round(c, 3), "chg": round(((c - p) / p) * 100, 2) if p else 0.0}
                if k == "DXY": dxy_h = h
        except Exception:
            macro[k] = {"price": 0.0, "chg": 0.0}
    smt = "NONE"
    if len(gold_df) >= 20 and len(dxy_h) >= 20:
        if gold_df["Low"].iloc[-10:].min() < gold_df["Low"].iloc[-20:-10].min() and dxy_h["High"].iloc[-10:].max() < dxy_h["High"].iloc[-20:-10].max():
            smt = "BULLISH_SMT"
        elif gold_df["High"].iloc[-10:].max() > gold_df["High"].iloc[-20:-10].max() and dxy_h["Low"].iloc[-10:].min() > dxy_h["Low"].iloc[-20:-10].min():
            smt = "BEARISH_SMT"
    return macro, smt
