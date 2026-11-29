import importlib.util, json, re, tempfile, unittest
from pathlib import Path
from bs4 import BeautifulSoup

spec=importlib.util.spec_from_file_location("updater",Path(__file__).with_name("update-catalog.py"))
u=importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)

class CatalogueTests(unittest.TestCase):
    def test_variants(self):
        self.assertEqual(u.number("A Hihetetlen Pókember 90B"),"90")
        self.assertEqual(u.number("A Hihetetlen Pókember különszám: 2026/3"),"2026/3")
        self.assertIsNone(u.number("Peter Parker Pókember 90"))
    def test_sources(self):
        for host in ("pokember.hu","pokember.cdn.shoprenter.hu"):
            html=f'<div class="product"><h3>A Hihetetlen Pókember 90B</h3><img data-src="https://{host}/cover.jpg"><img src="https://evil.example/cover.jpg"></div>'
            matches=list(u.extract(BeautifulSoup(html,"html.parser"),u.SHOP))
            self.assertEqual(matches[0][0],"90")
            self.assertEqual(matches[0][2],[f"https://{host}/cover.jpg"])
    def test_preservation(self):
        row=dict(id="kingpin-ahp-90",status="Owned",price=1290,arc="Original",covers=["old"],notes="keep")
        rows=[row]
        u.merge(rows,[("90","Title",["new"],u.SHOP),("91","New",["another"],u.SHOP)])
        self.assertEqual(row["status"],"Owned")
        self.assertEqual(row["price"],1290)
        self.assertEqual(row["arc"],"Original")
        self.assertEqual(row["notes"],"keep")
        self.assertEqual(row["covers"],["old","new"])
        self.assertEqual(rows[1]["status"],"Missing")
        u.merge(rows,[("90","Title",["new"],u.SHOP)])
        self.assertEqual(len(rows),2)
        self.assertEqual(row["covers"],["old","new"])
    def test_empty(self):
        rows=[{"id":"keep","price":100}]
        self.assertEqual(u.merge(rows,[]),[{"id":"keep","price":100}])

    def test_cover_dedupe_and_cap(self):
        urls=["a.jpg?v=1","a.jpg?v=2","b.jpg"]+[f"c{i}.jpg" for i in range(20)]
        out=u.dedupe_covers(urls)
        self.assertEqual(out[:2],["a.jpg?v=1","b.jpg"])
        self.assertEqual(len(out),u.MAX_COVERS)
        rows=[dict(id="kingpin-ahp-5",covers=["old.jpg"])]
        u.merge(rows,[("5","T",["old.jpg?x=1","new.jpg"],u.SHOP)])
        self.assertEqual(rows[0]["covers"],["old.jpg","new.jpg"])

    def test_prune_dead(self):
        good="https://pokember.hu/images/good.jpg"; gone="https://pokember.hu/images/gone.jpg"; flaky="https://pokember.hu/images/flaky.jpg"; ok2="https://pokember.hu/images/ok2.jpg"
        class Resp:
            def __init__(self,c): self.status_code=c
        class Session:
            def head(self,url,**kw):
                if url==flaky: raise u.requests.ConnectionError("boom")
                return Resp(404 if url==gone else 200)
        rows=[dict(id="a",covers=[good,gone]),dict(id="b",covers=[flaky,ok2]),dict(id="c")]
        self.assertEqual(u.prune_dead(rows,Session()),1)
        self.assertEqual(rows[0]["covers"],[good])
        self.assertEqual(rows[1]["covers"],[flaky,ok2])   # network errors never delete
        self.assertNotIn("covers",rows[2])

    def test_prune_aborts_when_most_covers_dead(self):
        class Resp: status_code=404
        class Session:
            def head(self,url,**kw): return Resp()
        urls=[f"https://pokember.hu/{i}.jpg" for i in range(4)]
        rows=[dict(id="a",covers=list(urls))]
        self.assertEqual(u.prune_dead(rows,Session()),0)
        self.assertEqual(rows[0]["covers"],urls)

    def test_embed_inline_roundtrip(self):
        rows=[dict(id="kingpin-ahp-1",title="T",number="1",covers=["x"],source="s",originalPrice=1290)]
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"index.html"
            f.write_text('a;const catalog=/*CATALOG-START*/[]/*CATALOG-END*/;b',encoding="utf-8")
            self.assertTrue(u.embed_inline(rows,str(f)))
            self.assertFalse(u.embed_inline(rows,str(f)))      # idempotent
            body=re.search(r"/\*CATALOG-START\*/(.*)/\*CATALOG-END\*/",f.read_text(encoding="utf-8")).group(1)
            self.assertEqual(json.loads(body),[dict(id="kingpin-ahp-1",title="T",number="1",originalPrice=1290)])
            f.write_text("no markers",encoding="utf-8")
            with self.assertRaises(ValueError): u.embed_inline(rows,str(f))

class RepositoryTests(unittest.TestCase):
    here=Path(__file__).parent
    rows=json.loads((here/"kingpin-catalog.json").read_text(encoding="utf-8"))

    def test_inline_catalogue_matches_json(self):
        html=(self.here/"index.html").read_text(encoding="utf-8")
        body=re.search(r"/\*CATALOG-START\*/(.*?)/\*CATALOG-END\*/",html,re.S).group(1)
        self.assertEqual(json.loads(body),u.inline_rows(self.rows),"run update-catalog.py to resync index.html")

    def test_ids(self):
        ids=[r["id"] for r in self.rows]
        self.assertEqual(len(ids),len(set(ids)))
        for i in ids:
            self.assertRegex(i,r"^kingpin-ahp-(\d{1,3}|\d{4}(/\d+)?)$")

    def test_cover_bundle(self):
        text=(self.here/"covers.js").read_text(encoding="utf-8")
        self.assertLess(len(text),50_000)
        self.assertNotIn("base64",text)
        bundle=json.loads(re.fullmatch(r"window\.RELIC_COVERS=(\{.*\});\s*",text,re.S).group(1))
        ids={r["id"] for r in self.rows}
        self.assertLessEqual(set(bundle),ids)
        for key,paths in bundle.items():
            for path in paths:
                self.assertTrue((self.here/path).is_file(),path)

    def test_versions_agree(self):
        readme=re.search(r"# WebVault . v([\d.]+)",(self.here/"README.md").read_text(encoding="utf-8")).group(1)
        html=re.search(r"WEBVAULT v([\d.]+)",(self.here/"index.html").read_text(encoding="utf-8")).group(1)
        sw=re.search(r"CACHE = 'webvault-v([\d.]+)'",(self.here/"sw.js").read_text(encoding="utf-8")).group(1)
        self.assertEqual({readme,html,sw},{readme})

    def test_manifest_icons_exist(self):
        for icon in json.loads((self.here/"manifest.json").read_text(encoding="utf-8"))["icons"]:
            self.assertTrue((self.here/icon["src"]).is_file(),icon["src"])

if __name__=="__main__":
    unittest.main()
