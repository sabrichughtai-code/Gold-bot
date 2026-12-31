# PMEX Hybrid Quant Gold Bot (Final Release v4.1)

A production-ready Streamlit web application for intraday and scalping gold signals (XAU/USD mapped to PMEX contracts), featuring:
- **Exact PMEX Net Profit & Tax Calculator:** Calculates round-trip Broker Commission, 15% Provincial Sales Tax (SST/GST), PMEX Exchange Fee (0.009% or Rs. 30 floor), SECP & IPF levies, Net Break-Even price move ($), and 5% / 10% Capital Gains Tax (CGT) on profits.
- **Anti-Churn Fee Guard:** Automatically ensures SL and TP levels clear round-trip PMEX charges.
- **Intermarket Macro Radar:** Live US Dollar Index (`DX-Y.NYB`), US 10-Year Treasury Yield (`^TNX`), Silver (`SI=F`), and rolling Gold-DXY correlation regime detection (Inverse vs. Safe-Haven mode).
- **SMC / ICT Confluence Engine:** Liquidity Sweep detection, Fair Value Gaps (FVG), and Premium/Discount zones.
- **Technical Indicators & Session Killzones:** 1H & 15m Trend Alignment, Fast EMAs (9/21), VWAP, RSI, ATR dynamic targets, and London/NY Killzone filtering.
- **3-Stage Trade Execution Plan:** Entry, Stop Loss, Fee-Free Breakeven trigger (1:1 + Fees), Take Profit 1 (50% close), and Take Profit 2 (full close).
- **Multi-Timeframe Support & Resistance:** Automatic levels across 1m, 3m, 5m, 15m, 1H, and Daily timeframes.
- **Full Weekly US Economic News Calendar (PKT):** Advance schedule of upcoming high & medium impact USD events with dates, PKT times, and automatic 25-minute trading shield.
