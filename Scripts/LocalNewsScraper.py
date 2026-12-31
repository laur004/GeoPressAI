"""
LocalNewsScraper.py - scraper generic pentru presa locală / comunicate (incendii de vegetație).

Idee: NU scriem un scraper pentru fiecare site. Fiecare sursă este doar o intrare în
`surse_articole.yaml`. Scraper-ul face:

  1. descoperire de URL-uri  (sitemap.xml / RSS / pagini de listare)
  2. filtru ieftin pe URL/titlu (înainte să descarce articolul)
  3. descărcare politicoasă (robots.txt, pauze, User-Agent clar, retry)
  4. extragere text/dată/imagine cu trafilatura (fără selectori scriși de mână)
  5. filtru pe text (incendiu + vegetație) și pe interval de date
  6. scriere CSV compatibil cu LLMInference.py (aceleași coloane ca RadioRomaniaScrapper.py)

Utilizare:
    python LocalNewsScraper.py probe https://www.exemplu.ro
    python LocalNewsScraper.py years https://www.exemplu.ro        # cât de vechi e site-ul
    python LocalNewsScraper.py run --source ID --since 2025-01-01 --limit 200
    python LocalNewsScraper.py run --all --since 2025-01-01

Dependențe:  uv pip install trafilatura requests pyyaml lxml
"""
from __future__ import annotations

import argparse
import csv
import gzip
import logging
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional
from urllib import robotparser
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests
import trafilatura
import yaml
from lxml import etree, html as lxml_html

log = logging.getLogger("localnews")

DEFAULT_UA = "GeoPressAIResearchBot/0.1 (proiect academic; +https://github.com/laur004/GeoPressAI)"

# Aceleași prime 7 coloane ca RadioRomaniaScrapper.py (LLMInference.py citește data_publicare și continut),
# urmate de câmpuri noi, utile pentru deduplicare între surse.
OUTPUT_COLUMNS = [
    "data_publicare",
    "titlu",
    "descriere",
    "link",
    "thumbnail",
    "full_description",
    "continut",
    "data_publicare_iso",
    "sursa",
    "judet_sursa",
]

RO_MONTHS = [
    "ianuarie", "februarie", "martie", "aprilie", "mai", "iunie",
    "iulie", "august", "septembrie", "octombrie", "noiembrie", "decembrie",
]

DEFAULT_FILTERS = {
    # Filtru ieftin pe URL (slug) / titlu din sitemap, aplicat înainte de descărcare.
    # Token-ul din slug trebuie să ÎNCEAPĂ cu un "stem" (ex. incendi -> incendiu, incendii, incendiul)
    "url_stems": ["incendi", "pompier", "flacar", "vegetati", "miriste"],
    # ...sau să fie exact unul din acești tokeni scurți (evităm "focsani", "ardeal" etc.)
    "url_exact": ["foc", "focul", "focuri", "arde", "ars", "arsa", "arse"],
    # Filtru pe textul extras (normalizat, fără diacritice): trebuie să se potrivească A *și* B.
    "text_fire": [r"incendi", r"\bfoc(ul|uri|urile)?\b", r"flacar"],
    "text_vegetation": [
        r"vegetati", r"mirist", r"\biarba\b", r"ierbur", r"faneat", r"fanete", r"\bstuf",
        r"padur", r"fond forestier", r"fond cinegetic", r"teren(uri)? agricol",
        r"resturi vegetale", r"arbust", r"tufari", r"pasune", r"pajist", r"lizier", r"litiera",
    ],
}


# --------------------------------------------------------------------------- utilitare

def strip_diacritics(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def ro_date(d: date) -> str:
    return f"{d.day} {RO_MONTHS[d.month - 1]} {d.year}"


def canonical_url(url: str) -> str:
    """Normalizează URL-ul pentru deduplicare (fără fragment, fără parametri de tracking)."""
    p = urlparse(url.strip())
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
         if not (k.startswith("utm_") or k in {"fbclid", "gclid", "ref"})]
    path = p.path.rstrip("/") or "/"
    return urlunparse((p.scheme.lower(), p.netloc.lower(), path, "", urlencode(q), ""))


def parse_iso_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s.strip())
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def date_from_url(url: str) -> Optional[date]:
    """Multe site-uri au data în URL: /AAAA/LL/ZZ/ (WordPress, Agerpres) sau /ZZ/LL/AAAA/ (oradetulcea.ro)."""
    path = urlparse(url).path
    m = re.search(r"/(20\d{2})/(\d{1,2})/(\d{1,2})(?:/|$)", path)
    parts = None
    if m:
        parts = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    else:
        m = re.search(r"/(\d{1,2})/(\d{1,2})/(20\d{2})(?:/|$)", path)
        if m:
            parts = (int(m.group(3)), int(m.group(2)), int(m.group(1)))
    if not parts:
        return None
    try:
        return date(*parts)
    except ValueError:
        return None


def localname(el) -> str:
    if not isinstance(el.tag, str):
        return ""
    # tolerant: parserul în mod recover poate lăsa tag-uri gen "media:content"
    # (prefix nedeclarat), pe care etree.QName le respinge
    return el.tag.rsplit("}", 1)[-1].rsplit(":", 1)[-1]


# --------------------------------------------------------------------------- configurare

@dataclass
class Source:
    id: str
    name: str
    judet: Optional[str] = None
    discovery: str = "sitemap"           # sitemap | rss | listing
    sitemap: Optional[str] = None
    rss: Optional[str] = None
    listing_url: Optional[str] = None    # ex: https://site.ro/?s=incendiu+vegetatie&paged={page}
    listing_pages: int = 5
    article_regex: Optional[str] = None  # pentru listing: ce href-uri sunt articole
    base_url: Optional[str] = None
    url_filter: bool = True              # False = nu filtra pe slug (mai lent, mai complet)
    enabled: bool = True
    notes: str = ""


@dataclass
class Config:
    user_agent: str = DEFAULT_UA
    delay: float = 2.0
    timeout: float = 25.0
    min_chars: int = 200
    output_dir: Path = Path(__file__).resolve().parent.parent / "articole_colectate"
    filters: dict = field(default_factory=lambda: dict(DEFAULT_FILTERS))
    sources: list[Source] = field(default_factory=list)


def load_config(path: Path) -> Config:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    d = raw.get("defaults", {})
    cfg = Config(
        user_agent=d.get("user_agent", DEFAULT_UA),
        delay=float(d.get("delay", 2.0)),
        timeout=float(d.get("timeout", 25.0)),
        min_chars=int(d.get("min_chars", 200)),
        output_dir=(path.parent / raw.get("output_dir", "articole_colectate")).resolve(),
    )
    filters = dict(DEFAULT_FILTERS)
    filters.update(raw.get("filters", {}) or {})
    cfg.filters = filters
    for s in raw.get("sources", []) or []:
        cfg.sources.append(Source(**s))
    return cfg


# --------------------------------------------------------------------------- HTTP politicos

class Fetcher:
    """Sesiune HTTP cu robots.txt, pauză între cereri pe host, retry și User-Agent clar."""

    def __init__(self, user_agent: str = DEFAULT_UA, delay: float = 2.0, timeout: float = 25.0,
                 respect_robots: bool = True):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Language": "ro,en;q=0.7"})
        self.user_agent = user_agent
        self.delay = delay
        self.timeout = timeout
        self.respect_robots = respect_robots
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, Optional[robotparser.RobotFileParser]] = {}
        self._crawl_delay: dict[str, float] = {}

    def _robots_for(self, url: str) -> Optional[robotparser.RobotFileParser]:
        p = urlparse(url)
        host = f"{p.scheme}://{p.netloc}"
        if host in self._robots:
            return self._robots[host]
        rp = robotparser.RobotFileParser()
        try:
            r = self.session.get(host + "/robots.txt", timeout=self.timeout)
            if r.status_code == 200:
                rp.parse(r.text.splitlines())
                cd = rp.crawl_delay(self.user_agent) or rp.crawl_delay("*")
                if cd:
                    self._crawl_delay[p.netloc] = float(cd)
            elif 400 <= r.status_code < 500:
                rp.parse([])            # fără robots.txt => permis
            else:
                rp.disallow_all = True  # 5xx => conservator
        except requests.RequestException as e:
            log.warning("robots.txt indisponibil pentru %s (%s) - ne oprim conservator", host, e)
            rp.disallow_all = True
        self._robots[host] = rp
        return rp

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        rp = self._robots_for(url)
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    def _wait(self, netloc: str):
        wait = max(self.delay, self._crawl_delay.get(netloc, 0.0))
        last = self._last_request.get(netloc)
        if last is not None:
            remaining = wait - (time.monotonic() - last)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request[netloc] = time.monotonic()

    def get(self, url: str, retries: int = 3) -> Optional[requests.Response]:
        if not self.allowed(url):
            log.info("interzis de robots.txt: %s", url)
            return None
        netloc = urlparse(url).netloc
        for attempt in range(1, retries + 1):
            self._wait(netloc)
            try:
                r = self.session.get(url, timeout=self.timeout)
            except requests.RequestException as e:
                log.warning("eroare rețea %s (încercarea %d): %s", url, attempt, e)
                time.sleep(2 ** attempt)
                continue
            if r.status_code == 200:
                return r
            if r.status_code in (429, 500, 502, 503, 504):
                retry_after = r.headers.get("Retry-After", "")
                time.sleep(int(retry_after) if retry_after.isdigit() else 2 ** attempt * 2)
                continue
            log.info("HTTP %s pentru %s", r.status_code, url)
            return None
        return None


def response_bytes(r: requests.Response) -> bytes:
    data = r.content
    if data[:2] == b"\x1f\x8b":  # sitemap .gz servit fără Content-Encoding
        try:
            data = gzip.decompress(data)
        except OSError:
            pass
    return data


# --------------------------------------------------------------------------- descoperire

@dataclass
class Candidate:
    url: str
    lastmod: Optional[date] = None
    title_hint: Optional[str] = None


def _parse_xml(data: bytes):
    parser = etree.XMLParser(recover=True, resolve_entities=False, no_network=True, huge_tree=True)
    root = etree.fromstring(data, parser)
    if root is None:  # recover=True întoarce None pentru conținut gol / ne-XML
        raise etree.XMLSyntaxError("document gol sau ne-XML", 0, 0, 0)
    return root


def _child_text(el, name: str) -> Optional[str]:
    for c in el.iter():
        if isinstance(c.tag, str) and localname(c) == name and c.text:
            return c.text.strip()
    return None


def _sitemap_period(url: str) -> Optional[tuple[int, int]]:
    """Dacă numele sitemap-ului conține an(-lună), îl returnăm (ex. post-sitemap-2024-05.xml)."""
    m = re.search(r"(?<!\d)(20\d{2})(?:[-_/.]?(0[1-9]|1[0-2]))?(?!\d)", urlparse(url).path)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2) or 12)


def discover_sitemap(fetcher: Fetcher, sitemap_url: str, since: date, until: date,
                     _depth: int = 0, _seen: Optional[set] = None) -> list[Candidate]:
    seen = _seen if _seen is not None else set()
    if sitemap_url in seen or _depth > 4:
        return []
    seen.add(sitemap_url)
    indent = "  " * _depth
    log.info("%sDescarc sitemap: %s", indent, sitemap_url)
    r = fetcher.get(sitemap_url)
    if r is None:
        log.warning("%sSitemap indisponibil: %s", indent, sitemap_url)
        return []
    try:
        root = _parse_xml(response_bytes(r))
    except etree.XMLSyntaxError:
        log.warning("%sSitemap invalid: %s", indent, sitemap_url)
        return []
    out: list[Candidate] = []
    kind = localname(root)
    log.info("%s-> %s cu %d intrări", indent, kind, len(root))
    skipped = 0
    for node in root:
        if not isinstance(node.tag, str):
            continue
        loc = _child_text(node, "loc")
        if not loc:
            continue
        lastmod = parse_iso_date(_child_text(node, "lastmod") or _child_text(node, "publication_date"))
        if kind == "sitemapindex":
            period = _sitemap_period(loc)
            if period and period < (since.year, since.month):
                skipped += 1
                continue
            if lastmod and lastmod < since:
                skipped += 1
                continue
            out += discover_sitemap(fetcher, loc, since, until, _depth + 1, seen)
        else:
            if lastmod and lastmod < since:
                skipped += 1
                continue
            out.append(Candidate(loc, lastmod, _child_text(node, "title")))
    if kind != "sitemapindex":
        log.info("%s-> %d URL-uri păstrate, %d sărite (lastmod < since)", indent, len(out), skipped)
    elif skipped:
        log.info("%s-> %d sub-sitemap-uri sărite (prea vechi)", indent, skipped)
    return out


def discover_rss_paged(fetcher: Fetcher, rss_url: str, since: date,
                       max_pages: int = 2000) -> list[Candidate]:
    """RSS paginat (WordPress: https://site.ro/feed/?paged={page}).
    Se oprește când pagina e goală, nu aduce linkuri noi sau toate articolele sunt mai vechi decât `since`."""
    out: list[Candidate] = []
    seen: set[str] = set()
    for page in range(1, max_pages + 1):
        items = discover_rss(fetcher, rss_url.format(page=page))
        new = [c for c in items if c.url not in seen]
        if not new:
            break
        for c in new:
            seen.add(c.url)
        out.extend(new)
        dates = [c.lastmod for c in new if c.lastmod]
        if page == 1 or page % 25 == 0:
            all_dates = [c.lastmod for c in out if c.lastmod]
            log.info("RSS paginat: pagina %d, %d articole, cel mai vechi: %s",
                     page, len(out), min(all_dates) if all_dates else "?")
        if dates and max(dates) < since:
            log.info("RSS paginat: oprit la pagina %d (articole mai vechi decât %s)", page, since)
            return out
    log.info("RSS paginat: gata, %d pagini parcurse, %d articole", page, len(out))
    return out


def discover_rss(fetcher: Fetcher, rss_url: str) -> list[Candidate]:
    r = fetcher.get(rss_url)
    if r is None:
        return []
    try:
        root = _parse_xml(response_bytes(r))
    except etree.XMLSyntaxError:
        return []
    out = []
    for item in root.iter():
        if not isinstance(item.tag, str) or localname(item) not in ("item", "entry"):
            continue
        link = None
        for c in item:
            if isinstance(c.tag, str) and localname(c) == "link":
                link = (c.text or "").strip() or c.get("href")
                if link:
                    break
        if not link:
            continue
        pub = _child_text(item, "pubDate") or _child_text(item, "published") or _child_text(item, "updated")
        d = parse_iso_date(pub) or _parse_rfc822_date(pub)
        out.append(Candidate(link, d, _child_text(item, "title")))
    return out


def _parse_rfc822_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    from email.utils import parsedate_to_datetime
    try:
        return parsedate_to_datetime(s).date()
    except (TypeError, ValueError):
        return None


def discover_listing(fetcher: Fetcher, src: Source) -> list[Candidate]:
    """Pagini de căutare/arhivă paginate (cum faci acum pe RadioRomania)."""
    if not src.listing_url:
        return []
    article_re = re.compile(src.article_regex) if src.article_regex else None
    out: list[Candidate] = []
    seen: set[str] = set()
    for page in range(1, src.listing_pages + 1):
        url = src.listing_url.format(page=page)
        r = fetcher.get(url)
        if r is None:
            break
        doc = lxml_html.fromstring(r.content)
        doc.make_links_absolute(url)
        new = 0
        for a in doc.iter("a"):
            href = a.get("href")
            if not href or href.startswith(("mailto:", "javascript:", "#")):
                continue
            path = urlparse(href).path
            if article_re is not None:
                if not article_re.search(path):
                    continue
            else:
                # euristică: ultimul segment arată ca un slug de articol (cuvinte unite prin '-')
                segs = [s for s in path.split("/") if s]
                if not segs or "-" not in segs[-1] or len(segs[-1]) < 15:
                    continue
            key = canonical_url(href)
            if key in seen:
                continue
            seen.add(key)
            new += 1
            title = (a.text_content() or "").strip() or None
            out.append(Candidate(href, date_from_url(href), title))
        if new == 0:
            break
    return out


def discover(fetcher: Fetcher, src: Source, since: date, until: date) -> list[Candidate]:
    if src.discovery == "sitemap" and src.sitemap:
        return discover_sitemap(fetcher, src.sitemap, since, until)
    if src.discovery == "rss" and src.rss:
        if "{page}" in src.rss:
            return discover_rss_paged(fetcher, src.rss, since)
        return discover_rss(fetcher, src.rss)
    if src.discovery == "listing":
        return discover_listing(fetcher, src)
    raise ValueError(f"Sursa '{src.id}': configurare de descoperire incompletă ({src.discovery})")


# --------------------------------------------------------------------------- filtre

def url_passes(c: Candidate, filters: dict) -> bool:
    """Filtru ieftin pe titlul din sitemap sau pe slug-ul URL-ului."""
    text = f"{c.title_hint or ''} {urlparse(c.url).path}"   # titlu SAU slug (recall mai bun)
    tokens = [t for t in re.split(r"[^a-z0-9]+", strip_diacritics(text)) if t]
    stems = tuple(filters.get("url_stems", []))
    exact = set(filters.get("url_exact", []))
    return any(t.startswith(stems) or t in exact for t in tokens)


def text_passes(text: str, filters: dict) -> bool:
    """Incendiu + vegetație (ambele grupuri trebuie să apară în text)."""
    norm = strip_diacritics(text)
    fire = any(re.search(p, norm) for p in filters.get("text_fire", []))
    veg = any(re.search(p, norm) for p in filters.get("text_vegetation", []))
    return fire and veg


# --------------------------------------------------------------------------- extragere

@dataclass
class Article:
    url: str
    title: str
    text: str
    published: Optional[date]
    description: str
    image: str


def extract_article(html: "str | bytes", url: str) -> Optional[Article]:
    doc = trafilatura.bare_extraction(
        html, url=url, with_metadata=True, favor_recall=True,
        include_comments=False, include_tables=False,
    )
    if doc is None:
        return None
    get = (lambda k: doc.get(k)) if isinstance(doc, dict) else (lambda k: getattr(doc, k, None))
    text = (get("text") or "").strip()
    title = (get("title") or "").strip()
    if not text:
        return None
    # trafilatura include uneori titlul ca prima linie în text
    first, _, rest = text.partition("\n")
    if title and first.strip() == title and rest.strip():
        text = rest.strip()
    published = parse_iso_date(get("date")) or date_from_url(url)
    return Article(
        url=url,
        title=title,
        text=text,
        published=published,
        description=(get("description") or "").strip(),
        image=(get("image") or "").strip(),
    )


def article_to_row(a: Article, src: Source) -> dict:
    lead = a.text.split("\n", 1)[0].strip()
    descriere = a.description or (lead[:200] + ("..." if len(lead) > 200 else ""))
    return {
        "data_publicare": ro_date(a.published) if a.published else "",
        "titlu": a.title,
        "descriere": descriere,
        "link": a.url,
        "thumbnail": a.image,
        "full_description": lead,
        "continut": a.text,
        "data_publicare_iso": a.published.isoformat() if a.published else "",
        "sursa": src.id,
        "judet_sursa": src.judet or "",
    }


# --------------------------------------------------------------------------- rulare

@dataclass
class Stats:
    discovered: int = 0
    after_url_filter: int = 0
    already_seen: int = 0
    fetched: int = 0
    out_of_range: int = 0
    not_fire_vegetation: int = 0
    too_short: int = 0
    failed: int = 0
    kept: int = 0


def load_seen(csv_path: Path, visited_path: Optional[Path] = None) -> set[str]:
    """URL-uri deja procesate: cele păstrate în CSV + cele vizitate și respinse (visited.tsv)."""
    seen: set[str] = set()
    if csv_path.exists():
        with csv_path.open(encoding="utf-8-sig", newline="") as f:
            seen |= {canonical_url(row["link"]) for row in csv.DictReader(f) if row.get("link")}
    if visited_path is not None and visited_path.exists():
        for line in visited_path.read_text(encoding="utf-8").splitlines():
            if line:
                seen.add(canonical_url(line.split("\t", 1)[0]))
    return seen


def mark_visited(visited_path: Path, entries: list[tuple[str, str]]):
    """Memorăm și articolele respinse (url \t motiv), ca să nu fie redescărcate la rulările următoare."""
    if not entries:
        return
    visited_path.parent.mkdir(parents=True, exist_ok=True)
    with visited_path.open("a", encoding="utf-8") as f:
        f.writelines(f"{u}\t{reason}\n" for u, reason in entries)


def append_rows(csv_path: Path, rows: list[dict]):
    if not rows:
        return
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    new = not csv_path.exists()
    with csv_path.open("w" if new else "a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        if new:
            w.writeheader()
        w.writerows(rows)


def log_run(output_dir: Path, src_id: str, since: date, until: date, s: Stats):
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "run_log.csv"
    new = not path.exists()
    cols = ["timestamp", "sursa", "since", "until"] + list(Stats.__dataclass_fields__)
    with path.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(cols)
        w.writerow([datetime.now().isoformat(timespec="seconds"), src_id, since, until,
                    *[getattr(s, k) for k in Stats.__dataclass_fields__]])


def run_source(cfg: Config, src: Source, since: date, until: date, limit: Optional[int],
               fetcher: Optional[Fetcher] = None, ignore_visited: bool = False) -> Stats:
    fetcher = fetcher or Fetcher(cfg.user_agent, cfg.delay, cfg.timeout)
    out_path = cfg.output_dir / f"{src.id}_incendii.csv"
    visited_path = cfg.output_dir / f"{src.id}_visited.tsv"
    seen = load_seen(out_path, None if ignore_visited else visited_path)
    stats = Stats()

    candidates = discover(fetcher, src, since, until)
    stats.discovered = len(candidates)
    if not candidates:
        log.warning("[%s] niciun URL descoperit. Verifică adresa de sitemap/RSS (python LocalNewsScraper.py "
                    "probe <site>), robots.txt sau conexiunea.", src.id)

    # deduplicare în interiorul rulării + filtre ieftine
    todo: list[Candidate] = []
    local_keys: set[str] = set()
    for c in candidates:
        key = canonical_url(c.url)
        if key in local_keys:
            continue
        local_keys.add(key)
        d = c.lastmod if src.discovery == "rss" else date_from_url(c.url)
        if d and (d < since or d > until):
            continue
        if src.url_filter and not url_passes(c, cfg.filters):
            continue
        stats.after_url_filter += 1
        if key in seen:
            stats.already_seen += 1
            continue
        todo.append(c)

    todo.sort(key=lambda c: c.lastmod or date.min, reverse=True)
    if limit:
        todo = todo[:limit]

    rows: list[dict] = []
    rejected: list[tuple[str, str]] = []
    for i, c in enumerate(todo, 1):
        r = fetcher.get(c.url)
        if r is None:
            stats.failed += 1          # eșecurile de rețea NU se memorează: se reîncearcă data viitoare
            continue
        stats.fetched += 1
        # bytes, nu r.text: requests presupune ISO-8859-1 când serverul nu declară charset
        art = extract_article(r.content, c.url)
        if art is None or len(art.text) < cfg.min_chars:
            stats.too_short += 1
            rejected.append((c.url, "prea_scurt"))
        elif art.published and not (since <= art.published <= until):
            stats.out_of_range += 1
            rejected.append((c.url, "in_afara_intervalului"))
        elif not text_passes(f"{art.title}\n{art.text}", cfg.filters):
            stats.not_fire_vegetation += 1
            rejected.append((c.url, "nu_incendiu_vegetatie"))
        else:
            rows.append(article_to_row(art, src))
            stats.kept += 1
        if len(rows) >= 20 or len(rejected) >= 50:   # scriem periodic: rularea poate fi reluată oricând
            append_rows(out_path, rows)
            mark_visited(visited_path, rejected)
            rows, rejected = [], []
        if i % 25 == 0:
            log.info("[%s] %d/%d procesate, %d păstrate", src.id, i, len(todo), stats.kept)
    append_rows(out_path, rows)
    mark_visited(visited_path, rejected)
    log_run(cfg.output_dir, src.id, since, until, stats)
    return stats


def print_stats(src_id: str, s: Stats):
    print(f"\n[{src_id}] descoperite={s.discovered}  după filtru URL={s.after_url_filter}  "
          f"deja văzute={s.already_seen}  descărcate={s.fetched}\n"
          f"         păstrate={s.kept}  nu-incendiu-vegetație={s.not_fire_vegetation}  "
          f"în afara intervalului={s.out_of_range}  prea scurte/goale={s.too_short}  eșuate={s.failed}")


# --------------------------------------------------------------------------- probe

PROBE_PATHS = [
    "/sitemap.xml", "/sitemap_index.xml", "/wp-sitemap.xml", "/news-sitemap.xml",
    "/sitemap-news.xml", "/post-sitemap.xml", "/feed/", "/rss", "/rss.xml", "/feed.xml", "/?feed=rss2",
]


def probe(site: str, user_agent: str = DEFAULT_UA, delay: float = 1.0) -> dict:
    """Încearcă să găsească sitemap/RSS pentru un site nou și afișează un fragment YAML."""
    base = site.rstrip("/")
    f = Fetcher(user_agent, delay)
    found: dict = {"robots_sitemaps": [], "working": []}
    log.info("Probe pentru %s: descarc robots.txt...", base)
    try:
        r = f.session.get(base + "/robots.txt", timeout=f.timeout)
    except requests.RequestException as e:
        log.warning("robots.txt indisponibil (%s); continui cu căile uzuale", e)
        r = None
    if r is not None and r.status_code == 200:
        for line in r.text.splitlines():
            if line.lower().startswith("sitemap:"):
                found["robots_sitemaps"].append(line.split(":", 1)[1].strip())
    print(f"robots.txt: HTTP {r.status_code if r is not None else 'eroare'}; "
          f"Sitemap declarate: {found['robots_sitemaps'] or 'niciunul'}")
    candidates = found["robots_sitemaps"] + [base + p for p in PROBE_PATHS]
    seen = set()
    for url in candidates:
        if url in seen:
            continue
        seen.add(url)
        log.info("Verific %s (%d/%d)", url, len(seen), len(candidates))
        resp = f.get(url, retries=1)
        if resp is None:
            print(f"  - {url}: indisponibil")
            continue
        try:
            root = _parse_xml(response_bytes(resp))
            kind = localname(root)
        except etree.XMLSyntaxError:
            print(f"  - {url}: nu e XML")
            continue
        if kind in ("sitemapindex", "urlset"):
            n = sum(1 for _ in root)
            locs = [_child_text(x, "loc") for x in list(root)[:3]]
            print(f"  + {url}: {kind}, {n} intrări; exemplu: {locs}")
            found["working"].append(("sitemap", url))
        elif kind in ("rss", "feed", "RDF"):
            items = [x for x in root.iter() if isinstance(x.tag, str) and localname(x) in ("item", "entry")]
            print(f"  + {url}: feed, {len(items)} articole recente")
            found["working"].append(("rss", url))
        else:
            print(f"  - {url}: XML necunoscut ({kind})")
    host = urlparse(base).netloc.replace("www.", "").split(".")[0]
    print("\nFragment pentru surse_articole.yaml (completează județul):")
    if found["working"]:
        kind, url = found["working"][0]
        key = "sitemap" if kind == "sitemap" else "rss"
        print(f"  - id: {host}\n    name: {host}\n    judet: ???\n    discovery: {kind}\n    {key}: {url}")
    else:
        print(f"  - id: {host}\n    name: {host}\n    judet: ???\n    discovery: listing\n"
              f"    listing_url: {base}/?s=incendiu+vegetatie&paged={{page}}   # verifică în browser\n"
              f"    listing_pages: 5")
    return found


# --------------------------------------------------------------------------- years (vechimea unui site)

def find_sitemap(fetcher: Fetcher, site: str) -> Optional[str]:
    """Găsește un sitemap pentru un site (robots.txt, apoi căi uzuale)."""
    base = site.rstrip("/")
    cands: list[str] = []
    r = fetcher.get(base + "/robots.txt", retries=1)
    if r is not None:
        cands += [ln.split(":", 1)[1].strip() for ln in r.text.splitlines() if ln.lower().startswith("sitemap:")]
    cands += [base + p for p in ("/sitemap_index.xml", "/sitemap.xml", "/wp-sitemap.xml")]
    for u in cands:
        resp = fetcher.get(u, retries=1)
        if resp is None:
            continue
        try:
            if localname(_parse_xml(response_bytes(resp))) in ("sitemapindex", "urlset"):
                return u
        except etree.XMLSyntaxError:
            continue
    return None


def years_report(fetcher: Fetcher, sitemap_url: str, filters: dict) -> dict[int, dict]:
    """Câte URL-uri are un sitemap pe ani și câte par legate de incendii (filtrul de URL).

    Anul se ia din URL (dacă conține data), altfel din <lastmod> - care e data ultimei modificări,
    deci mai nesigură pentru articole vechi editate recent."""
    log.info("Încep analiza pe ani (poate dura: se descarcă toate sitemap-urile, cu pauză între cereri)...")
    cands = discover_sitemap(fetcher, sitemap_url, date(1990, 1, 1), date.today())
    log.info("Descoperite %d URL-uri în total; le grupez pe ani...", len(cands))
    out: dict[int, dict] = {}
    seen: set[str] = set()
    for c in cands:
        key = canonical_url(c.url)
        if key in seen:
            continue
        seen.add(key)
        d = date_from_url(c.url)
        from_url = d is not None
        d = d or c.lastmod
        if d is None:
            continue
        row = out.setdefault(d.year, {"urls": 0, "candidati_incendii": 0, "an_din_url": 0})
        row["urls"] += 1
        row["an_din_url"] += int(from_url)
        row["candidati_incendii"] += int(url_passes(c, filters))
    log.info("Gata: %d URL-uri unice, %d ani.", len(seen), len(out))
    return dict(sorted(out.items()))


def print_years(rows: dict[int, dict]):
    if not rows:
        print("Nu am găsit URL-uri cu dată în acest sitemap.")
        return
    print(f"{'an':>6} {'URL-uri':>9} {'candidați incendii':>20} {'an din URL':>12}")
    for y, r in rows.items():
        print(f"{y:>6} {r['urls']:>9} {r['candidati_incendii']:>20} {r['an_din_url']:>12}")
    print("\n'candidați incendii' = URL-uri al căror slug/titlu trece de filtrul de URL (nu garantează că sunt "
          "incendii de vegetație).\nDacă 'an din URL' e mic, anul vine din <lastmod> (data ultimei modificări) "
          "și poate fi nesigur pentru articolele vechi.")


# --------------------------------------------------------------------------- CLI

def parse_args(argv=None):
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=root / "surse_articole.yaml")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("probe", help="găsește sitemap/RSS pentru un site nou")
    p.add_argument("site")

    y = sub.add_parser("years", help="arată câte articole are un site pe ani (cât de vechi e)")
    y.add_argument("target", help="id de sursă din YAML, URL de sitemap sau URL-ul site-ului")

    r = sub.add_parser("run", help="colectează articole")
    g = r.add_mutually_exclusive_group(required=True)
    g.add_argument("--source", help="id-ul sursei din YAML")
    g.add_argument("--all", action="store_true", help="toate sursele cu enabled: true")
    r.add_argument("--since", type=parse_iso_date, default=date.today() - timedelta(days=90),
                   help="YYYY-MM-DD (implicit: ultimele 90 de zile)")
    r.add_argument("--until", type=parse_iso_date, default=date.today())
    r.add_argument("--limit", type=int, default=None, help="max. articole descărcate per sursă într-o rulare")
    r.add_argument("--ignore-visited", action="store_true",
                   help="reevaluează și articolele respinse anterior (util după ce schimbi filtrele)")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(args.config) if args.config.exists() else Config()
    if args.cmd == "probe":
        probe(args.site, cfg.user_agent)
        return 0
    if args.cmd == "years":
        fetcher = Fetcher(cfg.user_agent, cfg.delay, cfg.timeout)
        src = next((x for x in cfg.sources if x.id == args.target), None)
        if src is not None and src.sitemap:
            target = src.sitemap
        elif args.target.startswith("http") and args.target.endswith(".xml"):
            target = args.target
        elif args.target.startswith("http"):
            target = find_sitemap(fetcher, args.target)
        else:
            target = None
        if not target:
            print("Nu am găsit un sitemap pentru această țintă. Încearcă `probe` sau dă adresa sitemap-ului.",
                  file=sys.stderr)
            return 1
        print(f"Sitemap: {target}\n")
        print_years(years_report(fetcher, target, cfg.filters))
        return 0
    sources = [s for s in cfg.sources if s.enabled] if args.all else [s for s in cfg.sources if s.id == args.source]
    if not sources:
        print("Nicio sursă găsită/activată în configurare.", file=sys.stderr)
        return 1
    for src in sources:
        stats = run_source(cfg, src, args.since, args.until, args.limit, ignore_visited=args.ignore_visited)
        print_stats(src.id, stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
