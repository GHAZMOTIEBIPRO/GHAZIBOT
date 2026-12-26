"""Synthetic regression fixtures; no actual SEC or broker requests."""
import unittest
from datetime import date
from unittest.mock import patch
from urllib.error import HTTPError

from . import sec_context as sec

AS_OF = date(2026, 12, 24)


def row(symbol):
    return {"symbol": symbol, "price": 5.0, "preliminary_momentum_watch": True}


def mapping(*pairs):
    return {"fields": ["ticker", "cik"], "data": [list(x) for x in pairs]}


def submissions(cik, form="S-3", items="", older=None):
    return {"cik": cik, "filings": {"recent": {
        "form": [form], "filingDate": ["2026-12-01"], "items": [items],
        "accessionNumber": ["0000000001-26-000001"]}, "files": older or []}}


def facts(cik):
    return {"cik": cik, "facts": {"dei": {
        "EntityCommonStockSharesOutstanding": {"units": {"shares": [
            {"val": 8_000_000, "end": "2026-10-01", "filed": "2026-11-01"},
            {"val": 99_000_000, "end": "2026-12-24", "filed": "2026-12-25"}]}},
        "EntityPublicFloat": {"units": {"USD": [
            {"val": 9_000_000, "end": "2026-06-01", "filed": "2026-07-01"}]}}}}}


class TestSecContext(unittest.TestCase):
    def run_fixture(self, rows, payloads, user_agent="Test fixture contact@example.invalid"):
        calls=[]
        def get(url, agent):
            calls.append(url)
            self.assertEqual(agent,user_agent)
            v=payloads[url]
            if isinstance(v, Exception):
                raise v
            return v
        report=sec.attach(rows,AS_OF,get=get,sleep=lambda _:None,user_agent=user_agent)
        return report,calls

    def test_missing_identity_no_requests(self):
        rows=[row("AAA")]
        report,calls=self.run_fixture(rows,{},"")
        self.assertEqual(report["status"],"BLOCKED_NO_SEC_IDENTITY")
        self.assertEqual(calls,[])
        self.assertFalse(report["catalyst_verified"])

    def test_registration_and_actual_sale_distinct_supply_dated(self):
        rows=[row("AAA"),row("BBB")]
        status,calls=self.run_fixture(rows,{
            sec.MAP_URL:mapping(("AAA",1),("BBB",2)),
            sec.SUBMISSIONS.format(cik=1):submissions(1),
            sec.FACTS.format(cik=1):facts(1),
            sec.SUBMISSIONS.format(cik=2):submissions(2,"8-K","3.02"),
            sec.FACTS.format(cik=2):facts(2)})
        self.assertEqual(len(calls),5)
        self.assertEqual(status["submissions_verified"],2)
        self.assertEqual(rows[0]["sec_risk"]["dilution"],"CAPACITY_ONLY")
        self.assertEqual(rows[1]["sec_risk"]["dilution"],"ISSUANCE_REPORTED")
        self.assertEqual(rows[0]["sec_risk"]["shares_outstanding"]["shares"],8_000_000)
        self.assertEqual(rows[0]["supply_context"]["public_float"]["usd"],9_000_000)
        self.assertEqual(rows[0]["supply_context"]["float_shares"],"UNKNOWN")
        self.assertFalse(rows[0]["supply_context"]["opportunity_confirmed"])

    def test_ambiguous_and_wrong_cik_do_not_count(self):
        rows=[row("AAA"),row("BBB")]
        report,calls=self.run_fixture(rows,{
            sec.MAP_URL:mapping(("AAA",1),("AAA",2),("BBB",3)),
            sec.SUBMISSIONS.format(cik=3):submissions(4),
            sec.FACTS.format(cik=3):facts(4)})
        self.assertEqual(rows[0]["sec_context_status"],"NO_UNAMBIGUOUS_SEC_CIK")
        self.assertEqual(rows[1]["sec_risk"]["dilution"],"UNKNOWN")
        self.assertEqual(report["identity_matches"],1)
        self.assertEqual(report["submissions_verified"],0)
        self.assertEqual(report["facts_verified"],0)

    def test_truncated_lookback_and_malformed_facts_unknown(self):
        rows=[row("AAA")]
        status,_=self.run_fixture(rows,{
            sec.MAP_URL:mapping(("AAA",1)),
            sec.SUBMISSIONS.format(cik=1):submissions(1,"10-Q",older=[{"name":"older.json"}]),
            sec.FACTS.format(cik=1):{"cik":1,"facts":[]}})
        self.assertEqual(rows[0]["sec_risk"]["dilution"],"UNKNOWN")
        self.assertFalse(rows[0]["sec_filing_window_complete"])
        self.assertEqual(status["facts_verified"],0)
        self.assertEqual(rows[0]["sec_context_status"],"PARTIAL_CONTEXT")

    def test_403_stops_all_further_requests(self):
        rows=[row("AAA"),row("BBB")]
        report,calls=self.run_fixture(rows,{
            sec.MAP_URL:mapping(("AAA",1),("BBB",2)),
            sec.SUBMISSIONS.format(cik=1):HTTPError(sec.SUBMISSIONS,403,"",None,None)})
        self.assertEqual(len(calls),2)
        self.assertEqual(report["status"],"SEC_ACCESS_BLOCKED")
        self.assertEqual(rows[1]["sec_context_status"],"SEC_ACCESS_BLOCKED")

    def test_bound_and_exact_symbol(self):
        rows=[row("A"+str(i)) for i in range(10)]
        pairs=[(r["symbol"],i+1) for i,r in enumerate(rows)]
        payloads={sec.MAP_URL:mapping(*pairs)}
        for symbol,cik in pairs:
            payloads[sec.SUBMISSIONS.format(cik=cik)]=submissions(cik)
            payloads[sec.FACTS.format(cik=cik)]=facts(cik)
        report,calls=self.run_fixture(rows,payloads)
        self.assertEqual(report["submissions_verified"],8)
        self.assertEqual(len(calls),17)
        self.assertNotIn("sec_risk",rows[8])

    def test_bot_and_master_share_exact_parser(self):
        from .. import filing_context
        from options_radar import smallcap_risk, explosion_omega
        self.assertIs(smallcap_risk.classify,filing_context.classify)
        self.assertIs(explosion_omega.supply_profile,filing_context.supply_profile)
