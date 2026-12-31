import streamlit as st
import pandas as pd
import numpy as np
import requests
import yfinance as yf
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import pytz
import time

# ==========================================
# PAGE CONFIG & STYLING
# ==========================================
st.set_page_config(
    page_title="XAU/USD Hybrid Quant Gold Bot v8",
    page_icon="🥇",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    .main {background-color: #0e1117;}
    .metric-card {
        background-color: #161b22;
        border: 1px solid #30363d;
        border-radius: 10px;
        padding: 15px;
        text-align: center;
    }
    .signal-box-long {
        background: linear-gradient(135deg, #0d3b26 0%, #145a3a 100%);
        border: 2px solid #2ea043;
        border-radius: 12px;
        padding: 20px;
        color: #ffffff;
    }
    .signal-box-short {
        background: linear-gradient(135deg, #4a1218 0%, #731c24 100%);
        border: 2px solid #f85149;
        border-radius: 12px;
        padding: 20px;
        color: #ffffff;
    }
    .signal-box-wait {
        background-color: #161b22;
        border: 1px solid #8b949e;
        border-radius: 12px;
        padding: 18px;
        color: #c9d1d9;
    }
</style>
""", unsafe_allow_html=True)

PKT = pytz.timezone("Asia/Karachi")

# ==========================================
# SESSION STATE INITIALIZATION (ANTI-REPAINT)
# ==========================================
if "locked_signal" not in st.session_state:
    st.session_state.locked_signal = None
if "signal_history" not in st.session_state:
    st.session_state.signal_history = []
if "manual_offset" not in st.session_state:
    st.session_state.manual_offset = 0.0

# ==========================================
# 1. CALIBRATED LIVE XAU/USD DATA ENGINE
# ==========================================
def get_spot_reference_price():
    """Fetches true Spot/Futures XAU/USD reference price to eliminate PAXG basis lag."""
    # Try Gold-API / Swissquote / Yahoo Spot & Futures
    try:
        r = requests.get("https://api.gold-api.com/price/XAU", timeout=4)
        if r.status_code == 200:
            val = float(r.json().get("price", 0))
            if val > 1000:
                return val, "Gold-API Live Spot"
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


def fetch_binance_klines(interval="5m", limit=200):
    url = "https://data-api.binance.vision/api/v3/klines"
    params = {"symbol": "PAXGUSDT", "interval": interval, "limit": limit}
    r = requests.get(url, params=params, timeout=6)
    r.raise_for_status()
    data = r.json()
    df = pd.DataFrame(data, columns=[
        "OpenTime", "Open", "High", "Low", "Close", "Volume",
        "CloseTime", "QuoteVol", "Trades", "TakerBase", "TakerQuote", "Ignore"
    ])
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        df[col] = df[col].astype(float)
    df["Datetime"] = pd.to_datetime(df["OpenTime"], unit="ms", utc=True).dt.tz_convert(PKT)
    df.set_index("Datetime", inplace=True)
    return df[["Open", "High", "Low", "Close", "Volume"]]


def fetch_kraken_ohlc(interval_min=5):
    url = "https://api.kraken.com/0/public/OHLC"
    params = {"pair": "PAXGUSD", "interval": interval_min}
    r = requests.get(url, params=params, timeout=6)
    r.raise_for_status()
    res = r.json().get("result", {})
    pair_key = [k for k in res.keys() if k != "last"][0]
    rows = res[pair_key]
    df = pd.DataFrame(rows, columns=["Time", "Open", "High", "Low", "Close", "VWAP", "Volume", "Count"])
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        df[col] = df[col].astype(float)
    df["Datetime"] = pd.to_datetime(df["Time"], unit="s", utc=True).dt.tz_convert(PKT)
    df.set_index("Datetime", inplace=True)
    return df[["Open", "High", "Low", "Close", "Volume"]]


def fetch_okx_candles(bar="5m", limit=200):
    url = "https://www.okx.com/api/v5/market/candles"
    params = {"instId": "XAUT-USDT", "bar": bar, "limit": limit}
    r = requests.get(url, params=params, timeout=6)
    r.raise_for_status()
    rows = r.json().get("data", [])
    rows.reverse()
    df = pd.DataFrame(rows, columns=["Time", "Open", "High", "Low", "Close", "Volume", "VolCcy", "VolCcyQuote", "Confirm"])
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        df[col] = df[col].astype(float)
    df["Datetime"] = pd.to_datetime(df["Time"].astype(np.int64), unit="ms", utc=True).dt.tz_convert(PKT)
    df.set_index("Datetime", inplace=True)
    return df[["Open", "High", "Low", "Close", "Volume"]]


def fetch_kucoin_candles(ktype="5min"):
    url = "https://api.kucoin.com/api/v1/market/candles"
    params = {"symbol": "PAXG-USDT", "type": ktype}
    r = requests.get(url, params=params, timeout=6)
    r.raise_for_status()
    rows = r.json().get("data", [])
    rows.reverse()
    df = pd.DataFrame(rows, columns=["Time", "Open", "Close", "High", "Low", "Volume", "Turnover"])
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        df[col] = df[col].astype(float)
    df["Datetime"] = pd.to_datetime(df["Time"].astype(np.int64), unit="s", utc=True).dt.tz_convert(PKT)
    df.set_index("Datetime", inplace=True)
    return df[["Open", "High", "Low", "Close", "Volume"]]


def fetch_yahoo_candles(interval="5m", period="5d"):
    df = yf.download("GC=F", period=period, interval=interval, progress=False)
    if df is None or df.empty:
        raise ValueError("Yahoo empty")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC").tz_convert(PKT)
    else:
        df.index = df.index.tz_convert(PKT)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()


@st.cache_data(ttl=12)
def get_calibrated_ohlcv(tf="5m", auto_calibrate=True, manual_offset=0.0):
    """5-Layer data engine with automatic XAU/USD Spot spread calibration."""
    df = None
    source_used = "Unknown"

    interval_map = {
        "1m": ("1m", 1, "1m", "1min", "1m", "1d"),
        "3m": ("3m", 5, "3m", "3min", "5m", "2d"),
        "5m": ("5m", 5, "5m", "5min", "5m", "5d"),
        "15m": ("15m", 15, "15m", "15min", "15m", "5d"),
        "1h": ("1h", 60, "1H", "1hour", "1h", "1mo"),
        "1d": ("1d", 1440, "1D", "1day", "1d", "6mo"),
    }
    b_int, k_int, o_int, ku_int, y_int, y_per = interval_map.get(tf, ("5m", 5, "5m", "5min", "5m", "5d"))

    # Layer 1: Binance Vision
    try:
        df = fetch_binance_klines(b_int, 220)
        source_used = "Layer 1: Binance Spot (PAXG/USDT)"
    except Exception:
        pass

    # Layer 2: Kraken
    if df is None or df.empty:
        try:
            df = fetch_kraken_ohlc(k_int)
            source_used = "Layer 2: Kraken (PAXG/USD)"
        except Exception:
            pass

    # Layer 3: OKX
    if df is None or df.empty:
        try:
            df = fetch_okx_candles(o_int, 220)
            source_used = "Layer 3: OKX (XAUT/USDT)"
        except Exception:
            pass

    # Layer 4: KuCoin
    if df is None or df.empty:
        try:
            df = fetch_kucoin_candles(ku_int)
            source_used = "Layer 4: KuCoin (PAXG/USDT)"
        except Exception:
            pass

    # Layer 5: Yahoo Finance GC=F
    if df is None or df.empty:
        try:
            df = fetch_yahoo_candles(y_int, y_per)
            source_used = "Layer 5: Yahoo COMEX (GC=F)"
        except Exception:
            return pd.DataFrame(), "All feeds unavailable", 0.0

    # Auto-Calibrate PAXG/XAUT basis spread to match true XAU/USD Spot
    applied_offset = manual_offset
    if auto_calibrate and "Yahoo" not in source_used:
        spot_price, spot_src = get_spot_reference_price()
        if spot_price is not None and not df.empty:
            raw_last = float(df["Close"].iloc[-1])
            basis_diff = spot_price - raw_last
            # Apply calibration if basis difference is reasonable (within $80)
            if abs(basis_diff) < 80.0:
                applied_offset = round(basis_diff + manual_offset, 2)
                source_used = f"{source_used} + Auto-Calibrated to {spot_src}"

    if applied_offset != 0.0:
        for col in ["Open", "High", "Low", "Close"]:
            df[col] = df[col] + applied_offset

    return df, source_used, applied_offset


# ==========================================
# 2. INDICATORS & SMC/ICT DETECTION
# ==========================================
def compute_indicators(df):
    df = df.copy()
    df["EMA9"] = df["Close"].ewm(span=9, adjust=False).mean()
    df["EMA21"] = df["Close"].ewm(span=21, adjust=False).mean()
    df["EMA50"] = df["Close"].ewm(span=50, adjust=False).mean()

    # RSI 14
    delta = df["Close"].diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    df["RSI"] = 100 - (100 / (1 + rs))
    df["RSI"] = df["RSI"].fillna(50.0)

    # ATR 14
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - df["Close"].shift()).abs()
    low_close = (df["Low"] - df["Close"].shift()).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    df["ATR"] = tr.ewm(alpha=1 / 14, adjust=False).mean()

    # Session VWAP (resets daily PKT)
    df["Date"] = df.index.date
    typical_price = (df["High"] + df["Low"] + df["Close"]) / 3.0
    vol = df["Volume"].replace(0, 1.0)
    df["CumTPV"] = (typical_price * vol).groupby(df["Date"]).cumsum()
    df["CumVol"] = vol.groupby(df["Date"]).cumsum()
    df["VWAP"] = df["CumTPV"] / df["CumVol"]

    return df


def detect_smc_ict(df):
    """Evaluates SMC/ICT concepts strictly on CLOSED candles (up to iloc[-2])."""
    if len(df) < 30:
        return {"sweep": "None", "fvg": "None", "zone": "Equilibrium", "bos": "None"}

    closed = df.iloc[:-1]  # Exclude live forming candle so signals NEVER repaint!
    last = closed.iloc[-1]
    prev = closed.iloc[-2]
    recent_20 = closed.iloc[-22:-2]

    swing_high = recent_20["High"].max()
    swing_low = recent_20["Low"].min()

    # Liquidity Sweep
    sweep = "None"
    if last["Low"] < swing_low and last["Close"] > swing_low:
        sweep = "Bullish SSL Sweep"
    elif last["High"] > swing_high and last["Close"] < swing_high:
        sweep = "Bearish BSL Sweep"
    elif prev["Low"] < swing_low and last["Close"] > swing_low:
        sweep = "Bullish SSL Sweep"
    elif prev["High"] > swing_high and last["Close"] < swing_high:
        sweep = "Bearish BSL Sweep"

    # Fair Value Gap (FVG) in last 3 closed candles
    fvg = "None"
    c1, c2, c3 = closed.iloc[-3], closed.iloc[-2], closed.iloc[-1]
    if c3["Low"] > c1["High"] and c2["Close"] > c2["Open"]:
        fvg = f"Bullish FVG (${c1['High']:.2f}-${c3['Low']:.2f})"
    elif c3["High"] < c1["Low"] and c2["Close"] < c2["Open"]:
        fvg = f"Bearish FVG (${c3['High']:.2f}-${c1['Low']:.2f})"

    # Break of Structure / Momentum Shift
    bos = "None"
    if last["Close"] > recent_20["High"].iloc[-5:].max():
        bos = "Bullish BOS"
    elif last["Close"] < recent_20["Low"].iloc[-5:].min():
        bos = "Bearish BOS"

    # Premium / Discount Zone (50-candle range)
    r_high = closed["High"].iloc[-50:].max()
    r_low = closed["Low"].iloc[-50:].min()
    eq = (r_high + r_low) / 2.0
    if last["Close"] < eq - (r_high - r_low) * 0.1:
        zone = "Discount (Buy Zone)"
    elif last["Close"] > eq + (r_high - r_low) * 0.1:
        zone = "Premium (Sell Zone)"
    else:
        zone = "Equilibrium"

    return {"sweep": sweep, "fvg": fvg, "zone": zone, "bos": bos, "eq": eq}


# ==========================================
# 3. INTERMARKET MACRO RADAR
# ==========================================
@st.cache_data(ttl=180)
def get_macro_radar():
    macro = {
        "DXY_val": None, "DXY_chg": 0.0, "DXY_dir": "Neutral",
        "TNX_val": None, "TNX_chg": 0.0, "TNX_dir": "Neutral",
        "SIL_val": None, "SIL_chg": 0.0, "SIL_dir": "Neutral",
        "Gold_Bias": "Neutral"
    }
    try:
        dxy = yf.download("DX-Y.NYB", period="2d", interval="15m", progress=False)
        if dxy is None or dxy.empty:
            dxy = yf.download("UUP", period="2d", interval="15m", progress=False)
        if dxy is not None and len(dxy) >= 2:
            if isinstance(dxy.columns, pd.MultiIndex):
                dxy.columns = dxy.columns.get_level_values(0)
            c_now = float(dxy["Close"].dropna().iloc[-1])
            c_prev = float(dxy["Close"].dropna().iloc[-8]) if len(dxy) >= 8 else float(dxy["Close"].dropna().iloc[0])
            chg = ((c_now - c_prev) / c_prev) * 100
            macro["DXY_val"] = c_now
            macro["DXY_chg"] = chg
            macro["DXY_dir"] = "Down (Bullish Gold)" if chg < -0.05 else ("Up (Bearish Gold)" if chg > 0.05 else "Flat")
    except Exception:
        pass

    try:
        tnx = yf.download("^TNX", period="2d", interval="15m", progress=False)
        if tnx is not None and len(tnx) >= 2:
            if isinstance(tnx.columns, pd.MultiIndex):
                tnx.columns = tnx.columns.get_level_values(0)
            c_now = float(tnx["Close"].dropna().iloc[-1])
            c_prev = float(tnx["Close"].dropna().iloc[-8]) if len(tnx) >= 8 else float(tnx["Close"].dropna().iloc[0])
            chg = c_now - c_prev
            macro["TNX_val"] = c_now
            macro["TNX_chg"] = chg
            macro["TNX_dir"] = "Falling (Bullish Gold)" if chg < -0.01 else ("Rising (Bearish Gold)" if chg > 0.01 else "Flat")
    except Exception:
        pass

    try:
        sil = yf.download("SI=F", period="2d", interval="15m", progress=False)
        if sil is not None and len(sil) >= 2:
            if isinstance(sil.columns, pd.MultiIndex):
                sil.columns = sil.columns.get_level_values(0)
            c_now = float(sil["Close"].dropna().iloc[-1])
            c_prev = float(sil["Close"].dropna().iloc[-8]) if len(sil) >= 8 else float(sil["Close"].dropna().iloc[0])
            chg = ((c_now - c_prev) / c_prev) * 100
            macro["SIL_val"] = c_now
            macro["SIL_chg"] = chg
            macro["SIL_dir"] = "Up (Confirms Gold)" if chg > 0.1 else ("Down (Weakness)" if chg < -0.1 else "Flat")
    except Exception:
        pass

    bull_votes = sum(["Bullish" in macro["DXY_dir"], "Bullish" in macro["TNX_dir"], "Up" in macro["SIL_dir"]])
    bear_votes = sum(["Bearish" in macro["DXY_dir"], "Bearish" in macro["TNX_dir"], "Down" in macro["SIL_dir"]])
    if bull_votes > bear_votes:
        macro["Gold_Bias"] = "Bullish Macro Tailwind"
    elif bear_votes > bull_votes:
        macro["Gold_Bias"] = "Bearish Macro Headwind"
    return macro


# ==========================================
# 4. WEEKLY US NEWS CALENDAR & SHIELD (PKT)
# ==========================================
@st.cache_data(ttl=600)
def get_us_news_calendar():
    url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
    now_pkt = datetime.now(PKT)
    events = []
    shield_active = False
    shield_reason = ""

    try:
        r = requests.get(url, timeout=6)
        if r.status_code == 200:
            for item in r.json():
                if item.get("country") == "USD" and item.get("impact") in ["High", "Medium"]:
                    dt_str = item.get("date")
                    dt_obj = pd.to_datetime(dt_str).tz_convert(PKT)
                    diff_min = (dt_obj - now_pkt).total_seconds() / 60.0
                    if item.get("impact") == "High" and abs(diff_min) <= 25:
                        shield_active = True
                        shield_reason = f"{item.get('title')} at {dt_obj.strftime('%I:%M %p PKT')}"
                    events.append({
                        "Date (PKT)": dt_obj.strftime("%a, %d %b"),
                        "Time (PKT)": dt_obj.strftime("%I:%M %p"),
                        "Impact": "🔴 HIGH" if item.get("impact") == "High" else "🟠 MED",
                        "Event": item.get("title"),
                        "Forecast": item.get("forecast") or "-",
                        "Previous": item.get("previous") or "-"
                    })
    except Exception:
        pass
    return pd.DataFrame(events), shield_active, shield_reason


# ==========================================
# 5. BALANCED 100-POINT CONFLUENCE ENGINE
# ==========================================
def calculate_confluence_score(df_exec, df_15m, df_1h, smc, macro, now_pkt):
    """
    Balanced 100-point scoring on CLOSED candles so valid setups reach 75-92%
    and choppy sideways markets stay at 35-50%.
    """
    c_exec = df_exec.iloc[-2]  # Confirmed closed candle
    c_15m = df_15m.iloc[-2] if len(df_15m) >= 2 else df_exec.iloc[-2]
    c_1h = df_1h.iloc[-2] if len(df_1h) >= 2 else df_exec.iloc[-2]

    long_pts = 0
    short_pts = 0
    reasons_long = []
    reasons_short = []

    # 1. Higher Timeframe Trend Alignment (Max 30 pts)
    if c_1h["Close"] > c_1h["EMA50"]:
        long_pts += 15
        reasons_long.append("1H Bullish Trend (>EMA50)")
    else:
        short_pts += 15
        reasons_short.append("1H Bearish Trend (<EMA50)")

    if c_15m["Close"] > c_15m["EMA21"]:
        long_pts += 15
        reasons_long.append("15m Bullish Structure (>EMA21)")
    else:
        short_pts += 15
        reasons_short.append("15m Bearish Structure (<EMA21)")

    # 2. Execution TF Momentum: EMA9/21 + VWAP (Max 25 pts)
    if c_exec["EMA9"] > c_exec["EMA21"] and c_exec["Close"] > c_exec["EMA9"]:
        long_pts += 15
        reasons_long.append("EMA9 > EMA21 Bullish Cross")
    elif c_exec["EMA9"] < c_exec["EMA21"] and c_exec["Close"] < c_exec["EMA9"]:
        short_pts += 15
        reasons_short.append("EMA9 < EMA21 Bearish Cross")

    if c_exec["Close"] > c_exec["VWAP"]:
        long_pts += 10
        reasons_long.append("Price Above Session VWAP")
    else:
        short_pts += 10
        reasons_short.append("Price Below Session VWAP")

    # 3. RSI Momentum Zone (Max 15 pts)
    rsi = c_exec["RSI"]
    if 52 <= rsi <= 72:
        long_pts += 15
        reasons_long.append(f"Healthy Bullish RSI ({rsi:.1f})")
    elif 28 <= rsi <= 48:
        short_pts += 15
        reasons_short.append(f"Healthy Bearish RSI ({rsi:.1f})")
    elif rsi < 28:
        long_pts += 10
        reasons_long.append(f"Oversold Reversal RSI ({rsi:.1f})")
    elif rsi > 72:
        short_pts += 10
        reasons_short.append(f"Overbought Reversal RSI ({rsi:.1f})")

    # 4. SMC / ICT Institutional Confluence (Max 20 pts)
    if "Bullish" in smc["sweep"]:
        long_pts += 12
        reasons_long.append(smc["sweep"])
    elif "Bearish" in smc["sweep"]:
        short_pts += 12
        reasons_short.append(smc["sweep"])

    if "Bullish" in smc["fvg"] or "Bullish" in smc["bos"]:
        long_pts += 8
        reasons_long.append(smc["fvg"] if "Bullish" in smc["fvg"] else smc["bos"])
    elif "Bearish" in smc["fvg"] or "Bearish" in smc["bos"]:
        short_pts += 8
        reasons_short.append(smc["fvg"] if "Bearish" in smc["fvg"] else smc["bos"])

    if "Discount" in smc["zone"]:
        long_pts += 5
        reasons_long.append("Discount Value Zone")
    elif "Premium" in smc["zone"]:
        short_pts += 5
        reasons_short.append("Premium Value Zone")

    # 5. Session Killzone & Macro Bonus (Max 10 pts)
    hr = now_pkt.hour
    in_killzone = (13 <= hr <= 17) or (17 < hr <= 23)
    if in_killzone:
        long_pts += 5
        short_pts += 5
        reasons_long.append("Active London/NY Killzone")
        reasons_short.append("Active London/NY Killzone")

    if "Bullish" in macro["Gold_Bias"]:
        long_pts += 5
        reasons_long.append("DXY/Yields Macro Support")
    elif "Bearish" in macro["Gold_Bias"]:
        short_pts += 5
        reasons_short.append("DXY/Yields Macro Pressure")

    long_score = min(100, long_pts)
    short_score = min(100, short_pts)

    if long_score >= short_score:
        return "LONG", long_score, short_score, reasons_long, c_exec
    else:
        return "SHORT", short_score, long_score, reasons_short, c_exec


# ==========================================
# SIDEBAR CONTROLS
# ==========================================
with st.sidebar:
    st.title("⚙️ Quant Bot v8 Settings")
    exec_tf = st.selectbox("Execution Timeframe", ["5m", "15m", "3m", "1m"], index=0)
    min_score = st.slider("Min Confluence Score (%)", min_value=65, max_value=90, value=75, step=5)
    lock_minutes = st.slider("Signal Lock Duration (Mins)", min_value=10, max_value=45, value=15, step=5)

    st.markdown("---")
    st.subheader("🎯 Price Calibration (Spot Fix)")
    auto_cal = st.checkbox("Auto-Calibrate to XAU/USD Spot", value=True, help="Fixes $10-$20 PAXG vs Spot Gold difference automatically")
    manual_off = st.number_input("Extra Broker Offset ($)", value=0.0, step=0.5, format="%.2f")

    st.markdown("---")
    auto_refresh = st.checkbox("Auto-Refresh (Every 20s)", value=True)
    if st.button("🔓 Unlock / Reset Active Signal", use_container_width=True):
        st.session_state.locked_signal = None
        st.toast("Active signal unlocked!", icon="✅")

# ==========================================
# MAIN DATA LOAD
# ==========================================
now_pkt = datetime.now(PKT)
df_exec, src_name, total_offset = get_calibrated_ohlcv(exec_tf, auto_cal, manual_off)
df_15m, _, _ = get_calibrated_ohlcv("15m", auto_cal, manual_off)
df_1h, _, _ = get_calibrated_ohlcv("1h", auto_cal, manual_off)
df_1d, _, _ = get_calibrated_ohlcv("1d", auto_cal, manual_off)

if df_exec.empty:
    st.error("⚠️ Live Gold data feeds temporarily unreachable. Retrying...")
    st.stop()

df_exec = compute_indicators(df_exec)
df_15m = compute_indicators(df_15m) if not df_15m.empty else df_exec
df_1h = compute_indicators(df_1h) if not df_1h.empty else df_exec

live_price = float(df_exec["Close"].iloc[-1])
closed_candle_time = df_exec.index[-2].strftime("%I:%M %p PKT")
smc = detect_smc_ict(df_exec)
macro = get_macro_radar()
news_df, shield_active, shield_reason = get_us_news_calendar()

bias, active_score, opp_score, reasons, confirmed_bar = calculate_confluence_score(
    df_exec, df_15m, df_1h, smc, macro, now_pkt
)

# ==========================================
# ANTI-REPAINT STICKY SIGNAL MANAGER
# ==========================================
locked = st.session_state.locked_signal

if locked is not None:
    elapsed_mins = (now_pkt - locked["timestamp"]).total_seconds() / 60.0
    hit_tp1 = (locked["side"] == "LONG" and live_price >= locked["tp1"]) or (locked["side"] == "SHORT" and live_price <= locked["tp1"])
    hit_sl = (locked["side"] == "LONG" and live_price <= locked["sl"]) or (locked["side"] == "SHORT" and live_price >= locked["sl"])

    if hit_tp1:
        locked["status"] = "✅ TARGET 1 HIT (Move SL to Breakeven!)"
    elif hit_sl:
        locked["status"] = "❌ STOP LOSS HIT"
    elif elapsed_mins >= lock_minutes:
        st.session_state.locked_signal = None
        locked = None

if locked is None and not shield_active and active_score >= min_score:
    atr = float(confirmed_bar["ATR"])
    risk = max(3.5, min(14.0, round(atr * 1.5, 2)))
    entry = round(live_price, 2)

    if bias == "LONG":
        sl = round(entry - risk, 2)
        be = round(entry + (risk * 0.8), 2)
        tp1 = round(entry + (risk * 1.5), 2)
        tp2 = round(entry + (risk * 2.5), 2)
    else:
        sl = round(entry + risk, 2)
        be = round(entry - (risk * 0.8), 2)
        tp1 = round(entry - (risk * 1.5), 2)
        tp2 = round(entry - (risk * 2.5), 2)

    new_sig = {
        "side": bias,
        "score": active_score,
        "entry": entry,
        "sl": sl,
        "be": be,
        "tp1": tp1,
        "tp2": tp2,
        "risk": risk,
        "reasons": reasons,
        "timestamp": now_pkt,
        "candle_time": closed_candle_time,
        "status": f"🔒 LOCKED ACTIVE ({lock_minutes}m Anti-Repaint Shield)"
    }
    st.session_state.locked_signal = new_sig
    st.session_state.signal_history.insert(0, new_sig)
    locked = new_sig

# ==========================================
# HEADER & TOP METRICS
# ==========================================
st.title("🥇 XAU/USD Hybrid Quant Gold Bot (v8 — Anti-Repaint & Spot-Calibrated)")
st.caption(f"Feed: **{src_name}** | Offset Applied: **${total_offset:+.2f}** | Confirmed Candle: **{closed_candle_time}** | PKT Time: **{now_pkt.strftime('%I:%M:%S %p')}**")

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Live XAU/USD ($)", f"${live_price:,.2f}")
m2.metric("Long Score", f"{active_score if bias == 'LONG' else opp_score}%")
m3.metric("Short Score", f"{active_score if bias == 'SHORT' else opp_score}%")
m4.metric("5m RSI (Closed)", f"{confirmed_bar['RSI']:.1f}")
m5.metric("SMC Zone", smc["zone"].split(" ")[0])

if shield_active:
    st.error(f"🛡️ **HIGH-IMPACT NEWS SHIELD ACTIVE:** {shield_reason} — New signals paused for 25 minutes around release.")

# ==========================================
# EXECUTION SIGNAL PANEL
# ==========================================
st.subheader("🎯 Trade Execution Plan (Zero-Repaint Locked Engine)")

if locked is not None:
    box_class = "signal-box-long" if locked["side"] == "LONG" else "signal-box-short"
    icon = "🟢 STRONG LONG (BUY)" if locked["side"] == "LONG" else "🔴 STRONG SHORT (SELL)"
    rem_mins = max(0, int(lock_minutes - (now_pkt - locked["timestamp"]).total_seconds() / 60.0))

    st.markdown(f"""
    <div class="{box_class}">
        <h2 style="margin:0;">{icon} — Confluence: {locked['score']}%</h2>
        <p style="margin:5px 0 15px 0; font-size:15px;">Status: <b>{locked['status']}</b> | Lock Remaining: <b>{rem_mins} min</b> | Confirmed on <b>{locked['candle_time']}</b> candle</p>
        <div style="display:grid; grid-template-columns: repeat(5, 1fr); gap:10px; text-align:center; background:rgba(0,0,0,0.25); padding:12px; border-radius:8px;">
            <div><span style="font-size:12px; color:#ccc;">ENTRY PRICE</span><br><b style="font-size:20px;">${locked['entry']:,.2f}</b></div>
            <div><span style="font-size:12px; color:#ff9999;">STOP LOSS (-${locked['risk']:.2f})</span><br><b style="font-size:20px;">${locked['sl']:,.2f}</b></div>
            <div><span style="font-size:12px; color:#ffd700;">SAFE BREAKEVEN</span><br><b style="font-size:20px;">${locked['be']:,.2f}</b></div>
            <div><span style="font-size:12px; color:#90ee90;">TARGET 1 (1:1.5 - 50%)</span><br><b style="font-size:20px;">${locked['tp1']:,.2f}</b></div>
            <div><span style="font-size:12px; color:#00ffcc;">TARGET 2 (1:2.5 - FULL)</span><br><b style="font-size:20px;">${locked['tp2']:,.2f}</b></div>
        </div>
        <p style="margin:12px 0 0 0; font-size:14px;"><b>Confluence Triggers:</b> {" • ".join(locked['reasons'])}</p>
    </div>
    """, unsafe_allow_html=True)
else:
    st.markdown(f"""
    <div class="signal-box-wait">
        <h3 style="margin:0;">⏳ NO HIGH-PROBABILITY SETUP YET (Current Best: {bias} {active_score}% / Threshold: {min_score}%)</h3>
        <p style="margin:8px 0 0 0;">Bot is waiting for a confirmed closed candle to reach <b>{min_score}%+</b> confluence before locking a trade. Current drivers: <i>{" • ".join(reasons) if reasons else "Sideways consolidation"}</i></p>
    </div>
    """, unsafe_allow_html=True)

# ==========================================
# LIVE CANDLESTICK CHART WITH TRADE LINES
# ==========================================
st.subheader(f"📈 Live Calibrated XAU/USD Chart ({exec_tf})")
plot_df = df_exec.tail(80)

fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.05, row_heights=[0.78, 0.22])
fig.add_trace(go.Candlestick(
    x=plot_df.index, open=plot_df["Open"], high=plot_df["High"], low=plot_df["Low"], close=plot_df["Close"],
    name="XAU/USD"
), row=1, col=1)

fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA9"], line=dict(color="#00e5ff", width=1.2), name="EMA 9"), row=1, col=1)
fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA21"], line=dict(color="#ffab00", width=1.4), name="EMA 21"), row=1, col=1)
fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["VWAP"], line=dict(color="#e040fb", width=1.5, dash="dot"), name="VWAP"), row=1, col=1)

if locked is not None:
    fig.add_hline(y=locked["entry"], line_color="#ffffff", line_dash="solid", annotation_text=f"ENTRY ${locked['entry']}", row=1, col=1)
    fig.add_hline(y=locked["sl"], line_color="#ff5252", line_dash="dash", annotation_text=f"SL ${locked['sl']}", row=1, col=1)
    fig.add_hline(y=locked["tp1"], line_color="#69f0ae", line_dash="dash", annotation_text=f"TP1 ${locked['tp1']}", row=1, col=1)
    fig.add_hline(y=locked["tp2"], line_color="#00e676", line_dash="dash", annotation_text=f"TP2 ${locked['tp2']}", row=1, col=1)

fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["RSI"], line=dict(color="#b388ff", width=1.5), name="RSI 14"), row=2, col=1)
fig.add_hline(y=70, line_color="#ff5252", line_dash="dot", row=2, col=1)
fig.add_hline(y=30, line_color="#69f0ae", line_dash="dot", row=2, col=1)

fig.update_layout(
    template="plotly_dark", height=540, xaxis_rangeslider_visible=False,
    margin=dict(l=10, r=10, t=20, b=10), legend=dict(orientation="h", y=1.02)
)
st.plotly_chart(fig, use_container_width=True)

# ==========================================
# MACRO RADAR & MULTI-TIMEFRAME S/R
# ==========================================
c_left, c_right = st.columns(2)

with c_left:
    st.subheader("🌐 Intermarket Macro Radar")
    mc1, mc2, mc3 = st.columns(3)
    mc1.metric("US Dollar (DXY)", f"{macro['DXY_val']:.2f}" if macro["DXY_val"] else "N/A", f"{macro['DXY_chg']:+.2f}%")
    mc2.metric("US 10Y Yield", f"{macro['TNX_val']:.2f}%" if macro["TNX_val"] else "N/A", f"{macro['TNX_chg']:+.3f}")
    mc3.metric("Silver (SI=F)", f"${macro['SIL_val']:.2f}" if macro["SIL_val"] else "N/A", f"{macro['SIL_chg']:+.2f}%")
    st.info(f"**Macro Regime:** {macro['Gold_Bias']} | **SMC Liquidity:** {smc['sweep']} | **FVG:** {smc['fvg']}")

with c_right:
    st.subheader("📐 Multi-Timeframe Support & Resistance")
    if not df_1d.empty and len(df_1d) >= 2:
        prev_d = df_1d.iloc[-2]
        pp = (prev_d["High"] + prev_d["Low"] + prev_d["Close"]) / 3.0
        r1 = 2 * pp - prev_d["Low"]
        s1 = 2 * pp - prev_d["High"]
        r2 = pp + (prev_d["High"] - prev_d["Low"])
        s2 = pp - (prev_d["High"] - prev_d["Low"])
        d_range = df_1d.iloc[-1]["High"] - df_1d.iloc[-1]["Low"]
    else:
        pp = live_price
        r1, s1, r2, s2, d_range = live_price + 12, live_price - 12, live_price + 24, live_price - 24, 0.0

    round_up = (int(live_price // 10) + 1) * 10
    round_dn = int(live_price // 10) * 10
    sr_table = pd.DataFrame({
        "Level": ["Daily R2", "Daily R1", "Psych Round High", "Pivot (PP)", "Psych Round Low", "Daily S1", "Daily S2"],
        "Price ($)": [f"${r2:,.2f}", f"${r1:,.2f}", f"${round_up:,.2f}", f"${pp:,.2f}", f"${round_dn:,.2f}", f"${s1:,.2f}", f"${s2:,.2f}"]
    })
    st.dataframe(sr_table, hide_index=True, use_container_width=True)
    st.caption(f"Today's High-Low Range: **${d_range:.2f}** (Target benchmark: $50+)")

# ==========================================
# SIGNAL LOG & WEEKLY US NEWS CALENDAR
# ==========================================
st.subheader("📜 Locked Signal History (This Session)")
if st.session_state.signal_history:
    hist_rows = [{
        "Time (PKT)": s["timestamp"].strftime("%I:%M %p"),
        "Direction": s["side"],
        "Score": f"{s['score']}%",
        "Entry": f"${s['entry']:,.2f}",
        "Stop Loss": f"${s['sl']:,.2f}",
        "Target 1": f"${s['tp1']:,.2f}",
        "Target 2": f"${s['tp2']:,.2f}",
        "Status": s["status"]
    } for s in st.session_state.signal_history]
    st.dataframe(pd.DataFrame(hist_rows), hide_index=True, use_container_width=True)
else:
    st.caption("No locked signals triggered yet in this browser session.")

st.subheader("📰 Weekly US High/Medium Impact Economic Calendar (PKT)")
if not news_df.empty:
    st.dataframe(news_df, hide_index=True, use_container_width=True)
else:
    st.caption("Economic calendar feed temporarily unavailable.")

if auto_refresh:
    time.sleep(20)
    st.rerun()
