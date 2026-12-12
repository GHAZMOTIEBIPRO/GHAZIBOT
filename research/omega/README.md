# Omega research tournament — 2026-12-12

Research only; not connected to production, brokerage, alerts or trading. No profitability claim.

## Protocol
Alpaca Paper Trading IEX SPY 5-minute bars, January–March in 2024, 2025, 2026. 15,106 returned bars, 181 complete regular sessions (61/59/61). Five rule families, five lookbacks (3,4,5,6,8 bars), four target/stop pairs (10/10,20/10,20/15,30/15 bps). One signal per session during first 90 minutes; next bar open; stop-first ambiguity, adverse gap handled; two bps hypothetical round-trip cost. 2024 ranks top 20 with >=20 trades, 2025 filters positive mean and >=20 trades, then 2026 reports performance. This is exploratory: 100 variants, no multiplicity correction, no untouched future holdout after review. SPY proxy returns are not SPXW returns.

## Results
100 tested, eight positive in 2024, four of top 20 positive in 2025 (including two with negative 2024 means). Only one of 100 positive in all three years with >=20 trades each: pullback, lookback 4, target 30 bps, stop 15 bps.
2024: 47 trades, +0.046 bps mean net; 2025: 51, +2.053; 2026: 45, +0.768.
2026 sum-of-returns drawdown: 109.92 bps. All three years combined mean ~1.00 bps. No live validation.

## Option transfer sanity check (not independent)
March 2–4 2026, same SPY signal, SPXW matching direction, closest completed signal-bar trade price to $250 within $200–300, 5-point grid within +/-180 of rounded SPY opening proxy, next bar open only if in budget. Exit at target 50% or 100%, stop 30%, or 11:00 ET, stop-first same-bar, assumed 5% each side. March 2 no signal. March 3 SPXW260303P06620000 entry 2.55, -36.67% for both targets. March 4 SPXW260304C06890000 entry 2.47, +35.71%/+80.95%. 1,325 option bars across 139 returned symbols. Two trades are insufficient. Dates overlap with underlying tournament holdout. No NBBO, no execution guarantee.

## External research references
- https://github.com/emlama/gex-backtesting — repository describes 513 days enriched SPX 0DTE trades; check license, provenance and availability before using.
- https://github.com/Alexduanran/spx-0dte-archive — delayed Cboe data and gamma proxy.
- https://github.com/dremg/osbt-public — open-source backtester; data not included.
- https://optionlemma.com/research/ — independent comparison target, published backtest methodology.
- https://support.spotgamma.com/hc/en-us/articles/15298463039251-0DTE-Options-Explained-What-They-Are-and-How-to-Trade-Them — real-time flow reference; proprietary rules not replicated.
- https://www.reddit.com/r/options/comments/1r0hoqa/hundreds_of_spx_0dte_backtests_later_here_are_my/ — self-reported evidence, delta targeting, not audited.
- https://www.reddit.com/r/options/comments/1rkx5vr/0dte_opening_range_breakout_strategy_on_spy_full/ — self-reported ORB study.

No source code or paid proprietary algorithm copied. No claim of comparing 100 individual traders. Next: frozen candidate independent SPXW historical quotes, session-level validation, realistic costs, then paper observation. Do not enable production from these results. The tournament module accepts supplied bar arrays; no API keys or market-data files committed. Synthetic smoke check passed; full CI not established.
