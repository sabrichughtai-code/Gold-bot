import os
import json
import base64
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from io import StringIO

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pytz
import requests
import streamlit as st
import yfinance as yf

st.set_page_config(
    page_title="XAU/USD Hybrid Quant Gold Bot v9",
    page_icon="🥇",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
.main { background-color: #0e1117; }
.signal-card-long {
    background: linear-gradient(135deg, #0d3b26 0%, #145a3a 100%);
    border: 2px solid #2ea043;
    border-radius: 12px;
    padding: 18px;
    color: #ffffff;
    margin-bottom: 12px;
}
.signal-card-short {
    background: linear-gradient(135deg, #4a1218 0%, #731c24 100%);
    border: 2px solid #f85149;
    border-radius: 12px;
    padding: 18px;
    color: #ffffff;
    margin-bottom: 12px;
}
.signal-card-wait {
    background-color: #161b22;
    border: 1px solid #8b949e;
    border-radius: 12px;
    padding: 18px;
    color: #c9d1d9;
    margin-bottom: 12px;
}
.levels-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
    gap: 10px;
    background: rgba(0, 0, 0, 0.28);
    padding: 12px;
    border-radius: 8px;
    text-align: center;
    margin-top: 10px;
}
.news-item {
    background-color: #161b22;
    border-left: 4px solid #30363d;
    padding: 10px 14px;
    border-radius: 6px;
    margin-bottom: 8px;
}
</style>
""", unsafe_allow_html=True)

PKT = pytz.timezone("Asia/Karachi")

DEFAULT_WEIGHTS = {
    "htf_trend": 25.0,
    "ema_vwap": 20.0,
    "alligator_ichimoku": 20.0,
    "supertrend_rsi": 15.0,
    "smc_ict": 12.0,
    "volume_flow": 8.0,
    "killzone_bonus": 5.0
}

def get_github_config():
    try:
        token = st.secrets.get("GITHUB_TOKEN", "")
        repo = st.secrets.get("GITHUB_REPO", "")
        branch = st.secrets.get("GITHUB_BRANCH", "main")
        if token and repo:
            return token.strip(), repo.strip(), branch.strip()
    except Exception:
        pass
    return "", "", "main"

def github_read_file(filepath):
    token, repo, branch = get_github_config()
    if not token or not repo:
        if os.path.exists(filepath):
            with open(filepath, "r", encoding="utf-8") as f:
                return f.read(), None
        return None, None
    url = f"https://api.github.com/repos/{repo}/contents/{filepath}?ref={branch}"
    headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
    try:
        r = requests.get(url, headers=headers, timeout=6)
        if r.status_code == 200:
            data = r.json()
            content = base64.b64decode(data["content"]).decode("utf-8")
            return content, data.get("sha")
    except Exception:
        pass
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read(), None
    return None, None

def github_write_file(filepath, content_str, commit_msg):
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content_str)
    token, repo, branch = get_github_config()
    if not token or not repo:
        return False, "Saved locally (GitHub Secrets not configured)"
    _, sha = github_read_file(filepath)
    url = f"https://api.github.com/repos/{repo}/contents/{filepath}"
    headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
    payload = {
        "message": commit_msg,
        "content": base64.b64encode(content_str.encode("utf-8")).decode("utf-8"),
        "branch": branch
    }
    if sha:
        payload["sha"] = sha
    try:
        r = requests.put(url, headers=headers, json=payload, timeout=8)
        if r.status_code in (200, 201):
            return True, "Synced to GitHub repository"
        return False, f"GitHub API HTTP {r.status_code}"
    except Exception as e:
        return False, f"GitHub sync error: {e}"

def load_weights():
    raw, _ = github_read_file("bot_weights.json")
    if raw:
        try:
            loaded = json.loads(raw)
            merged = DEFAULT_WEIGHTS.copy()
            merged.update({k: float(v) for k, v in loaded.items() if k in merged})
            return merged
        except Exception:
            pass
    return DEFAULT_WEIGHTS.copy()

def load_trade_history():
    raw, _ = github_read_file("trade_history.csv")
    cols = [
        "id", "timestamp_pkt", "timeframe", "side", "score", "entry", "sl",
        "tp1", "tp2", "status", "pnl_usd", "lot_oz", "session", "triggers"
    ]
    if raw and raw.strip():
        try:
            df = pd.read_csv(StringIO(raw))
            for c in cols:
                if c not in df.columns:
                    df[c] = ""
            return df[cols]
        except Exception:
            pass
    return pd.DataFrame(columns=cols)

def save_trade_history(df):
    return github_write_file("trade_history.csv", df.to_csv(index=False), "Update trade_history.csv from XAUUSD Bot v9")

if "weights" not in st.session_state:
    st.session_state.weights = load_weights()
if "trade_df" not in st.session_state:
    st.session_state.trade_df = load_trade_history()
if "locked_signal" not in st.session_state:
    st.session_state.locked_signal = None

@st.cache_data(ttl=2)
def get_spot_reference_price():
    try:
        r = requests.get("https://api.gold-api.com/price/XAU", timeout=3)
        if r.status_code == 200:
            val = float(r.json().get("price", 0))
            if val > 1000:
                return val, "Gold-API Spot"
    except Exception:
        pass
    for ticker in ["GC=F", "XAUUSD=X"]:
        try:
            df_ref = yf.download(ticker, period="1d", interval="1m", progress=False)
            if df_ref is not None and not df_ref.empty:
                if isinstance(df_ref.columns, pd.MultiIndex):
                    df_ref.columns = df_ref.columns.get_level_values(0)
                val = float(df_ref["Close"].dropna().iloc[-1])
                if val > 1000:
                    return val, f"Yahoo ({ticker})"
        except Exception:
            pass
    return None, None

def fetch_binance_klines(interval="5m", limit=240):
    url = "https://data-api.binance.vision/api/v3/klines"
    r = requests.get(url, params={"symbol": "PAXGUSDT", "interval": interval, "limit": limit}, timeout=5)
    r.raise_for_status()
    cols = ["OpenTime", "Open", "High", "Low", "Close", "Volume", "CloseTime", "QuoteVol", "Trades", "TakerBase", "TakerQuote", "Ignore"]
    df = pd.DataFrame(r.json(), columns=cols)
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        df[c] = df[c].astype(float)
    df["Datetime"] = pd.to_datetime(df["OpenTime"], unit="ms", utc=True).dt.tz_convert(PKT)
    df.set_index("Datetime", inplace=True)
    return df[["Open", "High", "Low", "Close", "Volume"]]

def fetch_okx_candles(bar="5m", limit=240):
    url = "https://www.okx.com/api/v5/market/candles"
    r = requests.get(url, params={"instId": "XAUT-USDT", "bar": bar, "limit": limit}, timeout=5)
    r.raise_for_status()
    rows = r.json().get("data", [])
    rows.reverse()
    cols = ["Time", "Open", "High", "Low", "Close", "Volume", "VolCcy", "VolCcyQuote", "Confirm"]
    df = pd.DataFrame(rows, columns=cols)
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        df[c] = df[c].astype(float)
    df["Datetime"] = pd.to_datetime(df["Time"].astype(np.int64), unit="ms", utc=True).dt.tz_convert(PKT)
    df.set_index("Datetime", inplace=True)
    return df[["Open", "High", "Low", "Close", "Volume"]]

def fetch_kucoin_candles(ktype="5min"):
    url = "https://api.kucoin.com/api/v1/market/candles"
    r = requests.get(url, params={"symbol": "PAXG-USDT", "type": ktype}, timeout=5)
    r.raise_for_status()
    rows = r.json().get("data", [])
    rows.reverse()
    cols = ["Time", "Open", "Close", "High", "Low", "Volume", "Turnover"]
    df = pd.DataFrame(rows, columns=cols)
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        df[c] = df[c].astype(float)
    df["Datetime"] = pd.to_datetime(df["Time"].astype(np.int64), unit="s", utc=True).dt.tz_convert(PKT)
    df.set_index("Datetime", inplace=True)
    return df[["Open", "High", "Low", "Close", "Volume"]]

def fetch_yahoo_candles(interval="5m", period="5d"):
    df = yf.download("GC=F", period=period, interval=interval, progress=False)
    if df is None or df.empty:
        raise ValueError("Empty Yahoo feed")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC").tz_convert(PKT)
    else:
        df.index = df.index.tz_convert(PKT)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()

def resample_ohlcv(df, rule):
    return df.resample(rule).agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()

@st.cache_data(ttl=2)
def get_calibrated_ohlcv(tf="5m", auto_calibrate=True, manual_offset=0.0):
    tf_map = {
        "1m": ("1m", "1m", "1min", "1m", "1d", None),
        "2m": ("1m", "1m", "1min", "2m", "1d", "2min"),
        "3m": ("3m", "3m", "3min", "5m", "2d", None),
        "5m": ("5m", "5m", "5min", "5m", "5d", None),
        "15m": ("15m", "15m", "15min", "15m", "5d", None),
        "30m": ("30m", "30m", "30min", "30m", "1mo", None),
        "1h": ("1h", "1H", "1hour", "1h", "1mo", None),
        "4h": ("4h", "4H", "4hour", "1h", "3mo", "4h"),
        "1d": ("1d", "1D", "1day", "1d", "6mo", None),
    }
    b_int, o_int, ku_int, y_int, y_per, res_rule = tf_map.get(tf, ("5m", "5m", "5min", "5m", "5d", None))
    df, src = None, "Unavailable"
    for fn, arg, label in [
        (lambda: fetch_binance_klines(b_int, 250), None, "Binance Spot (PAXG/USDT)"),
        (lambda: fetch_okx_candles(o_int, 250), None, "OKX (XAUT/USDT)"),
        (lambda: fetch_kucoin_candles(ku_int), None, "KuCoin (PAXG/USDT)"),
        (lambda: fetch_yahoo_candles(y_int, y_per), None, "Yahoo COMEX (GC=F)"),
    ]:
        if df is None or df.empty:
            try:
                df = fn()
                src = label
            except Exception:
                pass
    if df is None or df.empty:
        return pd.DataFrame(), "All feeds unreachable", 0.0
    if res_rule and (tf == "2m" or "Yahoo" in src):
        df = resample_ohlcv(df, res_rule)

    applied_offset = float(manual_offset)
    if auto_calibrate and "Yahoo" not in src and not df.empty:
        spot_val, spot_src = get_spot_reference_price()
        if spot_val is not None:
            diff = spot_val - float(df["Close"].iloc[-1])
            if abs(diff) < 120.0:
                applied_offset = round(diff + manual_offset, 2)
                src = f"{src} + Spot Calibrated ({spot_src})"
    if applied_offset != 0.0:
        for c in ["Open", "High", "Low", "Close"]:
            df[c] = df[c] + applied_offset
    return df, src, applied_offset

def compute_indicators(df):
    df = df.copy()
    close, high, low = df["Close"], df["High"], df["Low"]
    vol = df["Volume"].replace(0, 1.0)

    for span in [8, 13, 21, 50]:
        df[f"EMA{span}"] = close.ewm(span=span, adjust=False).mean()
    df["VWMA20"] = (close * vol).rolling(20, min_periods=1).sum() / vol.rolling(20, min_periods=1).sum()

    df["Date"] = df.index.date
    tp = (high + low + close) / 3.0
    df["VWAP"] = (tp * vol).groupby(df["Date"]).cumsum() / vol.groupby(df["Date"]).cumsum()

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    df["RSI"] = (100 - (100 / (1 + (gain / loss.replace(0, np.nan))))).fillna(50.0)

    tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    df["ATR"] = tr.ewm(alpha=1 / 14, adjust=False).mean()

    med = (high + low) / 2.0
    df["Alligator_Jaw"] = med.ewm(alpha=1 / 13, adjust=False).mean().shift(8)
    df["Alligator_Teeth"] = med.ewm(alpha=1 / 8, adjust=False).mean().shift(5)
    df["Alligator_Lips"] = med.ewm(alpha=1 / 5, adjust=False).mean().shift(3)

    tenkan = (high.rolling(9).max() + low.rolling(9).min()) / 2.0
    kijun = (high.rolling(26).max() + low.rolling(26).min()) / 2.0
    df["Ichimoku_Tenkan"] = tenkan
    df["Ichimoku_Kijun"] = kijun
    df["Ichimoku_SpanA"] = ((tenkan + kijun) / 2.0).shift(26)
    df["Ichimoku_SpanB"] = ((high.rolling(52).max() + low.rolling(52).min()) / 2.0).shift(26)

    atr_st = tr.ewm(alpha=1 / 10, adjust=False).mean()
    upper_b = med + 3.0 * atr_st
    lower_b = med - 3.0 * atr_st
    ub, lb = upper_b.copy(), lower_b.copy()
    st_dir = np.ones(len(df), dtype=int)
    st_val = np.zeros(len(df), dtype=float)
    for i in range(1, len(df)):
        ub.iloc[i] = upper_b.iloc[i] if (upper_b.iloc[i] < ub.iloc[i - 1] or close.iloc[i - 1] > ub.iloc[i - 1]) else ub.iloc[i - 1]
        lb.iloc[i] = lower_b.iloc[i] if (lower_b.iloc[i] > lb.iloc[i - 1] or close.iloc[i - 1] < lb.iloc[i - 1]) else lb.iloc[i - 1]
        if st_dir[i - 1] == 1:
            st_dir[i] = -1 if close.iloc[i] < lb.iloc[i] else 1
        else:
            st_dir[i] = 1 if close.iloc[i] > ub.iloc[i] else -1
        st_val[i] = lb.iloc[i] if st_dir[i] == 1 else ub.iloc[i]
    st_val[0] = lb.iloc[0]
    df["Supertrend"] = st_val
    df["Supertrend_Dir"] = st_dir

    df["OBV"] = (np.sign(close.diff()).fillna(0) * vol).cumsum()
    mfm = (((close - low) - (high - close)) / (high - low).replace(0, np.nan)).fillna(0)
    df["AD_Line"] = (mfm * vol).cumsum()
    return df

def analyze_ict_smc(df):
    if len(df) < 35:
        return {"sweep": "None", "fvg": "None", "bos": "None", "zone": "Equilibrium", "alligator_state": "Sleeping"}
    closed = df.iloc[:-1]
    last, prev = closed.iloc[-1], closed.iloc[-2]
    sw = closed.iloc[-24:-2]
    sh, sl = sw["High"].max(), sw["Low"].min()

    sweep = "None"
    if (last["Low"] < sl and last["Close"] > sl) or (prev["Low"] < sl and last["Close"] > sl):
        sweep = "Bullish SSL Sweep"
    elif (last["High"] > sh and last["Close"] < sh) or (prev["High"] > sh and last["Close"] < sh):
        sweep = "Bearish BSL Sweep"

    fvg = "None"
    c1, c2, c3 = closed.iloc[-3], closed.iloc[-2], closed.iloc[-1]
    if c3["Low"] > c1["High"] and c2["Close"] > c2["Open"]:
        fvg = f"Bullish FVG (${c1['High']:.2f}-${c3['Low']:.2f})"
    elif c3["High"] < c1["Low"] and c2["Close"] < c2["Open"]:
        fvg = f"Bearish FVG (${c3['High']:.2f}-${c1['Low']:.2f})"

    bos = "None"
    if last["Close"] > closed["High"].iloc[-8:-1].max():
        bos = "Bullish BOS/MSS"
    elif last["Close"] < closed["Low"].iloc[-8:-1].min():
        bos = "Bearish BOS/MSS"

    rh, rl = closed["High"].iloc[-50:].max(), closed["Low"].iloc[-50:].min()
    eq = (rh + rl) / 2.0
    zone = "Discount Zone" if last["Close"] < eq - (rh - rl) * 0.12 else ("Premium Zone" if last["Close"] > eq + (rh - rl) * 0.12 else "Equilibrium")

    jaw, teeth, lips = last["Alligator_Jaw"], last["Alligator_Teeth"], last["Alligator_Lips"]
    atr = max(float(last["ATR"]), 0.5)
    alligator_state = "Sleeping (Choppy)"
    if pd.notna(jaw) and pd.notna(teeth) and pd.notna(lips):
        if lips > teeth > jaw and (lips - jaw) > atr * 0.35:
            alligator_state = "Awake Bullish"
        elif lips < teeth < jaw and (jaw - lips) > atr * 0.35:
            alligator_state = "Awake Bearish"

    return {"sweep": sweep, "fvg": fvg, "bos": bos, "zone": zone, "alligator_state": alligator_state}

def get_pkt_session(now_pkt):
    hr = now_pkt.hour
    if 5 <= hr < 13:
        return "Asian Session"
    if 13 <= hr < 17:
        return "London Killzone"
    if 17 <= hr < 23:
        return "NY Overlap Killzone"
    return "Late NY / Rollover"

def compute_confluence(df_exec, df_15m, df_1h, smc, weights, now_pkt):
    c = df_exec.iloc[-2]
    c15 = df_15m.iloc[-2] if len(df_15m) >= 2 else c
    c1h = df_1h.iloc[-2] if len(df_1h) >= 2 else c
    long_pts, short_pts = 0.0, 0.0
    l_tags, s_tags = [], []

    w = weights["htf_trend"]
    if c1h["Close"] > c1h["EMA50"]:
        long_pts += w * 0.55; l_tags.append("1H Bullish (>EMA50)")
    else:
        short_pts += w * 0.55; s_tags.append("1H Bearish (<EMA50)")
    if c15["Close"] > c15["EMA21"]:
        long_pts += w * 0.45; l_tags.append("15m Bullish (>EMA21)")
    else:
        short_pts += w * 0.45; s_tags.append("15m Bearish (<EMA21)")

    w = weights["ema_vwap"]
    if c["EMA8"] > c["EMA13"] > c["EMA21"]:
        long_pts += w * 0.55; l_tags.append("EMA 8>13>21 Aligned")
    elif c["EMA8"] < c["EMA13"] < c["EMA21"]:
        short_pts += w * 0.55; s_tags.append("EMA 8<13<21 Aligned")
    if c["Close"] > c["VWAP"] and c["Close"] > c["VWMA20"]:
        long_pts += w * 0.45; l_tags.append("Above VWAP & VWMA20")
    elif c["Close"] < c["VWAP"] and c["Close"] < c["VWMA20"]:
        short_pts += w * 0.45; s_tags.append("Below VWAP & VWMA20")

    w = weights["alligator_ichimoku"]
    if smc["alligator_state"] == "Awake Bullish":
        long_pts += w * 0.50; l_tags.append("Alligator Awake Bullish")
    elif smc["alligator_state"] == "Awake Bearish":
        short_pts += w * 0.50; s_tags.append("Alligator Awake Bearish")
    sa, sb = c["Ichimoku_SpanA"], c["Ichimoku_SpanB"]
    if pd.notna(sa) and pd.notna(sb):
        if c["Close"] > max(sa, sb) and c["Ichimoku_Tenkan"] >= c["Ichimoku_Kijun"]:
            long_pts += w * 0.50; l_tags.append("Above Ichimoku Cloud")
        elif c["Close"] < min(sa, sb) and c["Ichimoku_Tenkan"] <= c["Ichimoku_Kijun"]:
            short_pts += w * 0.50; s_tags.append("Below Ichimoku Cloud")

    w = weights["supertrend_rsi"]
    if c["Supertrend_Dir"] == 1:
        long_pts += w * 0.55; l_tags.append("Supertrend Bullish")
    else:
        short_pts += w * 0.55; s_tags.append("Supertrend Bearish")
    rsi = float(c["RSI"])
    if 52 <= rsi <= 72:
        long_pts += w * 0.45; l_tags.append(f"RSI Bullish ({rsi:.1f})")
    elif 28 <= rsi <= 48:
        short_pts += w * 0.45; s_tags.append(f"RSI Bearish ({rsi:.1f})")

    w = weights["smc_ict"]
    if "Bullish" in smc["sweep"] or "Bullish" in smc["fvg"] or "Bullish" in smc["bos"]:
        long_pts += w * 0.70; l_tags.append(smc["sweep"] if "Bullish" in smc["sweep"] else smc["bos"])
    if "Bearish" in smc["sweep"] or "Bearish" in smc["fvg"] or "Bearish" in smc["bos"]:
        short_pts += w * 0.70; s_tags.append(smc["sweep"] if "Bearish" in smc["sweep"] else smc["bos"])
    if smc["zone"] == "Discount Zone":
        long_pts += w * 0.30; l_tags.append("Discount Zone")
    elif smc["zone"] == "Premium Zone":
        short_pts += w * 0.30; s_tags.append("Premium Zone")

    w = weights["volume_flow"]
    cp = df_exec.iloc[-5]
    if c["OBV"] > cp["OBV"] and c["AD_Line"] > cp["AD_Line"]:
        long_pts += w; l_tags.append("OBV + A/D Rising")
    elif c["OBV"] < cp["OBV"] and c["AD_Line"] < cp["AD_Line"]:
        short_pts += w; s_tags.append("OBV + A/D Falling")

    sess = get_pkt_session(now_pkt)
    if "Killzone" in sess:
        long_pts += weights["killzone_bonus"]; short_pts += weights["killzone_bonus"]
        l_tags.append(sess); s_tags.append(sess)

    tot = max(sum(weights.values()), 1.0)
    lp, sp = min(100, int(round((long_pts / tot) * 100))), min(100, int(round((short_pts / tot) * 100)))
    if lp >= sp:
        return "LONG", lp, sp, l_tags, c, sess
    return "SHORT", sp, lp, s_tags, c, sess

@st.cache_data(ttl=120)
def fetch_gold_breaking_news():
    topics = [
        ("Wars / Geopolitics", "gold price war attack missile middle east geopolitics"),
        ("Fed / FOMC / CPI / NFP", "gold price Federal Reserve FOMC CPI NFP interest rate"),
        ("IMF / UN / World Bank", "gold price IMF World Bank United Nations global economy"),
        ("Central Banks", "central bank gold reserves buying PBOC bullion"),
        ("Oil & Gas", "crude oil natural gas energy shock gold price"),
        ("China & India Demand", "China India gold demand jewelry physical bullion")
    ]
    b_kw = ["war", "attack", "strike", "cut", "dovish", "surge", "rally", "buying", "reserves", "crisis", "inflation", "tension", "sanction"]
    s_kw = ["hike", "hawkish", "strong dollar", "yields rise", "ceasefire", "peace", "drop", "fall", "slump", "rate hold"]
    articles, seen = [], set()
    for cat, q in topics:
        try:
            r = requests.get(f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl=en-US&gl=US&ceid=US:en", timeout=5)
            if r.status_code == 200:
                root = ET.fromstring(r.content)
                for item in root.findall(".//item")[:4]:
                    title = item.findtext("title", "").strip()
                    if not title or title in seen:
                        continue
                    seen.add(title)
                    tl = title.lower()
                    bh, sh = sum(w in tl for w in b_kw), sum(w in tl for w in s_kw)
                    impact = "🟢 BULLISH GOLD" if bh > sh else ("🔴 BEARISH GOLD" if sh > bh else "🟡 NEUTRAL / WATCH")
                    pub = item.findtext("pubDate", "").strip()
                    try:
                        dt_pkt = pd.to_datetime(pub).tz_convert(PKT).strftime("%d %b, %I:%M %p PKT")
                    except Exception:
                        dt_pkt = pub[:22]
                    articles.append({"category": cat, "title": title, "link": item.findtext("link", "").strip(), "time_pkt": dt_pkt, "impact": impact})
        except Exception:
            continue
    return articles[:18]

@st.cache_data(ttl=300)
def fetch_forexfactory_calendar():
    now_pkt = datetime.now(PKT)
    rows, shield, msg = [], False, ""
    try:
        r = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=6)
        if r.status_code == 200:
            for ev in r.json():
                if ev.get("country") == "USD" and ev.get("impact") in ["High", "Medium"]:
                    dt_pkt = pd.to_datetime(ev.get("date")).tz_convert(PKT)
                    if ev.get("impact") == "High" and abs((dt_pkt - now_pkt).total_seconds() / 60.0) <= 25:
                        shield, msg = True, f"{ev.get('title')} at {dt_pkt.strftime('%I:%M %p PKT')}"
                    rows.append({
                        "Date (PKT)": dt_pkt.strftime("%a, %d %b"),
                        "Time (PKT)": dt_pkt.strftime("%I:%M %p"),
                        "Impact": "🔴 HIGH" if ev.get("impact") == "High" else "🟠 MED",
                        "Event": ev.get("title", ""),
                        "Forecast": ev.get("forecast") or "-",
                        "Previous": ev.get("previous") or "-"
                    })
    except Exception:
        pass
    return pd.DataFrame(rows), shield, msg

@st.cache_data(ttl=60)
def fetch_macro_assets():
    tickers = {"DXY (US Dollar)": "DX-Y.NYB", "US 10Y Yield (%)": "^TNX", "WTI Crude Oil ($)": "CL=F", "Natural Gas ($)": "NG=F", "Silver ($)": "SI=F"}
    out = {}
    for lbl, sym in tickers.items():
        try:
            df = yf.download(sym, period="2d", interval="15m", progress=False)
            if df is not None and len(df) >= 2:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                s = df["Close"].dropna()
                cur, prev = float(s.iloc[-1]), float(s.iloc[-8]) if len(s) >= 8 else float(s.iloc[0])
                out[lbl] = (cur, ((cur - prev) / prev) * 100 if prev else 0.0)
            else:
                out[lbl] = (None, 0.0)
        except Exception:
            out[lbl] = (None, 0.0)
    return out

@st.cache_data(ttl=15)
def compute_9tf_pivots(auto_cal, manual_off):
    rows = []
    for tf in ["1m", "2m", "3m", "5m", "15m", "30m", "1h", "4h", "1d"]:
        df, _, _ = get_calibrated_ohlcv(tf, auto_cal, manual_off)
        if df is not None and len(df) >= 2:
            b = df.iloc[-2]
            h, l, c = float(b["High"]), float(b["Low"]), float(b["Close"])
            pp = (h + l + c) / 3.0
            rows.append({
                "Timeframe": tf.upper(),
                "S2": f"${pp - (h - l):,.2f}",
                "S1": f"${2 * pp - h:,.2f}",
                "Pivot (PP)": f"${pp:,.2f}",
                "R1": f"${2 * pp - l:,.2f}",
                "R2": f"${pp + (h - l):,.2f}"
            })
    return pd.DataFrame(rows)

with st.sidebar:
    st.title("⚙️ Gold Quant Bot v9")
    exec_tf = st.selectbox("Execution Timeframe", ["5m", "15m", "3m", "1m", "30m", "1h"], index=0)
    min_score = st.slider("Min Confluence Score (%)", 65, 92, 75, 1)
    hold_mins = st.slider("Signal Lock Timer (Mins)", 10, 60, 20, 5)
    lot_oz = st.number_input("Position Size (Ounces / lot_oz)", min_value=0.01, max_value=100.0, value=0.10, step=0.01, format="%.2f")
    st.markdown("---")
    auto_cal = st.checkbox("Auto-Calibrate to XAU/USD Spot", value=True)
    manual_off = st.number_input("Manual Broker Offset ($)", value=0.0, step=0.5, format="%.2f")
    live_stream = st.checkbox("Live 2-Second Refresh", value=True)
    if st.button("🔓 Unlock Active Signal", use_container_width=True):
        st.session_state.locked_signal = None
        st.toast("Active signal unlocked!", icon="✅")

st.title("🥇 XAU/USD Hybrid Quant Gold Bot v9 (PKT)")

@st.fragment(run_every=(2 if live_stream else None))
def render_live_dashboard():
    now_pkt = datetime.now(PKT)
    df_exec, src_name, applied_off = get_calibrated_ohlcv(exec_tf, auto_cal, manual_off)
    df_15m, _, _ = get_calibrated_ohlcv("15m", auto_cal, manual_off)
    df_1h, _, _ = get_calibrated_ohlcv("1h", auto_cal, manual_off)
    if df_exec.empty:
        st.error("⚠️ Live XAU/USD data feeds temporarily unreachable. Retrying...")
        return

    df_exec = compute_indicators(df_exec)
    df_15m = compute_indicators(df_15m) if not df_15m.empty else df_exec
    df_1h = compute_indicators(df_1h) if not df_1h.empty else df_exec

    live_price = float(df_exec["Close"].iloc[-1])
    closed_time = df_exec.index[-2].strftime("%I:%M %p PKT")
    smc = analyze_ict_smc(df_exec)
    news_df, shield_active, shield_msg = fetch_forexfactory_calendar()
    bias, best_score, opp_score, reasons, confirmed_bar, session_name = compute_confluence(df_exec, df_15m, df_1h, smc, st.session_state.weights, now_pkt)

    tdf = st.session_state.trade_df
    if not tdf.empty and "OPEN" in tdf["status"].values:
        updated = False
        for idx, row in tdf[tdf["status"] == "OPEN"].iterrows():
            tp1_v, sl_v, ent_v = float(row["tp1"]), float(row["sl"]), float(row["entry"])
            oz_v = float(row["lot_oz"]) if pd.notna(row["lot_oz"]) else lot_oz
            if (row["side"] == "LONG" and live_price >= tp1_v) or (row["side"] == "SHORT" and live_price <= tp1_v):
                tdf.at[idx, "status"], tdf.at[idx, "pnl_usd"], updated = "WIN", round(abs(tp1_v - ent_v) * oz_v, 2), True
            elif (row["side"] == "LONG" and live_price <= sl_v) or (row["side"] == "SHORT" and live_price >= sl_v):
                tdf.at[idx, "status"], tdf.at[idx, "pnl_usd"], updated = "LOSS", round(-abs(ent_v - sl_v) * oz_v, 2), True
        if updated:
            st.session_state.trade_df = tdf
            save_trade_history(tdf)

    locked = st.session_state.locked_signal
    if locked is not None:
        elapsed_min = (now_pkt - locked["timestamp"]).total_seconds() / 60.0
        if (locked["side"] == "LONG" and live_price >= locked["tp1"]) or (locked["side"] == "SHORT" and live_price <= locked["tp1"]):
            locked["status"] = "✅ TP1 HIT (Move SL to Safe Breakeven)"
        elif (locked["side"] == "LONG" and live_price <= locked["sl"]) or (locked["side"] == "SHORT" and live_price >= locked["sl"]):
            locked["status"] = "❌ STOP LOSS HIT"
        elif elapsed_min >= hold_mins:
            st.session_state.locked_signal = None
            locked = None

    if locked is None and not shield_active and best_score >= min_score:
        risk_pts = max(3.0, min(15.0, round(float(confirmed_bar["ATR"]) * 1.5, 2)))
        entry = round(live_price, 2)
        if bias == "LONG":
            sl, be, tp1, tp2 = round(entry - risk_pts, 2), round(entry + risk_pts * 0.75, 2), round(entry + risk_pts * 1.5, 2), round(entry + risk_pts * 2.5, 2)
        else:
            sl, be, tp1, tp2 = round(entry + risk_pts, 2), round(entry - risk_pts * 0.75, 2), round(entry - risk_pts * 1.5, 2), round(entry - risk_pts * 2.5, 2)
        sig_id = now_pkt.strftime("%Y%m%d%H%M%S")
        locked = {
            "id": sig_id, "side": bias, "score": best_score, "entry": entry, "sl": sl, "be": be, "tp1": tp1, "tp2": tp2,
            "risk_pts": risk_pts, "reasons": reasons, "timestamp": now_pkt, "session": session_name,
            "status": f"🔒 LOCKED ACTIVE ({hold_mins}m Anti-Repaint)"
        }
        st.session_state.locked_signal = locked
        new_row = pd.DataFrame([{
            "id": sig_id, "timestamp_pkt": now_pkt.strftime("%Y-%m-%d %I:%M %p"), "timeframe": exec_tf, "side": bias,
            "score": best_score, "entry": entry, "sl": sl, "tp1": tp1, "tp2": tp2, "status": "OPEN", "pnl_usd": 0.0,
            "lot_oz": lot_oz, "session": session_name, "triggers": " | ".join(reasons)
        }])
        st.session_state.trade_df = pd.concat([new_row, st.session_state.trade_df], ignore_index=True)
        save_trade_history(st.session_state.trade_df)

    st.caption(f"Feed: **{src_name}** | Offset: **${applied_off:+.2f}** | Confirmed Candle: **{closed_time}** | Session: **{session_name}** | PKT: **{now_pkt.strftime('%I:%M:%S %p')}**")
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Live XAU/USD", f"${live_price:,.2f}")
    m2.metric("Long Confluence", f"{best_score if bias == 'LONG' else opp_score}%")
    m3.metric("Short Confluence", f"{best_score if bias == 'SHORT' else opp_score}%")
    m4.metric("Alligator", smc["alligator_state"].split(" ")[0])
    m5.metric("ICT Zone", smc["zone"].split(" ")[0])

    if shield_active:
        st.error(f"🛡️ **25-MIN HIGH-IMPACT NEWS SHIELD ACTIVE:** {shield_msg}")

    tab1, tab2, tab3, tab4 = st.tabs(["📈 Live Trade & Chart", "📰 Breaking News", "📐 9-Timeframe S/R & Macro", "🧠 AI Self-Audit & Approve"])

    with tab1:
        if locked is not None:
            card_cls = "signal-card-long" if locked["side"] == "LONG" else "signal-card-short"
            title_txt = "🟢 STRONG LONG (BUY)" if locked["side"] == "LONG" else "🔴 STRONG SHORT (SELL)"
            rem_min = max(0, int(hold_mins - (now_pkt - locked["timestamp"]).total_seconds() / 60.0))
            r_pts = locked["risk_pts"]
            st.markdown(f"""
            <div class="{card_cls}">
                <h3 style="margin:0;">{title_txt} — Score: {locked['score']}%</h3>
                <p style="margin:4px 0 8px 0; font-size:14px;"><b>{locked['status']}</b> • Hold Timer: <b>{rem_min}m left</b> • Size: <b>{lot_oz:.2f} oz</b></p>
                <div class="levels-grid">
                    <div><small>ENTRY</small><br><b style="font-size:18px;">${locked['entry']:,.2f}</b></div>
                    <div><small style="color:#ff9999;">STOP LOSS (-${r_pts * lot_oz:,.2f})</small><br><b style="font-size:18px;">${locked['sl']:,.2f}</b></div>
                    <div><small style="color:#ffd700;">SAFE BREAKEVEN</small><br><b style="font-size:18px;">${locked['be']:,.2f}</b></div>
                    <div><small style="color:#90ee90;">TP1 1:1.5 (+${r_pts * 1.5 * lot_oz:,.2f})</small><br><b style="font-size:18px;">${locked['tp1']:,.2f}</b></div>
                    <div><small style="color:#00ffcc;">TP2 1:2.5 (+${r_pts * 2.5 * lot_oz:,.2f})</small><br><b style="font-size:18px;">${locked['tp2']:,.2f}</b></div>
                </div>
                <p style="margin:10px 0 0 0; font-size:13px;"><b>Triggers:</b> {" • ".join(locked['reasons'])}</p>
            </div>""", unsafe_allow_html=True)
        else:
            est_risk = max(3.0, min(15.0, round(float(confirmed_bar["ATR"]) * 1.5, 2)))
            st.markdown(f"""
            <div class="signal-card-wait">
                <h4 style="margin:0;">⏳ SCANNING FOR {min_score}%+ CONFLUENCE (Best: {bias} {best_score}%)</h4>
                <p style="margin:6px 0 0 0; font-size:13px;">Est. Risk ({lot_oz:.2f} oz): <b>-${est_risk * lot_oz:,.2f}</b> SL vs <b>+${est_risk * 1.5 * lot_oz:,.2f}</b> TP1 • Drivers: <i>{" • ".join(reasons) if reasons else "Consolidation"}</i></p>
            </div>""", unsafe_allow_html=True)

        plot_df = df_exec.tail(90)
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.76, 0.24])
        fig.add_trace(go.Candlestick(x=plot_df.index, open=plot_df["Open"], high=plot_df["High"], low=plot_df["Low"], close=plot_df["Close"], name="XAU/USD"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["VWAP"], line=dict(color="#e040fb", width=1.6, dash="dot"), name="VWAP"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["Supertrend"], line=dict(color="#00e5ff", width=1.5), name="Supertrend"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["Alligator_Jaw"], line=dict(color="#2979ff", width=1.1), name="Jaw"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["Alligator_Teeth"], line=dict(color="#ff1744", width=1.1), name="Teeth"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["Alligator_Lips"], line=dict(color="#00e676", width=1.1), name="Lips"), row=1, col=1)
        if locked is not None:
            fig.add_hline(y=locked["entry"], line_color="#ffffff", annotation_text=f"ENTRY ${locked['entry']}", row=1, col=1)
            fig.add_hline(y=locked["sl"], line_color="#ff5252", line_dash="dash", annotation_text=f"SL ${locked['sl']}", row=1, col=1)
            fig.add_hline(y=locked["tp1"], line_color="#69f0ae", line_dash="dash", annotation_text=f"TP1 ${locked['tp1']}", row=1, col=1)
            fig.add_hline(y=locked["tp2"], line_color="#00e676", line_dash="dash", annotation_text=f"TP2 ${locked['tp2']}", row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["RSI"], line=dict(color="#b388ff", width=1.5), name="RSI 14"), row=2, col=1)
        fig.add_hline(y=70, line_color="#ff5252", line_dash="dot", row=2, col=1)
        fig.add_hline(y=30, line_color="#69f0ae", line_dash="dot", row=2, col=1)
        fig.update_layout(template="plotly_dark", height=520, xaxis_rangeslider_visible=False, margin=dict(l=8, r=8, t=16, b=8), legend=dict(orientation="h", y=1.02))
        st.plotly_chart(fig, use_container_width=True)

    with tab2:
        c1, c2 = st.columns([1.3, 1.0])
        with c1:
            st.subheader("🌍 Live Gold & Geopolitical Wire")
            for i, art in enumerate(fetch_gold_breaking_news(), 1):
                st.markdown(f"""<div class="news-item"><b>News #{i}</b> • <span style="color:#58a6ff;">{art['category']}</span> • <b>{art['impact']}</b><br><a href="{art['link']}" target="_blank" style="color:#f0f6fc; text-decoration:none;">{art['title']}</a><br><small style="color:#8b949e;">{art['time_pkt']}</small></div>""", unsafe_allow_html=True)
        with c2:
            st.subheader("📅 ForexFactory USD Calendar (PKT)")
            if not news_df.empty:
                st.dataframe(news_df, hide_index=True, use_container_width=True)
            else:
                st.info("No USD High/Medium events loaded right now.")

    with tab3:
        st.subheader("🌐 Intermarket Macro Radar")
        macro = fetch_macro_assets()
        mcols = st.columns(5)
        for idx, (lbl, (val, chg)) in enumerate(macro.items()):
            mcols[idx].metric(lbl, f"{val:,.2f}" if val is not None else "N/A", f"{chg:+.2f}%")
        st.markdown("---")
        st.subheader("📐 9-Timeframe Pivot Support & Resistance Matrix")
        piv_df = compute_9tf_pivots(auto_cal, manual_off)
        if not piv_df.empty:
            st.dataframe(piv_df, hide_index=True, use_container_width=True)

    with tab4:
        st.subheader("🧠 AI Trade Self-Audit & Rule Weight Optimizer")
        tok, rep, br = get_github_config()
        if tok and rep:
            st.success(f"Connected to GitHub Repo: `{rep}` (branch: `{br}`)")
        else:
            st.warning("GitHub Secrets not detected — running in local session storage mode.")

        tdf = st.session_state.trade_df
        closed_trades = tdf[tdf["status"].isin(["WIN", "LOSS"])]
        wins = len(closed_trades[closed_trades["status"] == "WIN"])
        losses = len(closed_trades[closed_trades["status"] == "LOSS"])
        total_closed = wins + losses
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Closed Trades", total_closed)
        a2.metric("Wins / Losses", f"{wins}W / {losses}L")
        a3.metric("Win Rate", f"{(wins / total_closed * 100) if total_closed else 0.0:.1f}%")
        a4.metric("Net P&L ($)", f"${float(closed_trades['pnl_usd'].sum()) if total_closed else 0.0:+,.2f}")

        rec_weights = st.session_state.weights.copy()
        audit_notes = []
        if total_closed >= 1:
            wt = " ".join(closed_trades[closed_trades["status"] == "WIN"]["triggers"].astype(str))
            lt = " ".join(closed_trades[closed_trades["status"] == "LOSS"]["triggers"].astype(str))
            for kw, w_key in [("1H", "htf_trend"), ("EMA 8", "ema_vwap"), ("Alligator", "alligator_ichimoku"), ("Supertrend", "supertrend_rsi"), ("Sweep", "smc_ict"), ("OBV", "volume_flow")]:
                if wt.count(kw) > lt.count(kw):
                    rec_weights[w_key] = round(min(35.0, rec_weights[w_key] + 1.5), 1)
                    audit_notes.append(f"Boost `{w_key}` (+1.5) due to higher win frequency on `{kw}`.")
                elif lt.count(kw) > wt.count(kw):
                    rec_weights[w_key] = round(max(4.0, rec_weights[w_key] - 1.5), 1)
                    audit_notes.append(f"Trim `{w_key}` (-1.5) due to higher loss frequency on `{kw}`.")
        if not audit_notes:
            audit_notes.append("Balanced baseline weights active. Complete more trades to refine adaptive adjustments.")
        for note in audit_notes[:5]:
            st.markdown(f"- {note}")

        st.dataframe(pd.DataFrame({
            "Rule Module": list(st.session_state.weights.keys()),
            "Current Weight": list(st.session_state.weights.values()),
            "Recommended Weight": [rec_weights[k] for k in st.session_state.weights.keys()]
        }), hide_index=True, use_container_width=True)

        cb1, cb2 = st.columns(2)
        with cb1:
            if st.button("✅ Approve & Apply Recommended Rule Weights", use_container_width=True):
                st.session_state.weights = rec_weights
                _, msg = github_write_file("bot_weights.json", json.dumps(rec_weights, indent=2), "Apply AI Self-Audit recommended rule weights")
                st.success(f"Weights updated! ({msg})")
        with cb2:
            st.download_button("⬇️ Download trade_history.csv", data=st.session_state.trade_df.to_csv(index=False).encode("utf-8"), file_name="trade_history.csv", mime="text/csv", use_container_width=True)

        st.markdown("### 📜 Recorded Signal & Trade History")
        if not st.session_state.trade_df.empty:
            st.dataframe(st.session_state.trade_df, hide_index=True, use_container_width=True)

render_live_dashboard()
