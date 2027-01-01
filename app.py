import json, base64
from io import StringIO
from datetime import datetime, timedelta
import requests, pandas as pd, streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import xml.etree.ElementTree as ET
from data_feed import PKT, fetch_candles, get_macro_smt
from smc_vp import compute_vp, add_indicators, detect_ict_pa, evaluate_setups

st.set_page_config(page_title="XAU/USD Hybrid Quant Bot v10", page_icon="🥇", layout="wide")
DEF_W = {"trend":20,"vwap_vp":20,"ict_ob_fvg":25,"liquidity_smt":20,"momentum_pa":15}

def gh_rw(path, content=None, msg="Sync v10"):
    tk, rp, br = st.secrets.get("GITHUB_TOKEN",""), st.secrets.get("GITHUB_REPO",""), st.secrets.get("GITHUB_BRANCH","main")
    if not tk or not rp: return None
    url = f"https://api.github.com/repos/{rp}/contents/{path}"
    hdr = {"Authorization": f"token {tk}", "Accept": "application/vnd.github.v3+json"}
    sha, txt = None, None
    try:
        r = requests.get(f"{url}?ref={br}", headers=hdr, timeout=4)
        if r.status_code == 200:
            d = r.json(); sha = d["sha"]; txt = base64.b64decode(d["content"]).decode("utf-8")
    except Exception: pass
    if content is None: return txt
    pay = {"message":msg,"content":base64.b64encode(content.encode("utf-8")).decode("utf-8"),"branch":br}
    if sha: pay["sha"] = sha
    try: return requests.put(url, headers=hdr, json=pay, timeout=5).status_code in [200,201]
    except Exception: return False

if "weights" not in st.session_state:
    w_txt = gh_rw("bot_weights.json")
    st.session_state.weights = json.loads(w_txt) if w_txt else DEF_W.copy()
if "trades" not in st.session_state:
    c_txt = gh_rw("trade_history.csv")
    cols = ["id","time_pkt","tf","side","entry","sl","tp1","tp2","score","tags","status","pnl_oz"]
    st.session_state.trades = pd.read_csv(StringIO(c_txt)) if (c_txt and c_txt.strip()) else pd.DataFrame(columns=cols)
if "locked" not in st.session_state: st.session_state.locked = None

@st.cache_data(ttl=1.2, show_spinner=False)
def get_market(tf, lim, cal, off):
    df, lp, fd = fetch_candles(tf, lim, cal, off)
    if df.empty: return df, lp, fd, {}
    df = add_indicators(df)
    return df, lp, fd, detect_ict_pa(df)

@st.cache_data(ttl=25, show_spinner=False)
def get_macro(tf, lim, cal, off):
    df, _, _ = fetch_candles(tf, lim, cal, off)
    return get_macro_smt(df) if not df.empty else ({}, "NONE")

@st.cache_data(ttl=60, show_spinner=False)
def get_pivots(cal, off):
    rows = []
    for t in ["1m","2m","3m","5m","15m","30m","1h","4h","1d"]:
        d, _, _ = fetch_candles(t, 40, cal, off)
        if len(d) >= 2:
            p_bar = d.iloc[-2]
            h, l, c = float(p_bar["High"]), float(p_bar["Low"]), float(p_bar["Close"])
            pv = (h + l + c) / 3.0
            rows.append({"TF":t.upper(),"S2":round(pv-(h-l),2),"S1":round(2*pv-h,2),"Pivot":round(pv,2),"R1":round(2*pv-l,2),"R2":round(pv+(h-l),2)})
    return pd.DataFrame(rows)

@st.cache_data(ttl=180, show_spinner=False)
def get_news():
    items, seen = [], set()
    for q in ["gold XAUUSD Fed FOMC CPI NFP","gold war attack central bank IMF","China India gold demand oil gas"]:
        try:
            r = requests.get(f"https://news.google.com/rss/search?q={requests.utils.quote(q)}&hl=en-US&gl=US&ceid=US:en", timeout=4)
            for it in ET.fromstring(r.text).findall(".//item")[:7]:
                t = it.findtext("title","").strip()
                if t and t not in seen:
                    seen.add(t); lt = t.lower()
                    b = sum(1 for k in ["war","attack","cut","dovish","surge","rally","buying","crisis"] if k in lt)
                    s = sum(1 for k in ["hike","hawkish","strong dollar","yields rise","drop","ceasefire"] if k in lt)
                    items.append({"title":t,"link":it.findtext("link",""),"pub":it.findtext("pubDate",""),"tag":"BULLISH" if b>s else ("BEARISH" if s>b else "NEUTRAL")})
        except Exception: pass
    cal, sh_act, sh_msg, now = [], False, "Clear — No High-Impact USD Event within ±25m", datetime.now(PKT)
    try:
        for ev in requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=4).json():
            if ev.get("country") == "USD" and ev.get("impact") in ["High","Medium"]:
                edt = datetime.fromisoformat(ev["date"]).astimezone(PKT)
                if ev["impact"] == "High" and abs((edt - now).total_seconds())/60 <= 25:
                    sh_act, sh_msg = True, f"SHIELD ACTIVE: {ev['title']} ({edt.strftime('%H:%M PKT')})"
                cal.append({"PKT":edt.strftime("%a %H:%M"),"Impact":ev["impact"],"Event":ev["title"],"Forecast":ev.get("forecast","-"),"Prev":ev.get("previous","-")})
    except Exception: pass
    return items[:16], cal[:18], sh_act, sh_msg

def ws_banner(price, off):
    components.html(f"""
    <div style="background:#0e1117;border:1px solid #2b313e;border-radius:10px;padding:10px 16px;display:flex;justify-content:space-between;align-items:center;font-family:sans-serif;">
      <div><span style="color:#9aa4b2;font-size:12px;">EXNESS-MATCHED LIVE XAU/USD SPOT (0.3s STREAM)</span><br/>
      <span id="p" style="color:#00e676;font-size:28px;font-weight:700;">${price:,.2f}</span>
      <span id="s" style="color:#8b949e;font-size:11px;margin-left:8px;">● Connecting...</span></div>
      <div style="text-align:right;color:#c9d1d9;font-size:12px;"><div>Offset: <b>{off:+.2f}</b></div><div id="t">PKT</div></div>
    </div>
    <script>
      let lp={price};
      try {{
        const ws=new WebSocket("wss://stream.binance.com:9443/ws/paxgusdt@bookTicker");
        ws.onopen=()=>{{document.getElementById("s").innerText="● Sub-Second Live";document.getElementById("s").style.color="#00e676";}};
        ws.onmessage=(e)=>{{const d=JSON.parse(e.data);const m=((+d.b + +d.a)/2)+{off};
          if(!isNaN(m)){{const el=document.getElementById("p");el.innerText="$"+m.toFixed(2);el.style.color=m>=lp?"#00e676":"#ff5252";lp=m;document.getElementById("t").innerText=new Date().toLocaleTimeString();}}}};
      }} catch(e){{}}
    </script>""", height=76)

with st.sidebar:
    st.title("🥇 Gold Bot v10")
    tf = st.selectbox("Timeframe", ["1m","3m","5m","15m","30m","1h","4h"], index=2)
    lim = st.slider("Candles", 60, 200, 120, 10)
    lot_oz = st.number_input("Position Size (lot_oz)", 0.01, 100.0, 0.10, 0.01)
    min_conf = st.slider("Confluence Alert (%)", 50, 95, 75, 5)
    hold_m = st.slider("Lock Timer (mins)", 3, 45, 15, 1)
    st.divider()
    auto_cal = st.checkbox("Auto-Calibrate Exness Spot", True)
    offset = st.number_input("Manual Offset ($)", value=0.00, step=0.10, format="%.2f")
    st.divider()
    vp_mode = st.radio("Volume Profile", ["VRVP (Visible)","FRVP (Fixed)","Off"], 0)
    fr_rng = st.slider("FRVP Range", 0, lim, (20, lim)) if vp_mode == "FRVP (Fixed)" else (None, None)
    show_vwap = st.checkbox("VWAP", True)
    show_st = st.checkbox("Supertrend", True)
    show_al = st.checkbox("Alligator", False)
    show_ict = st.checkbox("ICT OB/FVG/PDH/PDL", True)

@st.fragment(run_every=1.5)
def run_bot():
    now = datetime.now(PKT)
    df, lp, fd, smc = get_market(tf, lim, auto_cal, offset)
    if df.empty: st.error("Reconnecting market feed..."); return
    macro, smt = get_macro(tf, lim, auto_cal, offset)
    news, cal, sh_act, sh_msg = get_news()
    vp = compute_vp(df) if vp_mode == "VRVP (Visible)" else (compute_vp(df, s_idx=fr_rng[0], e_idx=fr_rng[1]) if vp_mode == "FRVP (Fixed)" else None)
    ev = evaluate_setups(df, smc, vp, smt, st.session_state.weights)

    tdf = st.session_state.trades
    if not tdf.empty:
        upd = False
        for i, r in tdf.iterrows():
            if r["status"] == "OPEN":
                if (r["side"]=="LONG" and lp>=float(r["tp1"])) or (r["side"]=="SHORT" and lp<=float(r["tp1"])):
                    tdf.at[i,"status"], tdf.at[i,"pnl_oz"], upd = "WIN", round(abs(float(r["tp1"])-float(r["entry"])),2), True
                elif (r["side"]=="LONG" and lp<=float(r["sl"])) or (r["side"]=="SHORT" and lp>=float(r["sl"])):
                    tdf.at[i,"status"], tdf.at[i,"pnl_oz"], upd = "LOSS", -round(abs(float(r["sl"])-float(r["entry"])),2), True
        if upd: st.session_state.trades = tdf; gh_rw("trade_history.csv", tdf.to_csv(index=False), "Close trade")

    lk = st.session_state.locked
    if lk and now >= datetime.fromisoformat(lk["exp"]): lk = st.session_state.locked = None
    if not lk and ev["score"] >= min_conf and not sh_act:
        a = ev["active"]
        lk = st.session_state.locked = {"id":now.strftime("%Y%m%d%H%M%S"),"exp":(now+timedelta(minutes=hold_m)).isoformat(),"side":ev["side"],"entry":a["entry"],"sl":a["sl"],"be":a["be"],"tp1":a["tp1"],"tp2":a["tp2"],"rk":a["rk"],"score":ev["score"],"tags":",".join(ev["tags"])}
        nr = pd.DataFrame([{"id":lk["id"],"time_pkt":now.strftime("%Y-%m-%d %H:%M:%S"),"tf":tf,"side":lk["side"],"entry":a["entry"],"sl":a["sl"],"tp1":a["tp1"],"tp2":a["tp2"],"score":ev["score"],"tags":lk["tags"],"status":"OPEN","pnl_oz":0.0}])
        st.session_state.trades = pd.concat([st.session_state.trades, nr], ignore_index=True)
        gh_rw("trade_history.csv", st.session_state.trades.to_csv(index=False), "New signal")

    ws_banner(lp, offset)
    st.caption(f"Feed: {fd} | PKT: {now.strftime('%H:%M:%S')} | Zone: {smc['zone']} | BOS: {smc['bos']} | SMT: {smt} | PA: {smc['pa']}")
    if sh_act: st.warning(f"⚠️ {sh_msg}")

    t1, t2, t3, t4 = st.tabs(["📈 Live Trade & Chart","📰 Breaking News","🌐 9-TF S/R & Macro","🧠 AI Self-Audit"])
    with t1:
        if lk:
            rem = max(0, int((datetime.fromisoformat(lk["exp"]) - now).total_seconds()))
            ru = round(lk["rk"]*lot_oz, 2)
            st.success(f"🔒 **LOCKED {lk['side']}** ({lk['score']}% | {rem//60}m {rem%60}s) — Entry `{lk['entry']}` | SL `{lk['sl']}` (-${ru}) | BE `{lk['be']}` | TP1 `{lk['tp1']}` (+${round(ru*1.5,2)}) | TP2 `{lk['tp2']}` (+${round(ru*2.5,2)})")
        else:
            st.info(f"⏳ Confluence **{ev['score']}% ({ev['side']})** < {min_conf}%. Always-On Instant Levels ready below:")
        c1, c2 = st.columns(2)
        il, ish = ev["long"], ev["short"]
        ru = round(il["rk"]*lot_oz, 2)
        c1.markdown(f"#### 🟢 Instant LONG\nEntry `{il['entry']}` | SL `{il['sl']}` (`-${ru}`) | BE `{il['be']}` | TP1 `{il['tp1']}` (`+${round(ru*1.5,2)}`) | TP2 `{il['tp2']}` (`+${round(ru*2.5,2)}`)")
        c2.markdown(f"#### 🔴 Instant SHORT\nEntry `{ish['entry']}` | SL `{ish['sl']}` (`-${ru}`) | BE `{ish['be']}` | TP1 `{ish['tp1']}` (`+${round(ru*1.5,2)}`) | TP2 `{ish['tp2']}` (`+${round(ru*2.5,2)}`)")

        fig = make_subplots(rows=2, cols=2, shared_xaxes=True, shared_yaxes=True, column_widths=[0.84,0.16], row_heights=[0.76,0.24], horizontal_spacing=0.01, vertical_spacing=0.03)
        fig.add_trace(go.Candlestick(x=df["Time"],open=df["Open"],high=df["High"],low=df["Low"],close=df["Close"],name="XAU/USD"), row=1, col=1)
        if show_vwap: fig.add_trace(go.Scatter(x=df["Time"],y=df["VWAP"],name="VWAP",line=dict(color="#ffd54f",width=1.4)), row=1, col=1)
        if show_st: fig.add_trace(go.Scatter(x=df["Time"],y=df["Supertrend"],name="ST",line=dict(color="#00e5ff",width=1.2,dash="dot")), row=1, col=1)
        if show_al:
            for col_n, clr in [("Jaw","#2979ff"),("Teeth","#ff1744"),("Lips","#00e676")]:
                fig.add_trace(go.Scatter(x=df["Time"],y=df[col_n],name=col_n,line=dict(color=clr,width=1)), row=1, col=1)
        ds = lk if lk else ev["active"]
        for yv, cl, lb in [(ds["entry"],"#fff","Entry"),(ds["sl"],"#ff5252","SL"),(ds["tp1"],"#00e676","TP1"),(ds["tp2"],"#69f0ae","TP2")]:
            fig.add_hline(y=yv, line_color=cl, line_dash="dot", annotation_text=lb, row=1, col=1)
        if show_ict:
            if smc["bull_ob"]: fig.add_hrect(y0=smc["bull_ob"][0],y1=smc["bull_ob"][1],fillcolor="rgba(0,230,118,0.14)",line_width=0,row=1,col=1)
            if smc["bear_ob"]: fig.add_hrect(y0=smc["bear_ob"][0],y1=smc["bear_ob"][1],fillcolor="rgba(255,82,82,0.14)",line_width=0,row=1,col=1)
            if smc["pdh"]: fig.add_hline(y=smc["pdh"],line_color="#ffab40",line_dash="dashdot",annotation_text="PDH",row=1,col=1)
            if smc["pdl"]: fig.add_hline(y=smc["pdl"],line_color="#40c4ff",line_dash="dashdot",annotation_text="PDL",row=1,col=1)
        if vp:
            fig.add_trace(go.Bar(x=vp["volumes"],y=vp["levels"],orientation="h",name="VP",marker_color="rgba(100,181,246,0.45)"), row=1, col=2)
            fig.add_hline(y=vp["poc"],line_color="#ffea00",line_width=2,annotation_text=f"POC {vp['poc']}",row=1,col=1)
            fig.add_hline(y=vp["vah"],line_color="#b388ff",line_dash="dot",annotation_text="VAH",row=1,col=1)
            fig.add_hline(y=vp["val"],line_color="#b388ff",line_dash="dot",annotation_text="VAL",row=1,col=1)
        fig.add_trace(go.Scatter(x=df["Time"],y=df["RSI"],name="RSI",line=dict(color="#ce93d8",width=1.4)), row=2, col=1)
        fig.add_hline(y=70,line_color="#ff5252",line_dash="dot",row=2,col=1); fig.add_hline(y=30,line_color="#00e676",line_dash="dot",row=2,col=1)
        fig.update_layout(height=620,template="plotly_dark",xaxis_rangeslider_visible=False,margin=dict(l=10,r=10,t=20,b=10),legend=dict(orientation="h",y=1.02))
        st.plotly_chart(fig, use_container_width=True)

    with t2:
        st.info(sh_msg)
        if cal: st.dataframe(pd.DataFrame(cal), use_container_width=True, hide_index=True)
        for idx, it in enumerate(news, 1):
            ic = "🟢" if it["tag"]=="BULLISH" else ("🔴" if it["tag"]=="BEARISH" else "⚪")
            st.markdown(f"**News #{idx}** {ic} `[{it['tag']}]` — [{it['title']}]({it['link']}) *({it['pub']})*")

    with t3:
        cols = st.columns(5)
        for i, (k, v) in enumerate(macro.items()): cols[i].metric(k, v["price"], f"{v['chg']:+.2f}%")
        st.write(f"**SMT:** `{smt}` | **PDH:** `{smc['pdh']}` | **PDL:** `{smc['pdl']}` | **Asian Sweep:** `{smc['asian']}`")
        st.dataframe(get_pivots(auto_cal, offset), use_container_width=True, hide_index=True)

    with t4:
        td = st.session_state.trades
        w_cnt = len(td[td["status"]=="WIN"]) if not td.empty else 0
        l_cnt = len(td[td["status"]=="LOSS"]) if not td.empty else 0
        tot = w_cnt + l_cnt
        c1, c2, c3 = st.columns(3)
        c1.metric("Closed", tot); c2.metric("Win Rate", f"{round(w_cnt/tot*100,1) if tot else 0}%"); c3.metric("Open", len(td[td["status"]=="OPEN"]) if not td.empty else 0)
        rw = st.session_state.weights.copy()
        if l_cnt > 0 and "EMA_ST" in " ".join(td[td["status"]=="LOSS"]["tags"].dropna().astype(str)):
            rw["trend"] = max(10, rw["trend"]-2); rw["ict_ob_fvg"] = min(35, rw["ict_ob_fvg"]+2)
        st.write("**Current:**", st.session_state.weights, "| **Recommended:**", rw)
        if st.button("✅ Approve & Apply Recommended Rule Weights"):
            st.session_state.weights = rw
            ok = gh_rw("bot_weights.json", json.dumps(rw, indent=2), "Apply weights")
            st.success("Applied!" + (" Synced to GitHub." if ok else ""))
        if not td.empty:
            st.dataframe(td, use_container_width=True, hide_index=True)
            st.download_button("⬇️ Download trade_history.csv", td.to_csv(index=False).encode("utf-8"), "trade_history.csv", "text/csv")

run_bot()
