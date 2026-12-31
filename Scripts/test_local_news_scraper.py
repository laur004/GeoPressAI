"""Teste offline pentru LocalNewsScraper: un server HTTP local servește pagini-fixture.

Rulare (din folderul Scripts):
    python -m unittest test_local_news_scraper -v
"""
import csv
import tempfile
import threading
import unittest
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import LocalNewsScraper as L  # noqa: E402

FILLER = (" Echipajele de intervenție au acționat cu mai multe autospeciale, iar localnicii au fost "
          "îndemnați să evite zona până la lichidarea completă a focului și la răcirea terenului.")


def page(title, body, pub, extra=""):
    return f"""<html><head><meta charset="utf-8"><title>{title}</title>
<meta property="article:published_time" content="{pub}T19:25:00+03:00">
<meta property="og:image" content="https://exemplu.ro/img.jpg">{extra}</head>
<body><header>Meniu Acasă Contact</header><article><h1>{title}</h1><p>{body}</p><p>{FILLER}</p></article>
<footer>© Ziar local</footer></body></html>"""


ARTICLES = {
    # păstrat: incendiu de vegetație, în interval
    "/2026/09/10/incendiu-de-vegetatie-uscata-in-localitatea-greci": page(
        "Incendiu de vegetație uscată în localitatea Greci",
        "Pompierii au intervenit pentru stingerea unui incendiu de vegetație uscată în Greci, "
        "județul Tulcea. Focul s-a extins la fondul forestier din apropiere.", "2026-09-10"),
    # respins de filtrul de text: incendiu, dar nu de vegetație
    "/2026/09/11/incendiu-la-un-bloc-din-orasul-x": page(
        "Incendiu la un bloc din orașul X",
        "Un incendiu a izbucnit la un apartament de la etajul doi al unui bloc, iar locatarii au fost evacuați.",
        "2026-09-11"),
    # respins de filtrul de URL: nu e despre incendii
    "/2026/09/12/consiliul-local-a-aprobat-bugetul": page(
        "Consiliul local a aprobat bugetul", "Consilierii au votat bugetul pentru anul viitor." , "2026-09-12"),
    # în afara intervalului (publicat în 2023), deși slug-ul trece
    "/2023/05/01/incendiu-de-vegetatie-in-padure": page(
        "Incendiu de vegetație în pădure", "Un incendiu de vegetație a cuprins un hectar de pădure.", "2023-05-01"),
    # păstrat: slug cu diacritice scoase, miriște, fără dată în URL (data vine din meta)
    "/stiri/foc-pe-miriste-langa-satul-y": page(
        "Foc pe miriște lângă satul Y",
        "Un foc pe miriște a mistuit zece hectare de teren agricol lângă satul Y, comuna Z.", "2026-09-13"),
}


def sitemap_index(base):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<sitemap><loc>{base}/sitemap-2023-05.xml</loc><lastmod>2023-05-31</lastmod></sitemap>
<sitemap><loc>{base}/sitemap-2026-09.xml</loc><lastmod>2026-09-30</lastmod></sitemap>
</sitemapindex>"""


def urlset(base, paths):
    items = "".join(f"<url><loc>{base}{p}</loc><lastmod>2026-09-14</lastmod></url>" for p in paths)
    return f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>'


class Handler(BaseHTTPRequestHandler):
    hits: list = []
    base = ""

    def log_message(self, *a):  # liniște în teste
        pass

    def _send(self, body, ctype="text/html", status=200):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        # intenționat FĂRĂ charset: verifică faptul că diacriticele rămân corecte
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        Handler.hits.append(self.path)
        p = self.path.split("?")[0]
        base = Handler.base
        if p == "/robots.txt":
            return self._send("User-agent: *\nDisallow: /privat/\nSitemap: %s/sitemap.xml\n" % base, "text/plain")
        if p == "/sitemap.xml":
            return self._send(sitemap_index(base), "application/xml")
        if p == "/sitemap-2026-09.xml":
            return self._send(urlset(base, list(ARTICLES) + ["/privat/incendiu-secret"]), "application/xml")
        if p == "/sitemap-2023-05.xml":
            return self._send(urlset(base, ["/2023/05/01/incendiu-de-vegetatie-in-padure"]), "application/xml")
        if p == "/feed/":
            items = "".join(
                f"<item><title>t</title><link>{base}{k}</link><pubDate>Thu, 10 Sep 2026 19:25:00 +0300</pubDate></item>"
                for k in list(ARTICLES)[:2])
            return self._send(f'<?xml version="1.0"?><rss version="2.0"><channel>{items}</channel></rss>',
                              "application/rss+xml")
        if p.startswith("/cauta"):
            n = int(self.path.split("paged=")[-1]) if "paged=" in self.path else 1
            if n > 1:
                return self._send("<html><body>nimic</body></html>")
            links = "".join(f'<a href="{k}">x</a>' for k in ARTICLES) + '<a href="/despre-noi">Despre</a>'
            return self._send(f"<html><body>{links}</body></html>")
        if p == "/privat/incendiu-secret":
            return self._send(page("Secret", "Incendiu de vegetație secret.", "2026-09-10"))
        if p in ARTICLES:
            return self._send(ARTICLES[p])
        self._send("nu există", status=404)


class ScraperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        Handler.base = cls.base
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        Handler.hits = []
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = L.Config(delay=0.0, output_dir=Path(self.tmp.name))
        self.fetcher = L.Fetcher(delay=0.0)

    def tearDown(self):
        self.tmp.cleanup()

    def rows(self, src_id):
        with (Path(self.tmp.name) / f"{src_id}_incendii.csv").open(encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    # ---------------------------------------------------------------- unități
    def test_strip_diacritics_and_date(self):
        self.assertEqual(L.strip_diacritics("Pădure Mirişte ȘțĂ"), "padure miriste sta")
        self.assertEqual(L.ro_date(date(2026, 9, 10)), "10 septembrie 2026")
        self.assertEqual(L.date_from_url("https://x.ro/2026/09/10/a/"), date(2026, 9, 10))
        self.assertIsNone(L.date_from_url("https://x.ro/stiri/a"))

    def test_canonical_url(self):
        a = L.canonical_url("https://X.ro/a/b/?utm_source=fb&id=3#frag")
        b = L.canonical_url("https://x.ro/a/b?id=3")
        self.assertEqual(a, b)

    def test_url_filter_avoids_false_positives(self):
        f = L.DEFAULT_FILTERS
        yes = lambda p: L.url_passes(L.Candidate("https://x.ro" + p), f)
        self.assertTrue(yes("/2026/09/10/incendiu-la-greci"))
        self.assertTrue(yes("/foc-pe-miriste"))
        self.assertFalse(yes("/primarul-din-focsani-a-anuntat"))   # focsani != foc
        self.assertFalse(yes("/muzeul-ardealului-redeschis"))      # ardeal != arde

    def test_text_filter(self):
        f = L.DEFAULT_FILTERS
        self.assertTrue(L.text_passes("Incendiu de vegetație uscată la Greci", f))
        self.assertTrue(L.text_passes("Foc pe MIRIȘTE lângă sat", f))
        self.assertFalse(L.text_passes("Incendiu la un bloc de locuințe", f))
        self.assertFalse(L.text_passes("Vegetația de pe munte e bogată", f))

    def test_sitemap_period_heuristic(self):
        self.assertEqual(L._sitemap_period("https://x.ro/post-sitemap-2024-05.xml"), (2024, 5))
        self.assertIsNone(L._sitemap_period("https://x.ro/wp-sitemap-posts-post-2.xml"))

    # ---------------------------------------------------------------- integrare
    def test_full_run_sitemap(self):
        src = L.Source(id="t_sitemap", name="Test", judet="Tulcea", discovery="sitemap",
                       sitemap=self.base + "/sitemap.xml")
        stats = L.run_source(self.cfg, src, date(2025, 1, 1), date(2026, 12, 31), None, self.fetcher)
        rows = self.rows("t_sitemap")
        links = sorted(r["link"].replace(self.base, "") for r in rows)
        self.assertEqual(links, ["/2026/09/10/incendiu-de-vegetatie-uscata-in-localitatea-greci",
                                 "/stiri/foc-pe-miriste-langa-satul-y"])
        self.assertEqual(stats.kept, 2)
        # sitemap-ul din 2023 nu trebuie nici măcar descărcat (filtru pe perioadă)
        self.assertNotIn("/sitemap-2023-05.xml", Handler.hits)
        # robots.txt respectat: /privat/ nu a fost cerut
        self.assertNotIn("/privat/incendiu-secret", Handler.hits)
        # articolul care nu e despre incendii nu s-a descărcat (filtru URL)
        self.assertNotIn("/2026/09/12/consiliul-local-a-aprobat-bugetul", Handler.hits)
        self.assertEqual(stats.not_fire_vegetation, 1)    # blocul

        r0 = next(r for r in rows if "greci" in r["link"])
        self.assertEqual(list(r0.keys()), L.OUTPUT_COLUMNS)
        self.assertEqual(r0["data_publicare"], "10 septembrie 2026")
        self.assertEqual(r0["data_publicare_iso"], "2026-09-10")
        self.assertEqual(r0["judet_sursa"], "Tulcea")
        self.assertIn("vegetație uscată", r0["continut"])       # diacritice corecte fără charset în header
        self.assertEqual(r0["thumbnail"], "https://exemplu.ro/img.jpg")
        self.assertFalse(r0["continut"].startswith("Incendiu de vegetație uscată în localitatea Greci\n"))

    def test_resume_does_not_duplicate(self):
        src = L.Source(id="t_resume", name="Test", discovery="sitemap", sitemap=self.base + "/sitemap.xml")
        L.run_source(self.cfg, src, date(2025, 1, 1), date(2026, 12, 31), None, self.fetcher)
        Handler.hits = []
        stats = L.run_source(self.cfg, src, date(2025, 1, 1), date(2026, 12, 31), None, self.fetcher)
        self.assertEqual(len(self.rows("t_resume")), 2)
        self.assertEqual(stats.already_seen, 3)     # 2 păstrate + 1 respins (blocul), memorat în visited.tsv
        self.assertEqual(stats.fetched, 0)
        self.assertFalse(any(h.startswith("/2026") or h.startswith("/stiri") for h in Handler.hits))

    def test_ignore_visited_reevaluates_rejected(self):
        src = L.Source(id="t_iv", name="Test", discovery="sitemap", sitemap=self.base + "/sitemap.xml")
        L.run_source(self.cfg, src, date(2025, 1, 1), date(2026, 12, 31), None, self.fetcher)
        Handler.hits = []
        stats = L.run_source(self.cfg, src, date(2025, 1, 1), date(2026, 12, 31), None, self.fetcher,
                             ignore_visited=True)
        self.assertTrue(any("incendiu-la-un-bloc" in h for h in Handler.hits))   # respinsul e reevaluat
        self.assertEqual(stats.not_fire_vegetation, 1)

    def test_rss_and_listing(self):
        rss = L.Source(id="t_rss", name="Test", discovery="rss", rss=self.base + "/feed/")
        s = L.run_source(self.cfg, rss, date(2026, 1, 1), date(2026, 12, 31), None, self.fetcher)
        self.assertEqual(s.kept, 1)   # primul item e păstrat; al doilea e incendiu la bloc, respins de text
        lst = L.Source(id="t_list", name="Test", discovery="listing",
                       listing_url=self.base + "/cauta?q=incendiu&paged={page}", listing_pages=3)
        s2 = L.run_source(self.cfg, lst, date(2026, 1, 1), date(2026, 12, 31), None, self.fetcher)
        self.assertEqual(s2.kept, 2)
        self.assertEqual(len(self.rows("t_list")), 2)

    def test_limit(self):
        src = L.Source(id="t_limit", name="Test", discovery="sitemap", sitemap=self.base + "/sitemap.xml")
        s = L.run_source(self.cfg, src, date(2025, 1, 1), date(2026, 12, 31), 1, self.fetcher)
        self.assertEqual(s.fetched, 1)

    def test_probe_finds_sitemap(self):
        found = L.probe(self.base, delay=0.0)
        kinds = [k for k, _ in found["working"]]
        self.assertIn("sitemap", kinds)
        self.assertIn("rss", kinds)

    def test_output_is_compatible_with_pandas_pipeline(self):
        import pandas as pd
        src = L.Source(id="t_pd", name="Test", discovery="sitemap", sitemap=self.base + "/sitemap.xml")
        L.run_source(self.cfg, src, date(2025, 1, 1), date(2026, 12, 31), None, self.fetcher)
        df = pd.read_csv(Path(self.tmp.name) / "t_pd_incendii.csv")
        for col in ["data_publicare", "titlu", "descriere", "link", "thumbnail", "full_description", "continut"]:
            self.assertIn(col, df.columns)       # coloanele așteptate de LLMInference.py
        self.assertNotIn("﻿data_publicare", df.columns)

    def test_project_config(self):
        root = Path(L.__file__).resolve().parent.parent
        cfg = L.load_config(root / "surse_articole.yaml")
        ids = [s.id for s in cfg.sources]
        self.assertEqual(len(ids), len(set(ids)))            # o sursă dublată ar rula de două ori la --all
        self.assertEqual(cfg.output_dir, root / "articole_colectate")
        for s in cfg.sources:
            self.assertTrue(getattr(s, {"listing": "listing_url"}.get(s.discovery, s.discovery)), s.id)


if __name__ == "__main__":
    unittest.main()
