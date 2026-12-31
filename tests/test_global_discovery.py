import datetime as dt
import unittest
import urllib.error

from ghazi_global_discovery.engine import CHECKS, discover, review_gate, scan


class DiscoveryTests(unittest.TestCase):
    def test_all_formats(self):
        cases = {
            "github": {"items": [{"full_name": "a/b", "html_url": "https://github.com/a/b", "license": {"spdx_id": "MIT"}}]},
            "gitlab": [{"path_with_namespace": "a/b", "web_url": "https://gitlab.com/a/b"}],
            "codeberg": {"data": [{"full_name": "a/b", "html_url": "https://codeberg.org/a/b"}]},
            "huggingface-models": [{"id": "a/b", "tags": ["license:mit"]}],
            "huggingface-datasets": [{"id": "a/b", "tags": ["license:cc-by-4.0"]}],
            "zenodo": {"hits": {"hits": [{"metadata": {"title": "Sample", "license": {"id": "cc-by-4.0"}}, "doi_url": "https://doi.org/10.1/x"}]}},
            "openalex": {"results": [{"display_name": "Study", "id": "https://openalex.org/W1"}]},
            "crossref": {"message": {"items": [{"title": ["Study"], "URL": "https://doi.org/10.1/x"}]}},
        }
        for source, payload in cases.items():
            with self.subTest(source=source):
                result = discover(source, "options & prices", transport=lambda url: payload)
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0]["status"], "quarantined")
                self.assertFalse(result[0]["execution_grade"])

    def test_encoded_query_and_fixed_endpoint(self):
        def fake(url):
            self.assertTrue(url.startswith("https://api.github.com/search/repositories?"))
            self.assertIn("q=x%26q%3Dy", url)
            return {"items": []}
        discover("github", "x&q=y", transport=fake)

    def test_unknown_source(self):
        with self.assertRaises(ValueError):
            discover("https://localhost", "x")

    def test_bad_limit(self):
        with self.assertRaises(ValueError):
            discover("github", "x", limit=21)

    def test_malformed_response(self):
        report = scan("x", ["github"], transport=lambda url: {"wrong": []})
        self.assertEqual(report["runs"][0]["status"], "error")
        self.assertEqual(report["approved"], 0)

    def test_http_failure_not_retried(self):
        calls = []
        def bad(url):
            calls.append(url)
            raise urllib.error.HTTPError(url, 429, "limited", {}, None)
        report = scan("x", ["github", "github"], transport=bad)
        self.assertEqual(len(calls), 1)
        self.assertEqual(report["runs"][0]["http_status"], 429)

    def test_dedup(self):
        item = {"full_name": "a/b", "html_url": "https://github.com/a/b"}
        report = scan("x", ["github"], transport=lambda url: {"items": [item, item]})
        self.assertEqual(len(report["candidates"]), 1)

    def test_untrusted_link(self):
        result = discover("github", "x", transport=lambda url: {"items": [
            {"name": "bad", "html_url": "http://localhost"}]})
        self.assertEqual(result[0]["url"], "")


class GateTests(unittest.TestCase):
    def setUp(self):
        self.candidate = {"source": "github", "kind": "code", "asset_scope": "code_only", "url": "https://github.com/a/b", "archived": False}
        self.pin = "a" * 40
        self.evidence = {
            check: {"result": "pass", "reviewer": "reviewer", "evidence": "record",
                    "revision": self.pin, "origin": self.candidate["url"],
                    "reviewed_at": dt.datetime.now(dt.timezone.utc).isoformat()}
            for check in CHECKS
        }
        self.evidence["license"].update(code_only_verified=True, verified_license="MIT", commercial_use=True)

    def test_complete_is_only_manual_eligibility(self):
        result = review_gate(self.candidate, self.pin, self.evidence)
        self.assertTrue(result["eligible_for_manual_integration_review"])
        self.assertFalse(result["auto_merge"])
        self.assertFalse(result["execution_grade"])

    def test_missing_each_check(self):
        for check in CHECKS:
            with self.subTest(check=check):
                evidence = {k: v for k, v in self.evidence.items() if k != check}
                self.assertFalse(review_gate(self.candidate, self.pin, evidence)["eligible_for_manual_integration_review"])

    def test_license_rejects_gpl_unknown(self):
        for license_id in ["GPL-3.0", "NOASSERTION", "CC-BY-NC-4.0"]:
            self.evidence["license"]["verified_license"] = license_id
            self.assertFalse(review_gate(self.candidate, self.pin, self.evidence)["eligible_for_manual_integration_review"])

    def test_revision_mismatch(self):
        self.assertFalse(review_gate(self.candidate, "b" * 40, self.evidence)["eligible_for_manual_integration_review"])

    def test_private_origin(self):
        self.candidate["url"] = "https://localhost/evil"
        self.assertFalse(review_gate(self.candidate, self.pin, self.evidence)["eligible_for_manual_integration_review"])

    def test_no_pin(self):
        self.assertFalse(review_gate(self.candidate, "main", self.evidence)["eligible_for_manual_integration_review"])

    def test_archived(self):
        self.candidate["archived"] = True
        self.assertFalse(review_gate(self.candidate, self.pin, self.evidence)["eligible_for_manual_integration_review"])

    def test_data_needs_separate_rights(self):
        self.candidate["kind"] = "dataset"
        self.assertFalse(review_gate(self.candidate, self.pin, self.evidence)["eligible_for_manual_integration_review"])

    def test_future_date(self):
        self.evidence["security"]["reviewed_at"] = "2999-01-01T00:00:00+00:00"
        self.assertFalse(review_gate(self.candidate, self.pin, self.evidence)["eligible_for_manual_integration_review"])

    def test_security_failed(self):
        self.evidence["security"]["result"] = "fail"
        self.assertFalse(review_gate(self.candidate, self.pin, self.evidence)["eligible_for_manual_integration_review"])

    def test_code_license_does_not_cover_dataset(self):
        self.candidate["asset_scope"] = "unknown"
        self.assertFalse(review_gate(self.candidate, self.pin, self.evidence)["eligible_for_manual_integration_review"])

    def test_blank_attestation(self):
        self.evidence["security"]["reviewer"] = "  "
        self.assertFalse(review_gate(self.candidate, self.pin, self.evidence)["eligible_for_manual_integration_review"])

    def test_cross_origin(self):
        self.candidate.update(source="gitlab")
        self.assertFalse(review_gate(self.candidate, self.pin, self.evidence)["eligible_for_manual_integration_review"])


class WeeklyTests(unittest.TestCase):
    def test_one_bad_item_preserves_valid_siblings(self):
        rows = discover("github", "stocks", transport=lambda _: {"items": [None, {"name": "SPY"}]})
        self.assertEqual([r["name"] for r in rows], ["SPY"])

    def test_duplicate_doi_and_query(self):
        from ghazi_global_discovery.weekly import collect
        def fake(url):
            if "openalex" in url:
                return {"results": [{"display_name": "SPY options", "doi": "https://doi.org/10.1055/ABC"}]}
            return {"message": {"items": [{"title": ["SPY options"], "URL": "https://dx.doi.org/10.1055/abc"}]}}
        report = collect("master", ["openalex", "crossref"], transport=fake)
        self.assertEqual(len(report["candidates"]), 1)
        self.assertEqual(report["approved"], 0)

    def test_archived_and_old_excluded(self):
        from ghazi_global_discovery.weekly import collect
        def fake(url):
            return {"items": [{"name": "a", "archived": True},
                              {"name": "b", "pushed_at": "2018-01-01T00:00:00Z"}]}
        report = collect("master", ["github"], transport=fake)
        self.assertEqual(report["excluded"], 2)
        self.assertEqual(report["candidates"], [])

    def test_render_never_emits_active_markup(self):
        from ghazi_global_discovery.weekly import safe
        self.assertEqual(safe("A\n<svg>\u202e[B]"), "A svg B")

    def test_master_topic_and_existing_mirror(self):
        from ghazi_global_discovery.weekly import collect
        def fake(url):
            return {"items": [{"name": name, "html_url": "https://github.com/"+slug}
                              for name, slug in [("Bitcoin trading costs", "a/b"),
                                                 ("SPY options", "waterscep/sks-options-dataset-hist"),
                                                 ("SPY options quotes", "a/c")]]}
        report = collect("master", ["github"], transport=fake)
        self.assertEqual([r["name"] for r in report["candidates"]], ["SPY options quotes"])
        self.assertEqual(report["excluded"], 2)


class V2Tests(unittest.TestCase):
    def test_catalog(self):
        from ghazi_global_discovery.v2 import CATALOG, ALL_SOURCES
        self.assertEqual(len(CATALOG), 11)
        self.assertEqual(len(ALL_SOURCES), 18)

    def test_scope_rejects_path_injection(self):
        from ghazi_global_discovery.v2 import plan, ConfigurationRequired
        for source, target in [("bitbucket", "../x"), ("sourceforge", "https://localhost"), ("azure-devops", "org/../root")]:
            with self.subTest(source=source), self.assertRaises(ConfigurationRequired):
                plan(source, "test", 2, target, {})

    def test_token_never_in_url(self):
        from ghazi_global_discovery.v2 import plan
        req = plan("gitcode", "stocks&q=x", 2, env={"GHAZI_GITCODE_TOKEN": "secret-test"})
        self.assertNotIn("secret-test", req.full_url)
        self.assertIn("q=stocks%26q%3Dx", req.full_url)
        self.assertEqual(req.get_header("Authorization"), "Bearer secret-test")

    def test_missing_auth_and_scope_no_network(self):
        from ghazi_global_discovery.v2 import search
        def deny(_):
            self.fail("network called without credentials or scope")
        report = search("test", ["gitcode", "sourcehut", "azure-devops", "sourceforge", "bitbucket"], env={}, fetch=deny)
        self.assertEqual({r["status"] for r in report["runs"]}, {"configuration_required"})

    def test_extra_parsers(self):
        from ghazi_global_discovery.v2 import search
        fixtures = {
            "gitee": [{"full_name": "a/b", "html_url": "https://gitee.com/a/b"}],
            "gitcode": [{"full_name": "a/b", "html_url": "https://gitcode.com/a/b", "public": 1}],
            "sourceforge": {"name": "Project", "shortname": "test", "private": False},
            "bitbucket": {"values": [{"name": "repo", "is_private": False,
                                     "links": {"html": {"href": "https://bitbucket.org/a/b"}}}]},
            "gitea": {"data": [{"name": "repo", "html_url": "https://gitea.com/a/b", "private": False}]},
            "forgejo": {"data": [{"name": "repo", "html_url": "https://code.forgejo.org/a/b", "private": False}]},
            "launchpad": {"entries": [{"display_name": "repo", "web_link": "https://launchpad.net/abc", "private": False}]},
            "azure-devops": {"value": [{"name": "repo", "webUrl": "https://dev.azure.com/org/proj/_git/repo",
                                        "project": {"visibility": "public"}}]},
            "sourcehut": {"data": {"user": {"canonicalName": "~a", "repositories": {"results": [
                {"name": "b", "visibility": "PUBLIC"}]}}}},
            "radicle": [{"rid": "rad:z123456789abcdefgh", "name": "repo"}],
        }
        targets = {"sourceforge": "test", "bitbucket": "a", "azure-devops": "org/proj", "sourcehut": "a"}
        for source, payload in fixtures.items():
            with self.subTest(source=source):
                report = search("test", [source], targets=targets, fetch=lambda _: payload,
                                env={"GHAZI_GITCODE_TOKEN": "secret-test", "GHAZI_SOURCEHUT_TOKEN": "secret-test"})
                self.assertEqual(report["runs"][0]["status"], "ok")
                self.assertEqual(len(report["candidates"]), 1)
                self.assertEqual(report["candidates"][0]["status"], "quarantined")
                self.assertFalse(report["candidates"][0]["execution_grade"])

    def test_private_and_forged_origin_excluded(self):
        from ghazi_global_discovery.v2 import search
        report = search("test", ["gitea"], fetch=lambda _: {"data": [
            {"name": "private", "html_url": "https://gitea.com/a/p", "private": True},
            {"name": "forged", "html_url": "https://github.com/a/b"},
            {"name": "local", "html_url": "https://localhost/a/b"}]})
        self.assertEqual(report["candidates"], [])

    def test_sourcehut_fixed_read_only_query_and_public_filter(self):
        from ghazi_global_discovery.v2 import search
        def fake(req):
            import json
            self.assertEqual(req.get_method(), "POST")
            self.assertIn("query PublicRepos", json.loads(req.data)["query"])
            return {"data": {"user": {"canonicalName": "~a", "repositories": {"results": [
                {"name": "x", "visibility": "PRIVATE"}, {"name": "y", "visibility": "PUBLIC"}]}}}}
        report = search("test", ["sourcehut"], targets={"sourcehut": "a"}, env={"GHAZI_SOURCEHUT_TOKEN": "test"}, fetch=fake)
        self.assertEqual([r["name"] for r in report["candidates"]], ["~a/y"])

    def test_http_429_not_retried(self):
        from ghazi_global_discovery.v2 import search
        calls = []
        def fake(req):
            calls.append(req.full_url)
            raise urllib.error.HTTPError(req.full_url, 429, "rate limited", {}, None)
        report = search("test", ["gitee", "gitee"], fetch=fake)
        self.assertEqual(len(calls), 1)
        self.assertEqual(report["runs"][0]["http_status"], 429)

    def test_scope_does_not_become_search_or_approval(self):
        from ghazi_global_discovery.v2 import search
        report = search("stocks", ["sourceforge"], targets={"sourceforge": "test"},
                        fetch=lambda _: {"name": "Different", "shortname": "test", "private": False})
        self.assertEqual(report["runs"][0]["mode"], "project")
        self.assertEqual(report["approved"], 0)

    def test_transport_rejects_unlisted_host_and_mutating_request(self):
        import urllib.request
        from ghazi_global_discovery.v2 import validate_request, plan
        for url in ("https://localhost/api/v1/repos/search", "https://gitea.com/api/v1/admin/users",
                    "https://gitea.com:8443/api/v1/repos/search"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_request(urllib.request.Request(url))
        with self.assertRaises(ValueError):
            validate_request(urllib.request.Request("https://gitea.com/api/v1/repos/search", data=b"x"))
        validate_request(plan("gitea", "x", 2, env={}))

    def test_relevance_and_origin_mismatch_legacy(self):
        from ghazi_global_discovery.v2 import search
        def legacy(query, sources, limit):
            return {"runs": [{"source": "github", "status": "ok", "count": 1}],
                    "candidates": [{"name": "spoof", "description": "", "url": "https://gitea.com/a/b"}]}
        self.assertEqual(search("x", ["github"], legacy_scan=legacy)["candidates"], [])
        report = search("stock", ["gitea"], fetch=lambda _: {"data": [
            {"name": "b", "html_url": "https://gitea.com/a/b"},
            {"name": "stock", "html_url": "https://gitea.com/a/stock"}]})
        self.assertEqual(report["candidates"][0]["matched_terms"], ["stock"])

    def test_master_rejects_spy_ambiguity_and_non_us_markets(self):
        from ghazi_global_discovery.weekly import relevant
        rejected = [
            "Machine learning for Gravity Spy: Glitch classification and dataset",
            "The potential of historical spy-satellite imagery to support research",
            "NASA mulls options for Hubble-grade spy telescopes",
            "Historical Dictionary of British Spy Fiction",
            "Remote Operated Spy Robot Vehicle",
            "SPYvsSPY Spy vs. Spy Data",
            "Cold War spy satellite images",
            "Indian Stock Market Minute Data",
            "NSE BSE stock market data MCP",
            "SPY historical data",  # ambiguous without financial terms
        ]
        accepted = [
            "Historical US options data in Python for a single SPY expiration",
            "Empirical Evidence of the Volatility Smile in SPY Options Markets",
            "Forecastable but Priced: Intraday Volatility Forecasts in SPY 0DTE Options",
            "Financial stock market OHLCV data",
            "Tastytrade research MCP options trading",
            "SPX and SPY options",
        ]
        for title in rejected:
            with self.subTest(title=title):
                self.assertFalse(relevant(title))
        for title in accepted:
            with self.subTest(title=title):
                self.assertTrue(relevant(title))

    def test_master_filter_counts_and_generic_opt_out(self):
        from ghazi_global_discovery.v2 import search, markdown
        payload = {"data": [
            {"name": "Gravity Spy dataset", "html_url": "https://gitea.com/a/b"},
            {"name": "SPY options data", "html_url": "https://gitea.com/a/c"},
            {"name": "Indian stock minute data", "html_url": "https://gitea.com/a/d"},
        ]}
        report = search("SPY options historical data", ["gitea"], fetch=lambda _: payload, profile="master")
        self.assertEqual([r["name"] for r in report["candidates"]], ["SPY options data"])
        self.assertEqual((report["runs"][0]["count"], report["runs"][0]["kept"], report["excluded"]), (3, 1, 2))
        self.assertIn("Returned | Kept", markdown(report))
        self.assertEqual(len(search("test", ["gitea"], fetch=lambda _: payload)["candidates"]), 3)

    def test_cli_explicit_query_retains_master_filter(self):
        from unittest.mock import patch
        from ghazi_global_discovery.v2 import main
        import contextlib
        import io
        expected = {"runs": [{"status": "ok"}], "candidates": []}
        for flag, profile in [([], "master"), (["--unfiltered"], None),
                              (["--profile", "legal"], "legal")]:
            with patch("sys.argv", ["v2", "--query", "SPY options data"] + flag), \
                    patch("ghazi_global_discovery.v2.search", return_value=expected) as mocked, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
                self.assertEqual(mocked.call_args.kwargs["profile"], profile)


class V3Tests(unittest.TestCase):
    def test_snapshot(self):
        from ghazi_global_discovery.v3 import SNAPSHOT, DESKS, read_report, review
        result = review(read_report(SNAPSHOT))
        self.assertEqual(result["candidate_count"], 17)
        self.assertEqual(len(result["desks"]), len(DESKS))
        self.assertEqual(result["desks"]["license"]["observed"], 5)
        self.assertEqual(result["desks"]["adoption"]["blocked"], 17)
        self.assertEqual(result["approved"], 0)

    def test_malicious_report_cannot_approve(self):
        from ghazi_global_discovery.v3 import review
        row = dict(source="github", kind="code", name="x", url="https://github.com/a/b",
                   approved=True, execution_grade=True, audit_observation={
                       "revision": "a" * 40, "license_blob": "b" * 40,
                       "observed_license": "MIT", "finding": "approved"})
        result = review({"approved": 100, "candidates": [row]})
        self.assertEqual(result["approved"], 0)
        self.assertFalse(result["execution_grade"])
        self.assertEqual(result["candidates"][0]["status"], "quarantined")
        self.assertEqual(result["desks"]["security"]["pending"], 1)

    def test_invalid_and_duplicate(self):
        from ghazi_global_discovery.v3 import review
        row = dict(source="github", kind="code", name="x", url="https://github.com/a/b")
        result = review({"candidates": [row, dict(row, url="https://github.com/A/B/"),
                                        dict(row, url="https://github.com/a/c?token=secret"),
                                        dict(row, url="https://gitlab.com/a/b"), None]})
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["rejected_or_duplicate"], 4)

    def test_wrong_schema(self):
        from ghazi_global_discovery.v3 import review
        for report in ([], {}, {"candidates": "x"}, {"candidates": [None] * 501}):
            with self.subTest(report_type=type(report)):
                with self.assertRaises(ValueError):
                    review(report)

    def test_archive_blocked(self):
        from ghazi_global_discovery.v3 import review
        row = dict(source="github", kind="code", name="x", url="https://github.com/a/b", archived=True)
        self.assertEqual(review({"candidates": [row]})["desks"]["opposition"]["blocked"], 1)

    def test_markdown_does_not_render_untrusted_markup(self):
        from ghazi_global_discovery.v3 import markdown, review
        row = dict(source="github", kind="code", name="<script>![]", url="https://github.com/a/b")
        report = markdown(review({"candidates": [row]}))
        self.assertNotIn("<script>", report)
        self.assertNotIn("![]", report)


class V4Tests(unittest.TestCase):
    def make_rows(self):
        return [dict(t=f"2025-06-16T13:{i:02d}:00Z", o=1, h=2, l=1, c=2, v=3)
                for i in range(30, 45)]

    def audit(self, rows):
        from ghazi_global_discovery.v4 import audit_bars
        return audit_bars(rows, "2025-06-16T13:30:00Z", "2025-06-16T13:44:00Z")

    def test_complete(self):
        report, _ = self.audit(self.make_rows())
        self.assertTrue(report["complete_window"])
        self.assertEqual(report["complete_5m_windows"], 3)
        self.assertEqual(report["complete_15m_windows"], 1)
        self.assertFalse(report["execution_grade"])

    def test_gap(self):
        report, _ = self.audit(self.make_rows()[1:])
        self.assertEqual(report["missing_minutes"], 1)
        self.assertEqual(report["complete_5m_windows"], 2)
        self.assertEqual(report["complete_15m_windows"], 0)

    def test_duplicates_fail_closed(self):
        rows = self.make_rows()
        rows.insert(1, rows[0])
        report, _ = self.audit(rows)
        self.assertEqual(report["issues"]["duplicate_timestamp"], 1)
        self.assertEqual(report["valid"], 14)
        self.assertFalse(report["complete_window"])

    def test_bad_bars(self):
        rows = self.make_rows()
        rows[0]["c"] = 3
        rows[1]["v"] = -1
        rows[2]["l"] = float("nan")
        rows[3]["t"] = "2025-06-16T13:33:00"
        report, _ = self.audit(rows)
        self.assertEqual(report["valid"], 11)
        self.assertEqual(report["issues"]["invalid_ohlcv"], 2)
        self.assertEqual(report["issues"]["invalid_numbers"], 1)
        self.assertEqual(report["issues"]["invalid_timestamp"], 1)

    def test_exact_comparison_not_independence(self):
        from ghazi_global_discovery.v4 import compare
        _, first = self.audit(self.make_rows())
        rows = self.make_rows()
        rows[0]["c"] = 1.5
        _, second = self.audit(rows)
        result = compare(first, second)
        self.assertEqual(result["matching_ohlcv_minutes"], 14)
        self.assertFalse(result["independent_source_confirmation"])

    def test_timestamp_ms(self):
        from ghazi_global_discovery.v4 import timestamp
        self.assertEqual(timestamp(1750080600000), timestamp("2025-06-16T13:30:00Z"))

    def test_audit_does_not_emit_raw_bars(self):
        from ghazi_global_discovery.v4 import audit
        result = audit(dict(symbol="SPY", start="2025-06-16T13:30:00Z",
                            end="2025-06-16T13:44:00Z", series={"a": self.make_rows()}))
        self.assertFalse(result["rights_verified"])
        self.assertFalse(result["quote_quality_verified"])
        self.assertNotIn("bars", result["series"]["a"])


class V5Tests(unittest.TestCase):
    def base(self):
        return dict(symbol="SPY250616C00600000", start="2025-06-16T13:30:00Z",
                    end="2025-06-16T13:30:10Z")

    def trade(self, t="2025-06-16T13:30:00.500000001Z", price=2.0):
        return dict(t=t, p=price, s=1)

    def quote(self, t="2025-06-16T13:30:00.100000001Z", bid=1.9, ask=2):
        return dict(t=t, bid=bid, ask=ask, bid_size=1, ask_size=1)

    def test_nanos_preserved(self):
        from ghazi_global_discovery.v5 import ns
        self.assertEqual(ns("2025-06-16T13:30:00.000000001Z"), 1750080600000000001)
        self.assertEqual(ns("2025-06-16T09:30:00.000000001-04:00"), 1750080600000000001)

    def test_no_quotes_no_inference(self):
        from ghazi_global_discovery.v5 import audit
        result = audit(dict(self.base(), trades=[self.trade()]))
        self.assertEqual(result["price_location_counts"], {"no_usable_prior_quote": 1})
        self.assertFalse(result["institutional_flow_verified"])
        self.assertIsNone(result["gamma_flip"])

    def test_price_location_not_aggressor(self):
        from ghazi_global_discovery.v5 import audit
        result = audit(dict(self.base(), trades=[self.trade()], quotes=[self.quote()]))
        self.assertEqual(result["price_location_counts"], {"at_or_above_ask": 1})
        self.assertFalse(result["buyer_seller_initiation_verified"])

    def test_no_lookahead_or_same_timestamp(self):
        from ghazi_global_discovery.v5 import audit
        for qt in ("2025-06-16T13:30:00.500000001Z", "2025-06-16T13:30:00.600000001Z"):
            result = audit(dict(self.base(), trades=[self.trade()], quotes=[self.quote(qt)]))
            self.assertEqual(result["price_location_counts"], {"no_usable_prior_quote": 1})

    def test_same_timestamp_update_blocks_earlier_quote(self):
        from ghazi_global_discovery.v5 import audit
        result = audit(dict(self.base(), trades=[self.trade()],
                            quotes=[self.quote(), self.quote("2025-06-16T13:30:00.500000001Z")]))
        self.assertEqual(result["price_location_counts"], {"no_usable_prior_quote": 1})

    def test_stale_crossed_and_ambiguous_quotes(self):
        from ghazi_global_discovery.v5 import audit
        t = "2025-06-16T13:30:00.300000001Z"
        for quotes in ([self.quote()], [self.quote(), self.quote(t, 3, 2)],
                       [self.quote(), self.quote(t), self.quote(t)]):
            max_age = 10 if len(quotes) == 1 else 1000
            result = audit(dict(self.base(), trades=[self.trade()], quotes=quotes, max_quote_age_ms=max_age))
            self.assertEqual(result["price_location_counts"], {"no_usable_prior_quote": 1})

    def test_identical_print_not_silently_deleted(self):
        from ghazi_global_discovery.v5 import audit
        row = self.trade()
        result = audit(dict(self.base(), trades=[row, row]))
        self.assertEqual(result["valid_trades"], 2)
        self.assertEqual(result["trade_issues"]["identical_print_unresolved"], 1)

    def test_bad_trade(self):
        from ghazi_global_discovery.v5 import audit
        result = audit(dict(self.base(), trades=[self.trade(price=-1),
                            self.trade("2025-06-16T13:30:10Z")]))
        self.assertEqual(result["valid_trades"], 0)
        self.assertEqual(result["trade_issues"], {"invalid_trade": 1, "outside_window": 1})


class V6Tests(unittest.TestCase):
    def session(self, day="2025-06-16", gap=None):
        import datetime
        start = datetime.datetime.fromisoformat(day + "T13:30:00+00:00")
        rows = [dict(t=(start + datetime.timedelta(minutes=i)).isoformat(),
                     o=100+i/100, h=101+i/100, l=99+i/100, c=100.1+i/100, v=10)
                for i in range(90) if i != gap]
        return dict(source="test", feed="sample", symbol="SPY", kind="stock",
                    start=start.isoformat(), end=(start+datetime.timedelta(minutes=89)).isoformat(), bars=rows)

    def test_import_idempotent_and_gaps(self):
        from ghazi_global_discovery.v6 import connect, ingest, summary
        c = connect()
        data = self.session(gap=0)
        self.assertFalse(ingest(c, data, "synthetic fixture")["idempotent"])
        self.assertTrue(ingest(c, data, "synthetic fixture")["idempotent"])
        s = summary(c)
        self.assertEqual(s["minute_bars"], 89)
        self.assertEqual(s["series"][0]["complete_5m"], 17)
        self.assertEqual(s["series"][0]["complete_15m"], 5)
        c.close()

    def test_conflict_rolls_back(self):
        from ghazi_global_discovery.v6 import connect, ingest, summary
        c = connect()
        data = self.session()
        ingest(c, data, "synthetic")
        data["bars"][0]["c"] = 100.2
        with self.assertRaises(ValueError):
            ingest(c, data, "synthetic")
        self.assertEqual(summary(c)["minute_bars"], 90)
        c.close()

    def test_bad_input_rejected(self):
        from ghazi_global_discovery.v6 import connect, ingest, summary
        c = connect()
        data = self.session()
        data["bars"].insert(1, data["bars"][0])
        with self.assertRaises(ValueError):
            ingest(c, data, "synthetic")
        self.assertEqual(summary(c)["sessions"], 0)
        c.close()

    def test_no_cross_session_or_gap_benchmark(self):
        from ghazi_global_discovery.v6 import baseline_rows, resample
        data = self.session(gap=6)
        rows = [tuple([r["t"]] + [r[k] for k in ("o","h","l","c","v")]) for r in data["bars"]]
        bars = resample(rows, 5)
        observations = baseline_rows([("test", "stock", bars)], 5)
        self.assertEqual(len(observations), 14)

    def test_chronological_holdout(self):
        from ghazi_global_discovery.v6 import connect, ingest, benchmark
        c = connect()
        for date in ("2025-06-16", "2025-06-17", "2025-06-18"):
            ingest(c, self.session(date), "synthetic")
        r = benchmark(c, "test", "sample", "SPY", 5)
        self.assertEqual(r["status"], "pilot_only")
        self.assertEqual(r["training_days"], ["2025-06-16", "2025-06-17"])
        self.assertEqual(r["holdout_day"], "2025-06-18")
        self.assertFalse(r["profitability_validated"])
        self.assertFalse(r["execution_grade"])
        c.close()

    def test_insufficient_sessions(self):
        from ghazi_global_discovery.v6 import connect, ingest, benchmark
        c = connect()
        ingest(c, self.session(), "synthetic")
        self.assertEqual(benchmark(c, "test", "sample", "SPY", 5)["status"], "insufficient_sessions")
        c.close()

    def test_private_persistence(self):
        import tempfile
        from pathlib import Path
        from ghazi_global_discovery.v6 import connect, ingest, summary
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "archive.sqlite"
            c = connect(path)
            ingest(c, self.session(), "synthetic fixture")
            c.close()
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            c = connect(path)
            self.assertEqual(summary(c)["minute_bars"], 90)
            c.close()


class V7Tests(unittest.TestCase):
    def groups(self, count=15):
        import datetime
        base = datetime.datetime(2025, 7, 1, 13, 30, tzinfo=datetime.timezone.utc)
        out = []
        for day in range(count):
            bars = []
            for i in range(30):
                t = base + datetime.timedelta(days=day, minutes=5*i)
                o = 100 + i/10
                bars.append((t, o, o+1, o-1, o+0.05, 20))
            out.append((bars[0][0].date().isoformat(), "stock", bars))
        return out

    def test_rolling_no_overlap(self):
        from ghazi_global_discovery.v7 import tournament
        r = tournament(self.groups(), 5, cost=0)
        seen = set()
        for fold in r["folds"]:
            self.assertLess(max(fold["training_days"]), min(fold["test_days"]))
            self.assertFalse(seen.intersection(fold["test_days"]))
            seen.update(fold["test_days"])
        self.assertEqual(len(seen), 10)
        self.assertFalse(r["promotion_allowed"])

    def test_future_does_not_change_signal(self):
        from ghazi_global_discovery.v7 import opportunities
        groups = self.groups(1)
        a = opportunities(groups, 5)
        day, _, bars = groups[0]
        t,o,h,l,c,v = bars[4]
        bars[4] = (t,o,h,l,c+0.1,v)
        b = opportunities(groups, 5)
        self.assertEqual(a[day][0][0], b[day][0][0])
        self.assertNotEqual(a[day][0][1], b[day][0][1])

    def test_gap_no_fabrication(self):
        from ghazi_global_discovery.v7 import opportunities
        groups = self.groups(1)
        day, _, bars = groups[0]
        self.assertEqual(len(opportunities(groups, 5)[day]), 26)
        bars.pop(10)
        self.assertEqual(len(opportunities(groups, 5)[day]), 21)

    def test_flat_when_training_negative(self):
        from ghazi_global_discovery.v7 import tournament
        r = tournament(self.groups(), 5, cost=1000)
        self.assertTrue(all(f["selected_rule"] == "flat" for f in r["folds"]))
        self.assertEqual(r["selected_policy"]["active"], 0)
        self.assertIsNone(r["selected_policy"]["directional_accuracy"])

    def test_cost_applied_once(self):
        from ghazi_global_discovery.v7 import stats
        result = stats([(1, 20), (0, 20), (-1, -20)], 10)
        self.assertAlmostEqual(result["net_proxy_bps_per_opportunity"], 20/3)
        self.assertEqual(result["directional_accuracy"], 1)

    def test_cost_sensitivity_same_predictions(self):
        from ghazi_global_discovery.v7 import tournament
        result = tournament(self.groups(), 5, cost=0)
        counts = {r["active"] for r in result["cost_sensitivity_same_predictions"].values()}
        self.assertEqual(len(counts), 1)

    def test_insufficient_and_options_refusal(self):
        from ghazi_global_discovery.v7 import tournament, opportunities
        self.assertEqual(tournament(self.groups(5), 5)["status"], "insufficient_sessions")
        day, _, bars = self.groups(1)[0]
        with self.assertRaises(ValueError):
            opportunities([(day, "option", bars)], 5)


class TechnologyLabTests(unittest.TestCase):
    def test_fixed_endpoints_and_package_scope(self):
        from ghazi_global_discovery.v8 import request
        import urllib.parse
        self.assertEqual(urllib.parse.urlsplit(request("arxiv", "options pricing").full_url).hostname, "export.arxiv.org")
        self.assertEqual(request("pypi", "scipy").full_url, "https://pypi.org/pypi/scipy/json")
        self.assertEqual(request("osv", "scipy", "1.17.0").get_method(), "POST")
        for name in ("../x", "https://evil.example", "a/b"):
            with self.assertRaises(ValueError):
                request("pypi", name)
        with self.assertRaises(ValueError):
            request("osv", "scipy")

    def test_metadata_not_approval(self):
        from ghazi_global_discovery.v8 import discover
        r = discover("semantic-scholar", "options", transport=lambda req: b'{"data":[{"title":"Options","paperId":"id"}]}')
        self.assertEqual(r["status"], "ok_metadata")
        self.assertEqual(r["records"][0]["license"], "unknown")
        self.assertFalse(r["promotion_allowed"])

    def test_xml_rejection_and_size(self):
        from ghazi_global_discovery.v8 import parse, LIMIT
        for raw in (b'<!DOCTYPE x [<!ENTITY a "x">]><x/>', b'x'*(LIMIT+1), b'\xff'):
            with self.assertRaises(ValueError):
                parse("arxiv", raw)

    def test_atom_parsing(self):
        from ghazi_global_discovery.v8 import parse
        r = parse("arxiv", b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title> A paper </title><id>123</id></entry></feed>')
        self.assertEqual(r, [{"title":"A paper","id":"123","license":"unknown"}])

    def test_osv_errors_fail_closed(self):
        from ghazi_global_discovery.v8 import discover
        for raw in (b'{"error":"denied"}', b'{"vulns":[],"next_page_token":"x"}', b'{"vulns":[{}]}'):
            r = discover("osv","numpy","2.3.5",transport=lambda req: raw)
            self.assertEqual(r["status"],"unavailable_or_invalid")
        r = discover("osv","numpy","2.3.5",transport=lambda req: b'{}')
        self.assertTrue(r["no_findings_is_not_security_clearance"])
        self.assertFalse(r["security_verified"])

    def test_holdout_feature_no_future_leakage(self):
        from ghazi_global_discovery.v8 import feature_rows, synthetic_groups
        groups = synthetic_groups()
        day, _, bars = groups[0]
        a = feature_rows(groups,5)[day][0]
        t,o,h,l,c,v = bars[3]
        bars[3] = (t,o,max(h,o+1),min(l,o-1),o+1 if a[1] == 0 else o-1,v)
        b = feature_rows(groups,5)[day][0]
        self.assertEqual(a[0],b[0])
        self.assertNotEqual(a[1],b[1])

    def test_gap_and_option_refusal(self):
        from ghazi_global_discovery.v8 import feature_rows, synthetic_groups
        day, _, bars = synthetic_groups()[0]
        self.assertEqual(len(feature_rows([(day,"stock",bars)],5)[day]),27)
        bars.pop(10)
        self.assertEqual(len(feature_rows([(day,"stock",bars)],5)[day]),23)
        with self.assertRaises(ValueError):
            feature_rows([(day,"option",bars)],5)

    def test_black_scholes_reference(self):
        import math
        from ghazi_global_discovery.v8 import black_scholes
        self.assertAlmostEqual(black_scholes(lambda x: .5*math.erfc(-x/math.sqrt(2)),100,100,1,.05,.2),10.450583572,places=8)

    def test_saved_snapshot_is_not_promotion(self):
        from ghazi_global_discovery.v8 import SNAPSHOT
        import json
        r = json.loads(SNAPSHOT.read_text())
        self.assertFalse(r["promotion_allowed"])
        self.assertFalse(r["historical_pilot"]["benchmark"]["profitability_validated"])
        self.assertEqual(r["historical_pilot"]["bars"],1170)
        self.assertGreater(r["historical_pilot"]["benchmark"]["brier_model"],
                           r["historical_pilot"]["benchmark"]["brier_train_prior"])

    def test_pypi_release_scope_and_malformed_version(self):
        from ghazi_global_discovery.v8 import request
        self.assertEqual(request("pypi", "numpy", "2.4.4").full_url,
                         "https://pypi.org/pypi/numpy/2.4.4/json")
        for v in ("../2", "2/3", "2?x=3", ""):
            with self.assertRaises(ValueError):
                request("pypi", "numpy", v)

    def test_rate_limit_one_request_and_retry_after(self):
        import urllib.error
        from ghazi_global_discovery.v8 import discover
        calls = []
        def blocked(req):
            calls.append(req.full_url)
            raise urllib.error.HTTPError(req.full_url, 429, "limit", {"Retry-After": "60"}, None)
        r = discover("semantic-scholar", "option pricing", transport=blocked)
        self.assertEqual(len(calls), 1)
        self.assertEqual(r["retry_after_seconds"], 60)
        self.assertFalse(r["automatic_retry"])
        self.assertFalse(r["promotion_allowed"])

    def test_bounded_failure_diagnostics(self):
        from ghazi_global_discovery.v8 import discover, ResponseTooLarge
        for err, reason in ((OSError(), "transport_error"),
                            (ResponseTooLarge(), "response_too_large"),
                            (ValueError(), "invalid_payload")):
            def fail(req):
                raise err
            r = discover("pypi", "numpy", "2.4.4", transport=fail)
            self.assertEqual(r["reason"], reason)
            self.assertFalse(r["security_verified"])


class AdoptionLabTests(unittest.TestCase):
    def test_scoped_sources_and_no_redirect_input(self):
        from ghazi_global_discovery.v9 import request
        from urllib.parse import urlsplit,parse_qs
        r=urlsplit(request("datacite","option pricing").full_url)
        self.assertEqual(r.hostname,"api.datacite.org")
        self.assertEqual(parse_qs(r.query)["page[size]"],["5"])
        self.assertEqual(urlsplit(request("ecosystems","NumPy").full_url).hostname,"packages.ecosyste.ms")
        for source,q in (("datacite","https://evil.example"),("ecosystems","../bad")):
            with self.assertRaises(ValueError):
                request(source,q)

    def test_metadata_no_adoption(self):
        from ghazi_global_discovery.v9 import lookup
        r=lookup("datacite","option pricing",transport=lambda req:b'{"data":[{"attributes":{"doi":"10.1234/example","titles":[{"title":"Research"}]}}]}')
        self.assertEqual(r["records"][0]["license"],"unknown")
        self.assertFalse(r["promotion_allowed"])
        self.assertFalse(r["rights_verified"])

    def test_ecosystems_exact_identity(self):
        from ghazi_global_discovery.v9 import lookup
        r=lookup("ecosystems","numpy",transport=lambda req:b'[{"name":"numpy","ecosystem":"cargo"},{"name":"numpy","ecosystem":"pypi"},{"name":"other","ecosystem":"pypi"}]')
        self.assertEqual(len(r["records"]),1)
        self.assertFalse(r["records"][0]["independent_security_clearance"])

    def test_package_advisories_block(self):
        from ghazi_global_discovery.v9 import audit_package
        def fixture(req):
            if "pypi.org" in req.full_url:
                return b'{"info":{"name":"numpy","version":"2.4.4"}}'
            if "osv.dev" in req.full_url:
                return b'{"vulns":[{"id":"TEST-1"}]}'
            return b'[]'
        r=audit_package("numpy","2.4.4",transport=fixture)
        self.assertTrue(r["identity_metadata_match"])
        self.assertEqual(r["disposition"],"reported_advisories_require_review")
        self.assertFalse(r["promotion_allowed"])
        self.assertTrue(r["no_auto_install"])

    def test_package_mismatch_block(self):
        from ghazi_global_discovery.v9 import audit_package
        def fixture(req):
            if "pypi.org" in req.full_url:
                return b'{"info":{"name":"numpy","version":"1.0"}}'
            if "osv.dev" in req.full_url:
                return b'{}'
            return b'[]'
        r=audit_package("numpy","2.4.4",transport=fixture)
        self.assertEqual(r["disposition"],"identity_unverified")

    def test_stdlib_fit_chronological_and_brier(self):
        from ghazi_global_discovery.v9 import baseline
        from ghazi_global_discovery.v8 import synthetic_groups
        r=baseline(synthetic_groups(),5)
        self.assertGreater(r["holdout_observations"],0)
        self.assertTrue(0<=r["brier_model"]<=1)
        seen=set()
        for f in r["folds"]:
            self.assertLess(max(f["train_days"]),min(f["test_days"]))
            self.assertFalse(seen.intersection(f["test_days"]))
            seen.update(f["test_days"])
        self.assertFalse(r["promotion_allowed"])

    def test_vol_roundtrip_and_invalid_inputs(self):
        from ghazi_global_discovery.v9 import price,implied_vol
        self.assertAlmostEqual(implied_vol(100,105,.25,.04,price(100,105,.25,.04,.3)),.3,places=8)
        for target in (-1,1000,float("nan")):
            with self.assertRaises(ValueError):
                implied_vol(100,105,.25,.04,target)

    def test_missing_package_is_not_compatibility(self):
        from ghazi_global_discovery.v9 import wheel_evidence
        from unittest.mock import patch
        import importlib.metadata
        with patch("ghazi_global_discovery.v9.md.distribution",side_effect=importlib.metadata.PackageNotFoundError):
            self.assertEqual(wheel_evidence("numpy"),{"status":"not_installed"})

    def test_rate_limit_never_retries(self):
        from ghazi_global_discovery.v9 import lookup
        import urllib.error
        seen=[]
        def transport(req):
            seen.append(req)
            raise urllib.error.HTTPError(req.full_url,429,"limited",{},None)
        r=lookup("ecosystems","numpy",transport=transport)
        self.assertEqual(len(seen),1)
        self.assertFalse(r["automatic_retry"])

    def test_snapshot_research_only_and_historical_failure(self):
        from ghazi_global_discovery.v9 import SNAPSHOT
        import json
        r=json.loads(SNAPSHOT.read_text())
        self.assertFalse(r["promotion_allowed"])
        self.assertEqual(r["market_pilot"]["bars"],1170)
        for key in ("stdlib","sklearn"):
            p=r["market_pilot"][key]
            self.assertEqual(p["holdout_observations"],750)
            self.assertGreater(p["brier_model"],p["brier_train_prior"])
            self.assertFalse(p["empirically_validated"])
