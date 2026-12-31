# Universal XAU/USD Hybrid Quant Gold Bot (Final Broker-Independent Edition)

A clean, broker-independent Streamlit web application for intraday and scalping Gold (XAU/USD) signals, featuring:
- **Anti-Block Dual Live Gold Feed:** Uses Yahoo Finance (`GC=F`) with automatic 24/7 fallback to Binance Spot Gold (`PAXGUSDT`) so Streamlit Cloud never crashes or hits rate limits.
- **Pure XAU/USD Trade Execution Plan:** Exact Entry Price ($), Stop Loss ($), Breakeven Shift Level ($), Take Profit 1 ($), Take Profit 2 ($), Risk-to-Reward Ratio (R:R), and Dollar Move ($) calculations—usable on any platform (PMEX, Exness, XM, MT4/MT5, etc.).
- **100-Point Hybrid Quant & SMC/ICT Confluence Engine:** 1H & 15m trend alignment, fast EMAs (9/21), VWAP, RSI, Liquidity Sweep detection, Fair Value Gaps (FVG), Premium/Discount zones, and London/NY Killzones.
- **Intermarket Macro Radar:** Live US Dollar Index (`DX-Y.NYB` / `UUP`), US 10-Year Treasury Yield (`^TNX`), Silver (`SI=F`), and rolling Gold-DXY correlation regime detection.
- **Multi-Timeframe Support & Resistance + Weekly US Economic News Calendar (PKT).**
