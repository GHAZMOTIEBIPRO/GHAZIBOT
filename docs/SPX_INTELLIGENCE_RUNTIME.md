# SPX Intelligence runtime phase — 2026-12-04

## Decisions and evidence
#484 and #485 merged; #485 was a synthetic-only diagnostic until this change. This patch integrates the diagnostic in the already authorized options hunter, with a private /gamma SPX or /gamma NDX command. The scheduled dry run now validates the private message HTML without logging its contents. No external repo executed or copied. No trade orders, no new dependency, no additional requests in the scheduled scan, no new storage. On-demand command fetches a single root only.

A quality failure is an expected outcome: complete pagination alone is not proof of exchange-wide coverage; missing inventory, unknown OI, stale quotes or a partial page cause refusal. The input is indicative, not OPRA. Only regular full sessions and same-day index weeklies are eligible. No cash index substitution; model is Black-76 on parity forward, not observed dealer inventory. Gamma flip is not inferred. No signal or execution authority.

## Ten further candidate metadata checks
- itsfabtrading/Gex-Multi (Apache-2.0): already has independent counterpart ghazi_gex_multi.py; source permissions remain blocked.
- nguyen-derrick/GammaBoard (no detected license): dashboard and Black-Scholes; no copy.
- Alexduanran/spx-0dte-archive (no detected license): data provenance and redistribution rights not verified; no download.
- EazyDuz1t/EzOptions-Schwab (GPL-3.0): requires Schwab and license review; no integration.
- tony3641/spx_0dte_option_trading_framework_ib (no detected license): IBKR path, not needed now.
- TradingSignalBot/tradingview-strategies (MIT): ORB and retest comparison research only; no new live authority.
- jayadevrana/tradestation-0dte-options-bot (MIT): ATM selection and risk controls, order execution explicitly excluded.
- fineticlabs/spy-signal-platform (no detected license): metadata-level only.
- PineGen-AI/range-compression-expansion-strategy (no detected license): compression hypothesis, no copy.
- toomanyforks/ema-vwap-0dte-study (no detected license): study description, results not independently replicated.

## Other candidates
lambdaclass/options_portfolio_backtester (MIT, public README): historical options strategy comparison, requires authorized data. goldspanlabs/optopsy (AGPL-3.0): separate license review, do not incorporate. M-man2591/0dte-research-platform: research methods, synthetic chains are not real trading returns. These are preliminary screening decisions, not execution audits.

## Remaining priority gaps
Historical 0DTE bid/ask series with lawful access; causal pre-expansion test and out-of-sample costs; scenario calibration (CALL/PUT/WAIT, targets, invalidation); strike candidates ranked by quality and budget after signal validation; verify actual Telegram receipt and mobile layout. PR #470 still separate and needs reconciliation, not blind merge.

Runtime dry-run 47424121122 exposed negative quote age caused by measuring time before collection. Fix measures after collection and rejects future timestamps and stale model-parity inputs. This run was at session close, so it does not prove live gamma coverage or owner delivery.
