import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
import plotly.graph_objects as go
from datetime import datetime, timezone, timedelta
from streamlit_autorefresh import st_autorefresh

# --- PAGE CONFIG & AUTO REFRESH ---
st.set_page_config(page_title="XAU/USD Hybrid Quant Gold Bot", page_icon="🏆", layout="wide")
st_autorefresh(interval=60 * 1000, key="universal_gold_v7_refresh")

st.title("🏆 XAU/USD Hybrid Quant Gold Bot (Universal Signal Edition)")
st.caption("Pure Gold Signals (Entry • Stop Loss • TP1 • TP2 • Risk:Reward) | SMC/ICT + Macro Radar + Weekly US News Shield")

# --- SIDEBAR: CLEAN UNIVERSAL SETTINGS ---
st.sidebar.header("⚙️ Signal & Strategy Controls")
mode = st.sidebar.radio("Trading Style", ["Scalping (1m / 3m / 5m)", "Intraday (15m / 1H)"])
min_score = st.sidebar.slider("Minimum Signal Quality (%)", min_value=60, max_value=90, value=75, step=5)
atr_mult = st.sidebar.slider("Stop Loss ATR Multiplier", min_value=1.0, max_value=2.5, value=1.4, step=0.1)

st.sidebar.divider()
st.sidebar.info("💡 **Universal Signals:** Yeh tamam prices international Gold (XAU/USD) ke hain jinhein aap kisi bhi broker ya exchange par directly use kar sakte hain.")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json"
}

# --- 5-LAYER UNBLOCKABLE GOLD DATA ENGINE (US & GLOBAL CLOUD SAFE) ---
def fetch_binance_vision(interval="1m", limit=300):
    """data-api.binance.vision is NOT geo-blocked on US Streamlit Cloud servers."""
    try:
        url = f"https://data-api.binance.vision/api/v3/klines?symbol=PAXGUSDT&interval={interval}&limit={limit}"
        res = requests.get(url, headers=HEADERS, timeout=7)
        if res.status_code != 200:
            return pd.DataFrame()
        raw = res.json()
        df = pd.DataFrame(raw, columns=[
            "OpenTime", "Open", "High", "Low", "Close", "Volume",
            "CloseTime", "QuoteVol", "Trades", "TakerBase", "TakerQuote", "Ignore"
        ])
        df["Datetime"] = pd.to_datetime(df["OpenTime"], unit="ms", utc=True)
        df.set_index("Datetime", inplace=True)
        for col in ["Open", "High", "Low", "Close", "Volume"]:
            df[col] = df[col].astype(float)
        df["Volume"] = df["Volume"].replace(0, 1.0)
        return df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    except Exception:
        return pd.DataFrame()

def fetch_okx_gold(interval="1m", limit=200):
    """OKX XAUT-USDT (Tether Gold = 1 Troy Oz Physical Gold) public candles."""
    bar_map = {"1m": "1m", "5m": "5m", "15m": "15m", "1h": "1H", "1d": "1D"}
    bar = bar_map.get(interval, "5m")
    try:
        url = f"https://www.okx.com/api/v5/market/candles?instId=XAUT-USDT&bar={bar}&limit={limit}"
        res = requests.get(url, headers=HEADERS, timeout=7)
        if res.status_code != 200:
            return pd.DataFrame()
        payload = res.json()
        raw = payload.get("data", [])
        if not raw:
            return pd.DataFrame()
        df = pd.DataFrame(raw, columns=["ts", "Open", "High", "Low", "Close", "Volume", "volCcy", "volCcyQuote", "confirm"])
        df["Datetime"] = pd.to_datetime(df["ts"].astype(np.int64), unit="ms", utc=True)
        df.set_index("Datetime", inplace=True)
        df.sort_index(inplace=True)
        for col in ["Open", "High", "Low", "Close", "Volume"]:
            df[col] = df[col].astype(float)
        df["Volume"] = df["Volume"].replace(0, 1.0)
        return df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    except Exception:
        return pd.DataFrame()

def fetch_kraken_gold(interval="1m"):
    """Kraken PAXG/USD US-regulated public OHLC feed."""
    int_map = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "1d": 1440}
    k_int = int_map.get(interval, 5)
    try:
        url = f"https://api.kraken.com/0/public/OHLC?pair=PAXGUSD&interval={k_int}"
        res = requests.get(url, headers=HEADERS, timeout=7)
        if res.status_code != 200:
            return pd.DataFrame()
        data = res.json().get("result", {})
        pair_key = [k for k in data.keys() if k != "last"]
        if not pair_key:
            return pd.DataFrame()
        raw = data[pair_key[0]]
        df = pd.DataFrame(raw, columns=["ts", "Open", "High", "Low", "Close", "vwap", "Volume", "count"])
        df["Datetime"] = pd.to_datetime(df["ts"].astype(np.int64), unit="s", utc=True)
        df.set_index("Datetime", inplace=True)
        df.sort_index(inplace=True)
        for col in ["Open", "High", "Low", "Close", "Volume"]:
            df[col] = df[col].astype(float)
        df["Volume"] = df["Volume"].replace(0, 1.0)
        return df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    except Exception:
        return pd.DataFrame()

def fetch_kucoin_gold(interval="1m"):
    """KuCoin PAXG-USDT public candles."""
    type_map = {"1m": "1min", "5m": "5min", "15m": "15min", "1h": "1hour", "1d": "1day"}
    k_type = type_map.get(interval, "5min")
    try:
        url = f"https://api.kucoin.com/api/v1/market/candles?type={k_type}&symbol=PAXG-USDT"
        res = requests.get(url, headers=HEADERS, timeout=7)
        if res.status_code != 200:
            return pd.DataFrame()
        raw = res.json().get("data", [])
        if not raw:
            return pd.DataFrame()
        df = pd.DataFrame(raw, columns=["ts", "Open", "Close", "High", "Low", "Volume", "turnover"])
        df["Datetime"] = pd.to_datetime(df["ts"].astype(np.int64), unit="s", utc=True)
        df.set_index("Datetime", inplace=True)
        df.sort_index(inplace=True)
        for col in ["Open", "High", "Low", "Close", "Volume"]:
            df[col] = df[col].astype(float)
        df["Volume"] = df["Volume"].replace(0, 1.0)
        return df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=55)
def get_yf_history(symbol, interval, period):
    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval=interval)
        if df is None or df.empty:
            return pd.DataFrame()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
        return df
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=55)
def load_gold_all_timeframes():
    # Layer 1: Binance Vision Public Data (Unblocked on US Streamlit Cloud, 24/7 Spot Gold PAXG)
    df_1m = fetch_binance_vision("1m", 300)
    if not df_1m.empty:
        return (
            df_1m,
            fetch_binance_vision("5m", 300),
            fetch_binance_vision("15m", 300),
            fetch_binance_vision("1h", 300),
            fetch_binance_vision("1d", 60),
            "24/7 Spot Gold Live Feed (Binance Vision PAXG/USD)"
        )

    # Layer 2: Kraken US Spot Gold (PAXG/USD)
    df_1m = fetch_kraken_gold("1m")
    if not df_1m.empty:
        return (
            df_1m,
            fetch_kraken_gold("5m"),
            fetch_kraken_gold("15m"),
            fetch_kraken_gold("1h"),
            fetch_kraken_gold("1d"),
            "24/7 Spot Gold Live Feed (Kraken PAXG/USD)"
        )

    # Layer 3: OKX Physical Gold (XAUT/USDT)
    df_1m = fetch_okx_gold("1m", 200)
    if not df_1m.empty:
        return (
            df_1m,
            fetch_okx_gold("5m", 200),
            fetch_okx_gold("15m", 200),
            fetch_okx_gold("1h", 200),
            fetch_okx_gold("1d", 60),
            "24/7 Spot Gold Live Feed (OKX XAUT/USD)"
        )

    # Layer 4: KuCoin Spot Gold (PAXG/USDT)
    df_1m = fetch_kucoin_gold("1m")
    if not df_1m.empty:
        return (
            df_1m,
            fetch_kucoin_gold("5m"),
            fetch_kucoin_gold("15m"),
            fetch_kucoin_gold("1h"),
            fetch_kucoin_gold("1d"),
            "24/7 Spot Gold Live Feed (KuCoin PAXG/USD)"
        )

    # Layer 5: Yahoo Finance COMEX Gold (GC=F)
    df_1m = get_yf_history("GC=F", "1m", "1d")
    return (
        df_1m,
        get_yf_history("GC=F", "5m", "5d"),
        get_yf_history("GC=F", "15m", "10d"),
        get_yf_history("GC=F", "1h", "1mo"),
        get_yf_history("GC=F", "1d", "1mo"),
        "Yahoo Finance COMEX Gold (GC=F)"
    )

@st.cache_data(ttl=600)
def get_weekly_us_news():
    try:
        url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
        res = requests.get(url, headers=HEADERS, timeout=8)
        events = res.json()
        pkt = timezone(timedelta(hours=5))
        now_pkt = datetime.now(pkt)
        today_date = now_pkt.date()

        today_events = []
        upcoming_events = []
        danger_active = False
        danger_msg = ""
        next_major_news = "Is haftay koi mazeed High-Impact US news baqi nahi."

        gold_movers = ["NFP", "Non-Farm", "CPI", "FOMC", "Fed", "Interest Rate", "Powell", "PPI", "GDP", "Unemployment", "Retail Sales", "PCE", "PMI"]

        for ev in events:
            if ev.get("country") == "USD" and ev.get("impact") in ["High", "Medium"]:
                ev_time = datetime.fromisoformat(ev["date"]).astimezone(pkt)
                diff_mins = (ev_time - now_pkt).total_seconds() / 60.0
                title = ev["title"]
                is_gold_critical = any(k.lower() in title.lower() for k in gold_movers)

                if ev_time.date() == today_date:
                    status = "✅ Released" if diff_mins < -15 else ("🚨 LIVE / SOON" if abs(diff_mins) <= 30 else f"⏳ In {int(diff_mins // 60)}h {int(diff_mins % 60)}m")
                    today_events.append({
                        "Date": ev_time.strftime("%d %b (%a)"),
                        "Time (PKT)": ev_time.strftime("%I:%M %p"),
                        "Economic Event": f"⭐ {title}" if is_gold_critical else title,
                        "Impact": "🔴 HIGH" if ev["impact"] == "High" else "🟠 MEDIUM",
                        "Status": status,
                        "Forecast": ev.get("forecast", "-"),
                        "Previous": ev.get("previous", "-")
                    })
                    if ev["impact"] == "High" and -25 <= diff_mins <= 25:
                        danger_active = True
                        danger_msg = f"🚨 HIGH IMPACT US NEWS SHIELD ACTIVE: '{title}' at {ev_time.strftime('%I:%M %p')} PKT. New trades paused!"

                if diff_mins >= -30:
                    days_away = (ev_time.date() - today_date).days
                    when_label = "Today" if days_away == 0 else ("Tomorrow" if days_away == 1 else f"In {days_away} days")
                    upcoming_events.append({
                        "Date & Day": ev_time.strftime("%d %b %Y (%a)"),
                        "When": when_label,
                        "Time (PKT)": ev_time.strftime("%I:%M %p"),
                        "Economic Event": f"⭐ {title}" if is_gold_critical else title,
                        "Impact": "🔴 HIGH" if ev["impact"] == "High" else "🟠 MEDIUM",
                        "Forecast": ev.get("forecast", "-"),
                        "Previous": ev.get("previous", "-")
                    })

        high_upcoming = [u for u in upcoming_events if "HIGH" in u["Impact"]]
        if high_upcoming:
            nxt = high_upcoming[0]
            next_major_news = f"📅 Next High-Impact US News: **{nxt['Economic Event']}** on **{nxt['Date & Day']}** ({nxt['When']}) at **{nxt['Time (PKT)']} PKT**"

        return pd.DataFrame(today_events), pd.DataFrame(upcoming_events), danger_active, danger_msg, next_major_news
    except Exception:
        return pd.DataFrame(), pd.DataFrame(), False, "", "News feed load ho rahi hai..."

# --- INTERMARKET MACRO RADAR ---
@st.cache_data(ttl=120)
def analyze_intermarket(gold_close_series):
    dxy_df = get_yf_history("DX-Y.NYB", "15m", "5d")
    if dxy_df.empty:
        dxy_df = get_yf_history("UUP", "15m", "5d")
    us10y_df = get_yf_history("^TNX", "15m", "5d")
    silver_df = get_yf_history("SI=F", "15m", "5d")

    macro = {
        "dxy_price": 0.0, "dxy_chg": 0.0, "dxy_trend": "Live Sync",
        "us10y_price": 0.0, "us10y_chg": 0.0, "us10y_trend": "Live Sync",
        "silver_chg": 0.0, "silver_trend": "Live Sync",
        "corr_val": -0.5, "regime_text": "Normal Inverse (DXY Opposite)",
        "macro_bull_gold": False, "macro_bear_gold": False
    }

    if not dxy_df.empty and len(dxy_df) > 10:
        dxy_now = float(dxy_df["Close"].iloc[-1])
        dxy_ema = float(dxy_df["Close"].ewm(span=20).mean().iloc[-1])
        dxy_open = float(dxy_df["Open"].iloc[-16]) if len(dxy_df) >= 16 else float(dxy_df["Open"].iloc[0])
        macro["dxy_price"] = round(dxy_now, 2)
        macro["dxy_chg"] = round(((dxy_now - dxy_open) / dxy_open) * 100, 2)
        macro["dxy_trend"] = "UP (Bearish Gold)" if dxy_now > dxy_ema else "DOWN (Bullish Gold)"

        try:
            g_tail = gold_close_series.tail(30).reset_index(drop=True)
            d_tail = dxy_df["Close"].tail(30).reset_index(drop=True)
            min_len = min(len(g_tail), len(d_tail))
            if min_len >= 15:
                corr = float(g_tail.tail(min_len).corr(d_tail.tail(min_len)))
                if not np.isnan(corr):
                    macro["corr_val"] = round(corr, 2)
                    if corr <= -0.45:
                        macro["regime_text"] = f"Normal Inverse ({macro['corr_val']}): Dollar & Gold opposite chal rahe hain"
                    elif corr >= 0.45:
                        macro["regime_text"] = f"⚠️ Safe-Haven Mode (+{macro['corr_val']}): Fear/Geopolitics ki wajah se Gold aur Dollar dono saath chal rahe hain"
                    else:
                        macro["regime_text"] = f"Mixed/Weak Link ({macro['corr_val']}): Gold apni technical move par chal raha hai"
        except Exception:
            pass

    if not us10y_df.empty and len(us10y_df) > 10:
        y_now = float(us10y_df["Close"].iloc[-1])
        y_ema = float(us10y_df["Close"].ewm(span=20).mean().iloc[-1])
        y_prev = float(us10y_df["Open"].iloc[-16]) if len(us10y_df) >= 16 else float(us10y_df["Open"].iloc[0])
        macro["us10y_price"] = round(y_now, 3)
        macro["us10y_chg"] = round(y_now - y_prev, 3)
        macro["us10y_trend"] = "RISING (Pressures Gold)" if y_now > y_ema else "FALLING (Supports Gold)"

    if not silver_df.empty and len(silver_df) > 10:
        s_now = float(silver_df["Close"].iloc[-1])
        s_ema = float(silver_df["Close"].ewm(span=20).mean().iloc[-1])
        s_prev = float(silver_df["Open"].iloc[-16]) if len(silver_df) >= 16 else float(silver_df["Open"].iloc[0])
        macro["silver_chg"] = round(((s_now - s_prev) / s_prev) * 100, 2)
        macro["silver_trend"] = "UP (Confirms Bullish)" if s_now > s_ema else "DOWN (Confirms Bearish)"

    dxy_bull_gold = ("DOWN" in macro["dxy_trend"]) or (macro["corr_val"] >= 0.45 and "UP" in macro["dxy_trend"])
    yield_bull_gold = "FALLING" in macro["us10y_trend"]
    silver_bull_gold = "UP" in macro["silver_trend"]

    dxy_bear_gold = ("UP" in macro["dxy_trend"]) and (macro["corr_val"] < 0.45)
    yield_bear_gold = "RISING" in macro["us10y_trend"]
    silver_bear_gold = "DOWN" in macro["silver_trend"]

    macro["macro_bull_gold"] = sum([dxy_bull_gold, yield_bull_gold, silver_bull_gold]) >= 2
    macro["macro_bear_gold"] = sum([dxy_bear_gold, yield_bear_gold, silver_bear_gold]) >= 2
    return macro

# --- HYBRID QUANT & SMC/ICT ENGINE ---
def enrich_indicators(df):
    df = df.copy()
    df["EMA9"] = df["Close"].ewm(span=9, adjust=False).mean()
    df["EMA21"] = df["Close"].ewm(span=21, adjust=False).mean()
    df["EMA50"] = df["Close"].ewm(span=50, adjust=False).mean()
    df["EMA200"] = df["Close"].ewm(span=200, adjust=False).mean()

    delta = df["Close"].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    df["RSI"] = 100 - (100 / (1 + rs))

    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - df["Close"].shift()).abs(),
        (df["Low"] - df["Close"].shift()).abs()
    ], axis=1).max(axis=1)
    df["ATR"] = tr.rolling(14).mean()

    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    vol = df["Volume"].replace(0, 1.0)
    df["VWAP"] = (tp * vol).cumsum() / vol.cumsum()
    return df

def detect_smc_features(df):
    recent = df.tail(35)
    swing_high = float(recent["High"].iloc[:-3].max())
    swing_low = float(recent["Low"].iloc[:-3].min())
    eq_level = (swing_high + swing_low) / 2.0
    curr_close = float(df["Close"].iloc[-1])

    in_discount = curr_close < eq_level
    in_premium = curr_close > eq_level

    last3 = df.tail(3)
    bull_sweep = bool((last3["Low"].min() < swing_low) and (curr_close > swing_low))
    bear_sweep = bool((last3["High"].max() > swing_high) and (curr_close < swing_high))

    bull_fvg = False
    bear_fvg = False
    for i in range(-5, -1):
        if len(df) >= 6:
            if df["Low"].iloc[i] > df["High"].iloc[i - 2]:
                bull_fvg = True
            if df["High"].iloc[i] < df["Low"].iloc[i - 2]:
                bear_fvg = True

    return {
        "swing_high": round(swing_high, 2),
        "swing_low": round(swing_low, 2),
        "equilibrium": round(eq_level, 2),
        "in_discount": in_discount,
        "in_premium": in_premium,
        "bull_sweep": bull_sweep,
        "bear_sweep": bear_sweep,
        "bull_fvg": bull_fvg,
        "bear_fvg": bear_fvg
    }

def get_session_status():
    pkt = timezone(timedelta(hours=5))
    now_pkt = datetime.now(pkt)
    hr = now_pkt.hour
    if 17 <= hr <= 22:
        return "🔥 NY Killzone (Peak Gold Volatility)", True
    elif 13 <= hr < 17:
        return "⚡ London Session (Active Trend)", True
    else:
        return "💤 Asian / Off-Peak Session (Low Volume - Extra Caution)", False

def calc_sr_levels(df, lookback=30):
    recent = df.tail(lookback)
    res_strong = float(recent["High"].max())
    sup_strong = float(recent["Low"].min())
    pivot = float((recent["High"].iloc[-1] + recent["Low"].iloc[-1] + recent["Close"].iloc[-1]) / 3)
    r1 = (2 * pivot) - sup_strong
    s1 = (2 * pivot) - res_strong
    return round(sup_strong, 2), round(s1, 2), round(r1, 2), round(res_strong, 2)

# --- LOAD ALL DATA ---
with st.spinner("Live Gold Market, SMC Liquidity, DXY & US News Analyze Ho Rahi Hai..."):
    raw_1m, raw_5m, raw_15m, raw_1h, raw_1d, data_source = load_gold_all_timeframes()
    today_news_df, upcoming_news_df, news_danger, news_msg, next_major_news = get_weekly_us_news()

if raw_1m.empty or raw_5m.empty or raw_15m.empty:
    st.error("⚠️ All 5 live data feeds are temporarily unreachable. Please check your internet or click Rerun.")
    st.stop()

df_1m = enrich_indicators(raw_1m)
df_5m = enrich_indicators(raw_5m)
df_15m = enrich_indicators(raw_15m)
df_1h = enrich_indicators(raw_1h) if not raw_1h.empty else df_15m
df_1d = raw_1d if not raw_1d.empty else raw_15m

df_3m = raw_1m.resample("3min").agg({
    "Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"
}).dropna()
df_3m = enrich_indicators(df_3m)

macro = analyze_intermarket(df_15m["Close"])

live_price = float(df_1m["Close"].iloc[-1])
today_high = float(df_1d["High"].iloc[-1])
today_low = float(df_1d["Low"].iloc[-1])
daily_move = round(today_high - today_low, 2)
session_label, is_killzone = get_session_status()

psych_support = round((live_price // 10) * 10, 2)
psych_resistance = round(psych_support + 10, 2)

# --- ALERTS & TOP METRICS ---
st.caption(f"📡 **Active Live Feed:** {data_source}")
if news_danger:
    st.error(news_msg)
else:
    st.success(f"✅ US News Shield Clear  |  Current Session: **{session_label}**")

st.info(next_major_news)

active_df = df_5m if "Scalping" in mode else df_15m
smc = detect_smc_features(active_df)
last = active_df.iloc[-1]
atr_val = float(last["ATR"]) if not np.isnan(last["ATR"]) else 2.5

m1, m2, m3, m4 = st.columns(4)
m1.metric("Live Gold Price (XAU/USD)", f"${live_price:,.2f}")
m2.metric("Today's Move (Min $50)", f"${daily_move:.2f}", f"H: ${today_high:.1f} | L: ${today_low:.1f}")
m3.metric("Psych Round Levels", f"${psych_support:.0f} / ${psych_resistance:.0f}")
m4.metric("Market Zone & ATR", f"{'DISCOUNT (Buy)' if smc['in_discount'] else 'PREMIUM (Sell)'}", f"ATR Volatility: ${atr_val:.2f}")

# --- INTERMARKET MACRO RADAR PANEL ---
st.subheader("🌐 Intermarket Macro Radar (Dollar DXY, US 10Y Yields & Silver Link)")
im1, im2, im3, im4 = st.columns(4)
im1.metric("US Dollar Index (DXY)", f"{macro['dxy_price'] if macro['dxy_price'] > 0 else 'N/A'}", f"{macro['dxy_chg']}% | {macro['dxy_trend']}")
im2.metric("US 10Y Bond Yield", f"{macro['us10y_price']}%" if macro['us10y_price'] > 0 else "N/A", f"{macro['us10y_chg']} | {macro['us10y_trend']}")
im3.metric("Silver (XAU/XAG Sync)", f"{macro['silver_chg']}%", macro["silver_trend"])
im4.metric("Gold-DXY Correlation", f"{macro['corr_val']}", "Inverse (< -0.45) | Safe-Haven (> +0.45)")
st.caption(f"**Current Market Relationship:** {macro['regime_text']}")

st.divider()

# --- HYBRID SCORING ENGINE ---
trend_1h_up = df_1h["Close"].iloc[-1] > df_1h["EMA50"].iloc[-1]
trend_15m_up = df_15m["Close"].iloc[-1] > df_15m["EMA21"].iloc[-1]

long_points = 0
long_reasons = []
if trend_1h_up:
    long_points += 20
    long_reasons.append("1H Major Trend Bullish (+20)")
if trend_15m_up and last["EMA9"] > last["EMA21"]:
    long_points += 20
    long_reasons.append("15m & Fast EMA Aligned Up (+20)")
if last["Close"] > last["VWAP"] and 48 <= last["RSI"] <= 68:
    long_points += 15
    long_reasons.append("Above VWAP + Healthy RSI Momentum (+15)")
if smc["in_discount"] or smc["bull_sweep"] or smc["bull_fvg"]:
    long_points += 20
    smc_tag = "Liquidity Sweep" if smc["bull_sweep"] else ("Bullish FVG" if smc["bull_fvg"] else "Discount Zone")
    long_reasons.append(f"SMC Confirmation: {smc_tag} (+20)")
if macro["macro_bull_gold"]:
    long_points += 15
    long_reasons.append("Intermarket Macro Bullish (DXY/Yields/Silver Support Gold) (+15)")
if is_killzone:
    long_points += 10
    long_reasons.append("London/NY Killzone Active (+10)")

short_points = 0
short_reasons = []
if not trend_1h_up:
    short_points += 20
    short_reasons.append("1H Major Trend Bearish (+20)")
if (not trend_15m_up) and last["EMA9"] < last["EMA21"]:
    short_points += 20
    short_reasons.append("15m & Fast EMA Aligned Down (+20)")
if last["Close"] < last["VWAP"] and 32 <= last["RSI"] <= 52:
    short_points += 15
    short_reasons.append("Below VWAP + Bearish RSI Momentum (+15)")
if smc["in_premium"] or smc["bear_sweep"] or smc["bear_fvg"]:
    short_points += 20
    smc_tag = "Liquidity Sweep" if smc["bear_sweep"] else ("Bearish FVG" if smc["bear_fvg"] else "Premium Zone")
    short_reasons.append(f"SMC Confirmation: {smc_tag} (+20)")
if macro["macro_bear_gold"]:
    short_points += 15
    short_reasons.append("Intermarket Macro Bearish (DXY/Yields/Silver Pressure Gold) (+15)")
if is_killzone:
    short_points += 10
    short_reasons.append("London/NY Killzone Active (+10)")

sl_dollars = max(round(atr_val * atr_mult, 2), 2.0)

signal_title = "⏳ WAIT / NO HIGH-PROBABILITY SETUP"
direction = "NONE"
entry_price = live_price
sl_price = be_price = tp1_price = tp2_price = 0.0
active_reasons = long_reasons if long_points >= short_points else short_reasons
best_score = max(long_points, short_points)

if not news_danger:
    if long_points >= min_score and long_points > short_points:
        direction = "LONG"
        signal_title = f"🟢 STRONG LONG (BUY) — Confluence Score: {long_points}%"
        sl_price = round(entry_price - sl_dollars, 2)
        be_price = round(entry_price + sl_dollars, 2)
        tp1_price = round(entry_price + (sl_dollars * 1.5), 2)
        tp2_price = round(entry_price + (sl_dollars * 2.5), 2)
        active_reasons = long_reasons
    elif short_points >= min_score and short_points > long_points:
        direction = "SHORT"
        signal_title = f"🔴 STRONG SHORT (SELL) — Confluence Score: {short_points}%"
        sl_price = round(entry_price + sl_dollars, 2)
        be_price = round(entry_price - sl_dollars, 2)
        tp1_price = round(entry_price - (sl_dollars * 1.5), 2)
        tp2_price = round(entry_price - (sl_dollars * 2.5), 2)
        active_reasons = short_reasons

# --- SIGNAL & EXECUTION PANEL ---
st.subheader("🎯 Live Trade Signal, Target & Risk Execution Plan")

if direction == "LONG":
    st.success(f"### {signal_title}")
    st.write("**Kab Trade Open Karein:** Abhi market price par **BUY (Long)** order lagayein.")
elif direction == "SHORT":
    st.error(f"### {signal_title}")
    st.write("**Kab Trade Open Karein:** Abhi market price par **SELL (Short)** order lagayein.")
else:
    st.warning(f"### {signal_title} (Current Score: {best_score}% / Required: {min_score}%)")
    st.write("**Kab Trade Open Karein:** Abhi intezar karein. Jab tak Confluence Score threshold cross na kare, trade na lein.")

if direction != "NONE":
    p1, p2, p3, p4, p5 = st.columns(5)
    p1.metric("1. Trade Open (Entry)", f"${entry_price:.2f}", "Open Now")
    p2.metric("2. Stop Loss (Risk)", f"${sl_price:.2f}", f"-${sl_dollars:.2f} Risk")
    p3.metric("3. Safe SL Shift", f"${be_price:.2f}", "Move SL to Entry")
    p4.metric("4. Target 1 (TP1)", f"${tp1_price:.2f}", f"+${round(sl_dollars * 1.5, 2):.2f} (1:1.5 R:R)")
    p5.metric("5. Target 2 (TP2)", f"${tp2_price:.2f}", f"+${round(sl_dollars * 2.5, 2):.2f} (1:2.5 R:R)")
    st.info("**Kab Trade Band Karein:** Price jab **Safe SL Shift** par pahunche to apna Stop Loss utha kar Entry Price par rakh dein. **Target 1 (TP1)** par 50% trade band kar ke munafa lock karein aur baqi 50% ko **Target 2 (TP2)** par mukammal band kar dein.")
else:
    st.caption(f"Current Volatility Reference: Agar abhi trade banti to Risk (SL) ~ **${sl_dollars:.2f}** aur Target ~ **${round(sl_dollars*1.5, 2):.2f} se ${round(sl_dollars*2.5, 2):.2f}** hota.")

st.write("**Why This Score? (Active Quant & Macro Factors):**")
for r in active_reasons:
    st.write(f"• {r}")

st.divider()

# --- LIVE CANDLESTICK CHART WITH LEVELS ---
st.subheader(f"📈 Live Chart ({'5m Scalping' if 'Scalping' in mode else '15m Intraday'}) with VWAP & Trade Levels")
chart_df = active_df.tail(60)
fig = go.Figure()
fig.add_trace(go.Candlestick(
    x=chart_df.index, open=chart_df["Open"], high=chart_df["High"],
    low=chart_df["Low"], close=chart_df["Close"], name="Gold Price"
))
fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df["VWAP"], line=dict(color="orange", width=1.5), name="VWAP"))
fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df["EMA21"], line=dict(color="cyan", width=1.2), name="EMA 21"))

if direction != "NONE":
    fig.add_hline(y=entry_price, line_dash="solid", line_color="white", annotation_text="ENTRY")
    fig.add_hline(y=sl_price, line_dash="dash", line_color="red", annotation_text="STOP LOSS")
    fig.add_hline(y=tp1_price, line_dash="dash", line_color="lightgreen", annotation_text="TP 1")
    fig.add_hline(y=tp2_price, line_dash="dash", line_color="green", annotation_text="TP 2")

fig.update_layout(height=420, xaxis_rangeslider_visible=False, template="plotly_dark", margin=dict(l=10, r=10, t=25, b=10))
st.plotly_chart(fig, use_container_width=True)

# --- MULTI-TIMEFRAME SUPPORT & RESISTANCE TABLE ---
st.subheader("📊 Daily Multi-Timeframe Support & Resistance Levels")
sr_rows = []
for label, data in [
    ("1 Minute (Scalping)", df_1m),
    ("3 Minute (Scalping)", df_3m),
    ("5 Minute (Scalping)", df_5m),
    ("15 Minute (Intraday)", df_15m),
    ("1 Hour (Trend)", df_1h),
    ("Daily (Swing)", df_1d)
]:
    s2, s1, r1, r2 = calc_sr_levels(data, lookback=30)
    sr_rows.append({
        "Timeframe": label,
        "Strong Support (S2)": f"${s2:.2f}",
        "Immediate Support (S1)": f"${s1:.2f}",
        "Immediate Resistance (R1)": f"${r1:.2f}",
        "Strong Resistance (R2)": f"${r2:.2f}"
    })
st.table(pd.DataFrame(sr_rows))

st.divider()

# --- ADVANCE US ECONOMIC NEWS CALENDAR ---
st.subheader("📅 Advance US Economic News Calendar (Date & PKT Time)")
st.caption("⭐ = Gold ko sab se zyada hilane wala data (NFP, CPI, FOMC, Fed Rates, PPI, GDP, Retail Sales, Unemployment)")

tab_upcoming, tab_today = st.tabs(["🗓️ Upcoming Important News (This Week)", "📌 Today's News Schedule"])

with tab_upcoming:
    if not upcoming_news_df.empty:
        st.dataframe(upcoming_news_df, use_container_width=True, hide_index=True)
    else:
        st.write("Is haftay ki mazeed US news abhi scheduled nahi hain (har Sunday ko naya haftawar calendar update hota hai).")

with tab_today:
    if not today_news_df.empty:
        st.dataframe(today_news_df, use_container_width=True, hide_index=True)
    else:
        st.write("Aaj koi bari American news scheduled nahi hai.")
