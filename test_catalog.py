import importlib.util
import unittest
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

if __name__=="__main__":
    unittest.main()
