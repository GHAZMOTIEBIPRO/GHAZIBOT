# GHAZI RADAR — development committee (2026-12-11)

Scope: deals only. Baseline from data snapshot 75cb97ee2b07679ae6d9ee4ad393bd404004f851: 50,000 catalog rows, 8,227 offers, 563 registered sources, 214 working, 38 productive, 109 catalog stores, 0 grade A, 1,548 catalog rows and 874 offers dropped by caps. These are not global market totals.

## Workstreams
1. Governance: review changes and verify publication; no purchases, trading changes, secrets, or stale-state publisher reruns.
2. Competitor intelligence: Kanbkam, Raqib, Sa3rha, Waffer, Offers Radar, D4D, Musajil, Keepa, Slickdeals. Benchmark public functions, not their proprietary data or code. No claim that competitors have particular bugs without reproducible evidence.
3. Software: evaluate [Crawlee](https://github.com/apify/crawlee) (Apache-2.0), [changedetection.io](https://github.com/dgtlmoon/changedetection.io) (Apache-2.0), [MiniSearch](https://github.com/lucaong/minisearch) (MIT), [PriceBuddy](https://github.com/jez500/pricebuddy) (GPL-3.0; study or separately evaluate obligations), [Open Prices](https://github.com/openfoodfacts/open-prices) (AGPL-3.0 code, ODbL data). Review pinned release licences, vulnerabilities, resource needs and tests before importing; do not use protection bypass features.
4. Saudi census: prioritize grocery, beauty, baby, tools, appliances; official store domains and public offer pages; apps and flyer links are research leads only.
5. Global census: GCC, US/Canada, Europe/UK, Turkey, China, Japan/Korea, India and Australia. Require direct Saudi delivery evidence, currency, shipping costs and variant/condition before showing as purchasable.
6. Feed acquisition: Saudi Tawfeer [developer docs](https://sauditawfeer.com/en/developers/) CC-BY-4.0, visible attribution and provider test date. Amazon Creators API, Admitad, Awin, eBay feeds require authorization; no invented API access. Open Prices ODbL requires attribution and separate licence-compatible dataset; historic observations not live offers; measure Saudi coverage first.
7. Scale: manifest + immutable category/store shards, backward compatible reader, atomic publication, fail closed if shard missing; measure compressed bytes, mobile load, CI duration; no arbitrary cap increase.
8. Product identity: exact GTIN/MPN+brand+variant+condition+currency, reject ambiguous links; do not use fuzzy text match as identity. Preserve comparison coverage across caps and age filtering.
9. Price quality: distinguish merchant reference price from observed price, timestamp all observations, audit samples and freshness.
10. Coupons: official vs third-party, explicit terms and expiry, seasonal archive handling, no claims of checkout tests.
11. UX: Arabic RTL mobile, filters, total delivered price, condition, timestamp, searchable paginated catalog, price charts, favorites and notification opt-in; test slow network and accessibility.
12. QA and compliance: offline unit/adversarial tests, mobile browser fixture, real-data replay, security/license checks, staged rollout and rollback; source-specific robots/terms and backoff.

## Acceptance
Every cycle report changed unique merchant domains, productive stores, rows and offers by tier/category, old/expired/duplicate rejects, price evidence grades, errors and p95 latency, exact comparison groups, PR+CI+data snapshot links. Candidate, authorized, connected, working and productive counts must stay distinct. No claim of full market coverage or installation of third-party software from research alone.

Research inventory PR adds channels only. No automated scraping or external installation enabled. Review official free feeds first; explicit permission and compatible licence are mandatory.
