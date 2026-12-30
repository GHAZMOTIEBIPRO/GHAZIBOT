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
