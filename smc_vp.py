import numpy as np, pandas as pd

def compute_vp(df, bins=28, s_idx=None, e_idx=None):
    if df is None or len(df) < 10: return None
    sub = df.iloc[s_idx:e_idx] if (s_idx is not None or e_idx is not None) else df
    if len(sub) < 5: return None
    lo, hi = float(sub["Low"].min()), float(sub["High"].max())
    if hi <= lo: return None
    edges = np.linspace(lo, hi, bins + 1)
    centers = (edges[:-1] + edges[1:]) / 2.0
    vols = np.zeros(bins)
    for _, r in sub.iterrows():
        v = max(float(r["Volume"]), 1.0)
        m = (centers >= float(r["Low"])) & (centers <= float(r["High"]))
        if not np.any(m): vols[np.argmin(np.abs(centers - float(r["Close"])))] += v
        else: vols[m] += v / np.sum(m)
    poc_i = int(np.argmax(vols))
    tot, cum, li, hi_i = np.sum(vols) * 0.70, vols[poc_i], poc_i, poc_i
    while cum < tot and (li > 0 or hi_i < bins - 1):
        lv = vols[li - 1] if li > 0 else -1
        rv = vols[hi_i + 1] if hi_i < bins - 1 else -1
        if rv >= lv and hi_i < bins - 1: hi_i += 1; cum += rv
        elif li > 0: li -= 1; cum += lv
        else: break
    return {"levels": np.round(centers, 2).tolist(), "volumes": np.round(vols, 2).tolist(),
            "poc": round(float(centers[poc_i]), 2), "vah": round(float(edges[hi_i + 1]), 2), "val": round(float(edges[li]), 2)}

def add_indicators(df):
    d = df.copy()
    for p in [8, 13, 21, 50]: d[f"EMA{p}"] = d["Close"].ewm(span=p, adjust=False).mean()
    d["VWMA20"] = ((d["Close"] * d["Volume"]).rolling(20).sum() / d["Volume"].rolling(20).sum().replace(0, np.nan)).fillna(d["Close"])
    tp = (d["High"] + d["Low"] + d["Close"]) / 3.0
    d["DateOnly"] = d["Time"].dt.date
    d["VWAP"] = ((tp * d["Volume"]).groupby(d["DateOnly"]).cumsum() / d["Volume"].groupby(d["DateOnly"]).cumsum().replace(0, np.nan)).fillna(tp)
    delta = d["Close"].diff()
    rs = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean() / (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean().replace(0, np.nan)
    d["RSI"] = (100 - (100 / (1 + rs))).fillna(50.0)
    tr = pd.concat([d["High"] - d["Low"], (d["High"] - d["Close"].shift()).abs(), (d["Low"] - d["Close"].shift()).abs()], axis=1).max(axis=1)
    d["ATR"] = tr.ewm(alpha=1/14, adjust=False).mean().fillna(2.5)
    hl2 = (d["High"] + d["Low"]) / 2.0
    d["Jaw"] = hl2.ewm(alpha=1/13, adjust=False).mean().shift(8).fillna(hl2)
    d["Teeth"] = hl2.ewm(alpha=1/8, adjust=False).mean().shift(5).fillna(hl2)
    d["Lips"] = hl2.ewm(alpha=1/5, adjust=False).mean().shift(3).fillna(hl2)
    d["Tenkan"] = (d["High"].rolling(9).max() + d["Low"].rolling(9).min()) / 2.0
    d["Kijun"] = (d["High"].rolling(26).max() + d["Low"].rolling(26).min()) / 2.0
    d["SpanA"] = ((d["Tenkan"] + d["Kijun"]) / 2.0).shift(26)
    d["SpanB"] = ((d["High"].rolling(52).max() + d["Low"].rolling(52).min()) / 2.0).shift(26)
    up, dn = hl2 + 3.0 * d["ATR"], hl2 - 3.0 * d["ATR"]
    st_d, st_l = np.ones(len(d), dtype=int), np.zeros(len(d))
    st_l[0] = dn.iloc[0]
    for i in range(1, len(d)):
        c, u, l = d["Close"].iloc[i], up.iloc[i], dn.iloc[i]
        if st_d[i-1] == 1:
            l = max(l, st_l[i-1])
            st_d[i], st_l[i] = (-1, u) if c < l else (1, l)
        else:
            u = min(u, st_l[i-1])
            st_d[i], st_l[i] = (1, l) if c > u else (-1, u)
    d["ST_Dir"], d["Supertrend"] = st_d, st_l
    d["OBV"] = (np.sign(d["Close"].diff()).fillna(0) * d["Volume"]).cumsum()
    mfm = ((d["Close"] - d["Low"]) - (d["High"] - d["Close"])) / (d["High"] - d["Low"]).replace(0, np.nan)
    d["AD"] = (mfm.fillna(0) * d["Volume"]).cumsum()
    return d

def detect_ict_pa(df):
    res = {"bull_ob":None,"bear_ob":None,"bull_fvg":None,"bear_fvg":None,"bsl":False,"ssl":False,
           "bos":"NEUTRAL","zone":"EQUILIBRIUM","ote_bull":None,"ote_bear":None,"pdh":None,"pdl":None,
           "asian":"NONE","pa":"NONE","disp":False}
    if len(df) < 55: return res
    last, prev = df.iloc[-1], df.iloc[-2]
    atr, close = float(last["ATR"]), float(last["Close"])
    if abs(close - float(last["Open"])) > 1.45 * atr: res["disp"] = True
    rng = max(float(last["High"]) - float(last["Low"]), 0.01)
    uw = float(last["High"]) - max(float(last["Open"]), close)
    lw = min(float(last["Open"]), close) - float(last["Low"])
    if lw / rng > 0.62 and close >= float(last["Open"]): res["pa"] = "BULL_PIN"
    elif uw / rng > 0.62 and close <= float(last["Open"]): res["pa"] = "BEAR_PIN"
    elif close > float(last["Open"]) and float(prev["Close"]) < float(prev["Open"]) and close > float(prev["Open"]): res["pa"] = "BULL_ENGULF"
    elif close < float(last["Open"]) and float(prev["Close"]) > float(prev["Open"]) and close < float(prev["Open"]): res["pa"] = "BEAR_ENGULF"
    w50 = df.iloc[-50:]
    hi50, lo50 = float(w50["High"].max()), float(w50["Low"].min())
    res["zone"] = "DISCOUNT" if close < (hi50 + lo50) / 2.0 else "PREMIUM"
    r50 = max(hi50 - lo50, 0.1)
    res["ote_bull"] = (round(hi50 - 0.786*r50, 2), round(hi50 - 0.618*r50, 2))
    res["ote_bear"] = (round(lo50 + 0.618*r50, 2), round(lo50 + 0.786*r50, 2))
    r_hi, r_lo = float(df["High"].iloc[-22:-2].max()), float(df["Low"].iloc[-22:-2].min())
    if close > r_hi: res["bos"] = "BULL_BOS"
    elif close < r_lo: res["bos"] = "BEAR_BOS"
    if float(last["High"]) > r_hi and close < r_hi: res["bsl"] = True
    if float(last["Low"]) < r_lo and close > r_lo: res["ssl"] = True
    for i in range(len(df)-3, max(len(df)-35, 2), -1):
        c0, c2 = df.iloc[i-1], df.iloc[i+1]
        if not res["bull_fvg"] and float(c2["Low"]) > float(c0["High"]):
            res["bull_fvg"] = (round(float(c0["High"]), 2), round(float(c2["Low"]), 2))
            if float(c0["Close"]) < float(c0["Open"]): res["bull_ob"] = (round(float(c0["Low"]), 2), round(float(c0["High"]), 2))
        if not res["bear_fvg"] and float(c2["High"]) < float(c0["Low"]):
            res["bear_fvg"] = (round(float(c2["High"]), 2), round(float(c0["Low"]), 2))
            if float(c0["Close"]) > float(c0["Open"]): res["bear_ob"] = (round(float(c0["Low"]), 2), round(float(c0["High"]), 2))
        if res["bull_fvg"] and res["bear_fvg"]: break
    dates = sorted(df["DateOnly"].unique())
    if len(dates) >= 2:
        yd = df[df["DateOnly"] == dates[-2]]
        if not yd.empty: res["pdh"], res["pdl"] = round(float(yd["High"].max()), 2), round(float(yd["Low"].min()), 2)
    td = df[df["DateOnly"] == dates[-1]]
    asian = td[(td["Time"].dt.hour >= 5) & (td["Time"].dt.hour < 13)]
    if len(asian) >= 3:
        if float(last["Low"]) < float(asian["Low"].min()) and close > float(asian["Low"].min()): res["asian"] = "BULL_ASIAN_SWEEP"
        elif float(last["High"]) > float(asian["High"].max()) and close < float(asian["High"].max()): res["asian"] = "BEAR_ASIAN_SWEEP"
    return res

def evaluate_setups(df, smc, vp, smt, weights=None):
    w = {"trend":20,"vwap_vp":20,"ict_ob_fvg":25,"liquidity_smt":20,"momentum_pa":15}
    if isinstance(weights, dict): w.update(weights)
    last = df.iloc[-1]
    close, atr, rsi, vwap = float(last["Close"]), max(float(last["ATR"]), 1.2), float(last["RSI"]), float(last["VWAP"])
    lp, sp, ltags, stags = 0.0, 0.0, [], []
    awake = abs(float(last["Lips"]) - float(last["Jaw"])) > 0.25 * atr
    if float(last["EMA8"]) > float(last["EMA21"]) and int(last["ST_Dir"]) == 1:
        lp += w["trend"] * (1.0 if awake else 0.7); ltags.append("EMA_ST_BULL")
    if float(last["EMA8"]) < float(last["EMA21"]) and int(last["ST_Dir"]) == -1:
        sp += w["trend"] * (1.0 if awake else 0.7); stags.append("EMA_ST_BEAR")
    if close > vwap and (not vp or close >= vp["val"]): lp += w["vwap_vp"]; ltags.append("VWAP_VP_BULL")
    if close < vwap and (not vp or close <= vp["vah"]): sp += w["vwap_vp"]; stags.append("VWAP_VP_BEAR")
    if smc["zone"] == "DISCOUNT": lp += w["ict_ob_fvg"] * 0.4; ltags.append("DISCOUNT")
    if smc["zone"] == "PREMIUM": sp += w["ict_ob_fvg"] * 0.4; stags.append("PREMIUM")
    if smc["bull_ob"] and smc["bull_ob"][0]-atr <= close <= smc["bull_ob"][1]+atr: lp += w["ict_ob_fvg"]*0.6; ltags.append("BULL_OB")
    elif smc["bull_fvg"] and smc["bull_fvg"][0]-atr <= close <= smc["bull_fvg"][1]+atr: lp += w["ict_ob_fvg"]*0.5; ltags.append("BULL_FVG")
    if smc["bear_ob"] and smc["bear_ob"][0]-atr <= close <= smc["bear_ob"][1]+atr: sp += w["ict_ob_fvg"]*0.6; stags.append("BEAR_OB")
    elif smc["bear_fvg"] and smc["bear_fvg"][0]-atr <= close <= smc["bear_fvg"][1]+atr: sp += w["ict_ob_fvg"]*0.5; stags.append("BEAR_FVG")
    if smc["ssl"] or smc["asian"] == "BULL_ASIAN_SWEEP" or smt == "BULLISH_SMT": lp += w["liquidity_smt"]; ltags.append("LIQ_SMT_BULL")
    if smc["bsl"] or smc["asian"] == "BEAR_ASIAN_SWEEP" or smt == "BEARISH_SMT": sp += w["liquidity_smt"]; stags.append("LIQ_SMT_BEAR")
    if 42 <= rsi <= 68 and (smc["pa"] in ["BULL_PIN","BULL_ENGULF"] or smc["disp"]): lp += w["momentum_pa"]; ltags.append("PA_BULL")
    if 32 <= rsi <= 58 and (smc["pa"] in ["BEAR_PIN","BEAR_ENGULF"] or smc["disp"]): sp += w["momentum_pa"]; stags.append("PA_BEAR")
    l_sc, s_sc = min(100, int(round(lp))), min(100, int(round(sp)))
    side, score, tags = ("LONG", l_sc, ltags) if l_sc >= s_sc else ("SHORT", s_sc, stags)
    rk = round(max(atr * 1.35, 1.8), 2)
    i_long = {"side":"LONG","entry":round(close,2),"sl":round(close-rk,2),"be":round(close+rk*0.75,2),"tp1":round(close+rk*1.5,2),"tp2":round(close+rk*2.5,2),"rk":rk}
    i_short = {"side":"SHORT","entry":round(close,2),"sl":round(close+rk,2),"be":round(close-rk*0.75,2),"tp1":round(close-rk*1.5,2),"tp2":round(close-rk*2.5,2),"rk":rk}
    return {"side":side,"score":score,"tags":tags,"long":i_long,"short":i_short,"active":i_long if side=="LONG" else i_short}
