import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError

from ghazi_global_discovery import v8, v10, v10_research as lab
from ghazi_global_discovery.v10_compare import compare


class Safety(unittest.TestCase):
    def test_retry_after_blocks_host(self):
        calls = []
        def throttle(req):
            calls.append(req.full_url)
            raise HTTPError(req.full_url,429,"slow",{"Retry-After":"7200"},None)
        gate = v10.Gate(transport=throttle)
        for term in ("imbalance","other"):
            self.assertEqual(gate.get(v8.request("semantic-scholar",term),json.loads)["http"],429)
        self.assertEqual(len(calls),1)
        self.assertEqual(v10.retry_after("Thu, 01 Jan 1970 02:00:00 GMT",0),7200)

    def test_codeberg_cached(self):
        calls = []
        def fake(req):
            calls.append(req.full_url)
            return b'{"data":[{"name":"example","token":"redacted"}]}'
        read = v10.codeberg_transport(v10.Gate(transport=fake))
        for i in range(2):
            self.assertEqual(read("https://codeberg.org/api/v1/repos/search?q=test"),
                             {"data":[{"name":"example"}]})
        self.assertEqual(len(calls),1)

    def test_registry(self):
        root = Path(v10.__file__).parent
        sources = json.loads((root/"v10_sources.json").read_text())["sources"]
        self.assertEqual(len({s["name"] for s in sources}),55)
        candidates = json.loads((root/"v10_candidates.json").read_text())["candidates"]
        self.assertEqual(len(candidates),17)
        self.assertTrue(all(c["decision"] in ("hold","reject") for c in candidates))
        self.assertEqual(len(set(v10.PACKAGES)),17)

    def test_schema_drift(self):
        res = v10.probe(v10.Gate(transport=lambda r:b"{}"),[])
        self.assertEqual(res["gitcode"]["status"],"configuration_required")
        self.assertEqual(res["sourcehut"]["status"],"configuration_required")
        self.assertEqual(res["datacite"]["status"],"schema_or_size")
        self.assertEqual(res["ecosystems"]["status"],"schema_or_size")

    def test_denied(self):
        with self.assertRaises(ValueError):
            lab.run({"private_research_allowed":False})

    def test_comparison(self):
        csv = "t,c\n1798554600000,10\n"
        row = {"timestamp":"2026-12-29T14:30:00Z","close":9,"symbol":"A"}
        res = compare("A","2026-12-29",csv,[row])
        self.assertEqual(res["over_one_bp"],1)
        self.assertFalse(res["independent_verified"])
        with self.assertRaises(ValueError):
            compare("A","2026-12-29",csv,[row,row])

    def test_temporal_order(self):
        for train,cal,test in lab.folds(list(range(61))):
            self.assertLess(max(train),min(cal))
            self.assertEqual(max(cal)+2,min(test))

    def test_future_does_not_change_features(self):
        rows = [(1,1,1,1,20,1)]*78
        panel = {"A":{"day":rows}}
        before = lab.examples(panel,"A")["day"][0]
        rows[16] = (2,2,2,2,20,2)
        after = lab.examples(panel,"A")["day"][0]
        self.assertEqual(before[0],after[0])
        self.assertNotEqual(before[1],after[1])

    def test_clean(self):
        stamp = datetime(2026,10,20,13,30,tzinfo=timezone.utc)
        rows = [dict(timestamp=(stamp+timedelta(minutes=5*i)).isoformat(), symbol="A",
                     open=1,close=1,low=1,high=2,volume=5,vwap=1) for i in range(78)]
        def clean(batch):
            return lab.clean("A",batch,{"2026-10-20"},stamp+timedelta(hours=7))[0]
        self.assertTrue(clean(rows+[rows[0]]))
        self.assertFalse(clean(rows+[dict(rows[0],close=2)]))
        self.assertFalse(clean(rows[1:]))
        with self.assertRaises(ValueError):
            clean([dict(rows[0],symbol="B")])
