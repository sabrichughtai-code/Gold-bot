# 🥇 XAU/USD Hybrid Quant Gold Bot v9 (PKT Edition)

A live, spot-calibrated **XAU/USD (Spot Gold)** trading dashboard built with **Streamlit**, running in **Asia/Karachi (`PKT`)** time.

## ✨ Key Features
- **Live Spot-Calibrated Price Engine (`2-Second Refresh`):** Multi-layer fallback across Binance (`PAXGUSDT`), OKX (`XAUT-USDT`), KuCoin (`PAXG-USDT`), and Yahoo Finance (`GC=F`), auto-calibrated to real XAU/USD Spot (`api.gold-api.com` / `GC=F`) plus manual broker offset.
- **Full Quant Indicators & ICT/SMC Engine:** EMA 8/13/21/50, VWMA 20, Session VWAP, RSI 14, ATR 14, Williams Alligator (Awake/Sleeping), Ichimoku Cloud, Supertrend (10, 3.0), OBV, A/D Line, ICT Liquidity Sweeps (BSL/SSL), Fair Value Gaps (FVG), BOS/MSS, and Premium/Discount Zones.
- **Sticky Anti-Repaint Signal Card & Dollar P&L Calculator:** Sidebar `lot_oz` input calculates exact `$ Loss` at Stop Loss and `$ Profit` at TP1 (1:1.5) and TP2 (1:2.5), plus Safe Breakeven and Signal Hold Timer.
- **4 Organized Tabs:** `Live Trade & Chart`, `Breaking News` (Google News RSS + ForexFactory USD Calendar with 25-min News Shield), `9-Timeframe S/R & Macro` (DXY, US10Y, Oil, Gas, Silver + 1m to Daily pivots), and `AI Self-Audit & Approve`.

---

## 🚀 Step-by-Step Setup: Permanent GitHub Storage on Streamlit Cloud

1. **Create a GitHub Repository** and upload `app.py`, `requirements.txt`, and `README.md` to the `main` branch.
2. **Create a GitHub Personal Access Token (Classic):**
   - Go to **GitHub -> Settings -> Developer settings -> Personal access tokens -> Tokens (classic)**.
   - Click **Generate new token (classic)**, give it a note, check the **`repo`** scope, and copy the `ghp_...` token.
3. **Add Secrets in Streamlit Cloud:**
   - Open your deployed app on [share.streamlit.io](https://share.streamlit.io) -> **⋮ -> Settings -> Secrets** and paste:
   ```toml
   GITHUB_TOKEN = "ghp_your_personal_access_token_here"
   GITHUB_REPO = "your-github-username/your-repo-name"
   GITHUB_BRANCH = "main"
   ```
   - Click **Save** and reboot the app so `trade_history.csv` and `bot_weights.json` save permanently.
