# SPX Intelligence Ω — preliminary integration audit (2026-12-04)

No external code copied, no new dependency, no provider request, no data download, no live decision authority.

| Reference | Inspected | Decision |
| --- | --- | --- |
| [Edge GEX Lab](https://github.com/simonro/Edge-GEX-Lab) | MIT; gexlab/engine/gex.py and guidance/build.py | Existing GEX arithmetic and maps overlap. New pilot: explicit near-reference chain coverage, dated OI, multiplier, net/gross and gross strike concentration. Independent implementation; upstream more sophisticated GEX coverage estimate not reproduced. |
| [Traders Edge MCP](https://github.com/jsconiers/traders-edge-mcp) | MIT; README and tree | Existing gamma walls/flip and higher Greeks overlap. Cboe delayed quote path remains blocked by standing policy; broker-account connections and position tools not needed. No integration. |
| [APEX Gamma](https://github.com/mrose105/apex-gamma) | README and tree; no detected license | Gamma arc lifecycle is a hypothesis, not established predictive edge. No copying, no execution/position-manager code. Requires authorized time-series data and prospective validation. |
| [GEX Backtesting](https://github.com/emlama/gex-backtesting) | README and tree; no detected license | README claims 513 daily Polygon files, repository description says 305. No dataset downloaded, no data rights verified; no code copied. Study concentration and multiple-testing controls independently. |
| [CHRD Pine](https://github.com/chris-c-thomas/chrd-tradingview-pine-scripts) | MIT; README and tree | Compare trend lifecycle, intraday analyst and 0DTE timing with existing Pine. No Pine import or performance claim yet. |

## Pilot
`options_radar/spx_intelligence_shadow.py` operates on explicit in-memory rows, only one root and expiry, no fallback to SPY for SPX, distinguishes implied forward from cash. 95% observed coverage is a proposed diagnostic threshold, not a validated edge. Missing/stale OI and unconfirmed complete chain suppress levels. Call/put walls use largest gross side-specific strike exposure; not net walls. No gamma flip from static data; no claims about dealer inventory. Tests are synthetic.

Existing `ghazi_gex_multi.py` and `free_gamma_engine.py` already implement walls/flip; the former also calculates higher Greeks. Do not enable blocked Cboe paths. Before operational wiring: validate explicit chain completeness and expiry/settlement, current authorized reference and OI date, gamma/multiplier provenance, private delivery rights and forward-vs-cash separation. Run independent historical/paper study before assigning any signal authority.

Remaining: 10 other candidates not audited this round; competitor parity, full scenarios, strike ranking, CHRD indicator comparison and real-session evaluation are NOT_RUN. PR #484 remains separate.
