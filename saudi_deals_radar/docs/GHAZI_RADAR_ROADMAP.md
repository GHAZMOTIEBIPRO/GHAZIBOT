# GHAZI RADAR — development roadmap (2026-12-09)
Observed baseline: ops-status.json at 11:53 UTC; 461 discovered / 158 working / 26 producing; 758 >=50% offers (all B), 774 at 30–49%, 426 at 10–29%.
- Phase 1: approved concept 02 traced flat; retain all existing IDs, CSP, paths and price gates; mobile UI and category/store visibility.
- Phase 2: reconcile existing PR #483 against latest main; coupons, comparison, classifier, directory discovery. No duplicate implementation. Run full tests and inspect live data before merge.
- Phase 3: expand permitted official merchant feeds/affiliate APIs with measured yield, prioritized sparse categories, per-source freshness and rejection logs. Never bypass blocks. No paid services without authorization.
- Phase 4: taxonomy; retain source labels and unknown bucket. Exact GTIN/MPN/variant/condition matches. Total delivered price only when costs known. Audit grade A=0 despite history; never promote B without observed evidence.
- Phase 5: merchant-published vs checkout-tested coupons; source evidence, terms, expiry, observation timestamp. No invented codes or claims of test success.
- Acceptance: CI, mobile/desktop, runtime verification, rollback. Standalone export must be regenerated and separately published; trading files untouched.

## Integration checkpoint
PR #483 is incorporated into PR #514 by merge commit, preserving latest main asset routes. UI now excludes stale/future coupons and explicit expired ISO dates, separates comparison currencies and unmatched items, and limits catalog observations to seven days. Added dedicated read-only PR quality gate (engine tests, mobile/desktop browser fixtures, standalone and screenshots). No deployment or live coupon success claimed. Vercel API returned 403 for the selected team project; no production settings changed.
