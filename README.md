# XAU/USD Hybrid Quant Gold Bot v10

Broker-independent XAU/USD (Spot Gold) trading dashboard in **Asia/Karachi (PKT)** timezone with Exness-matched institutional spot pricing, 0.3s WebSocket ticker, Volume Profile (VRVP & FRVP), full ICT/SMC + Price Action engine, Always-On Instant Long/Short levels, 4 tabs, and GitHub REST API auto-audit.

## Permanent Free Storage Setup (Streamlit Cloud Secrets)
1. Go to **GitHub -> Settings -> Developer settings -> Personal access tokens -> Tokens (classic)**.
2. Click **Generate new token (classic)**, select the **`repo`** scope, and copy the `ghp_...` token.
3. Open your app on **share.streamlit.io -> Settings -> Secrets** and paste:
```toml
GITHUB_TOKEN = "ghp_your_token_here"
GITHUB_REPO = "your-username/your-repo"
GITHUB_BRANCH = "main"
```
4. Save and reboot the app so `trade_history.csv` and `bot_weights.json` persist across restarts.
