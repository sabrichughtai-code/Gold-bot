# XAU/USD Hybrid Quant Gold Bot (v8)

## What Was Fixed in v8
1. **Spot XAU/USD Auto-Calibration ($15-$20 Price Mismatch Fix):** Tokenized gold feeds (`PAXGUSDT`) often trade at a $10-$20 discount/premium compared to spot XAU/USD. v8 automatically calibrates the live OHLCV feed against true XAU/USD spot/futures quotes and provides a manual offset box in the sidebar.
2. **Zero-Repaint Closed-Candle Engine:** Indicators, SMC/ICT Liquidity Sweeps, and Fair Value Gaps (FVGs) are evaluated strictly on **confirmed closed candles (`iloc[-2]`)** rather than flickering live ticks.
3. **15-Minute Sticky Signal Lock:** Once a `>=75%` confluence setup triggers, it locks in session memory with Entry, Stop Loss, Breakeven, Target 1, and Target 2 until TP1/SL is hit or the lock window expires.
4. **Balanced 100-Point Scoring:** Eliminates the 35-40% dead-zone deadlock so valid trend + SMC setups cleanly reach 75-90% while choppy markets stay below threshold.
