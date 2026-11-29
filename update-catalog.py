"""Merge public Kingpin catalogue metadata without changing collection fields."""
import json, logging, re, os, sys, tempfile
from pathlib import Path
from urllib.parse import urljoin, urlparse
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

BASE = "https://pokember.hu/index.php/component/virtuemart/a-hihetetlen-p%C3%B3kember"
SHOP = "https://webshop.pokember.hu/"
PATTERN = re.compile(r"^(?:A\s+)?Hihetetlen\s+Pókember\s*(?:(?:különszám|ksz)\s*:?\s*)?(\d{4}/\d+|\d{1,3})(?:[AB])?(?![\w/])", re.I)
MAX_COVERS = 8
INLINE_RE = re.compile(r"(/\*CATALOG-START\*/).*?(/\*CATALOG-END\*/)", re.S)
log = logging.getLogger("webvault")

def allowed(url, image=False):
    p = urlparse(url)
    h = p.hostname or ""
    return p.scheme == "https" and (h == "pokember.hu" or h.endswith(".pokember.hu") or (image and h == "pokember.cdn.shoprenter.hu"))

def number(title):
    m = PATTERN.match(title.strip())
    if not m:
        return None
    n = m.group(1)
    return n if "/" in n else str(int(n))

def extract(soup, url):
    for heading in soup.select("h1,h2,h3,h4,.product-title,.product-name,.product-card-name"):
        title = heading.get_text(" ", strip=True)
        n = number(title)
        if not n:
            continue
        for card in [heading, *list(heading.parents)[:6]]:
            if card.name in ("body", "html", "[document]"):
                break
            ids = {number(h.get_text(" ",strip=True)) for h in card.select("h1,h2,h3,h4,.product-title,.product-name,.product-card-name")}
            if any(i and i != n for i in ids):
                break
            images = []
            for img in card.select("img"):
                src = img.get("data-src") or img.get("data-original") or img.get("src")
                if not src:
                    continue
                src = urljoin(url, src)
                if allowed(src, True) and not re.search(r"placeholder|no.?image|logo|icon|sprite|payment|banner", src, re.I) and re.search(r"\.(?:jpe?g|png|webp)(?:\?|$)",src,re.I):
                    images.append(src)
            if images:
                yield n,title,list(dict.fromkeys(images)),url
                break

def cover_key(url):
    p = urlparse(url)
    return p._replace(query="", fragment="").geturl()

def dedupe_covers(urls):
    seen, out = set(), []
    for u in urls:
        k = cover_key(u)
        if k not in seen:
            seen.add(k)
            out.append(u)
    return out[:MAX_COVERS]

def merge(rows, matches):
    by_id = {x["id"]:x for x in rows}
    if len(by_id) != len(rows):
        raise ValueError("Duplicate catalogue IDs")
    for n,title,images,source in matches:
        ident = "kingpin-ahp-"+n
        if ident not in by_id:
            row = dict(id=ident,title=title,series="A Hihetetlen Pókember",number=n,arc="Special editions" if "/" in n else "Regular issues",brand="Kingpin",category="Comics",status="Missing",condition="Unknown",photo="",price="",value="",notes="")
            rows.append(row)
            by_id[ident]=row
        row=by_id[ident]
        previous=row.get("covers",[])
        # Preserve existing cover order and user-selected cover indexes.
        # Existing covers come first, so earlier choices keep their index; duplicates and overflow are dropped.
        row["covers"]=dedupe_covers(previous+images)
        if not row.get("source"):
            row["source"]=source
    return rows

def prune_dead(rows, session):
    """Drop covers the server says are gone (404/410). Network errors and other statuses keep the URL."""
    urls = {u for r in rows for u in r.get("covers", []) if allowed(u, True)}
    dead = set()
    for u in sorted(urls):
        try:
            code = session.head(u, timeout=15, allow_redirects=True).status_code
        except requests.RequestException as exc:
            log.warning("cover check failed for %s: %s", u, exc)
            continue
        if code in (404, 410):
            dead.add(u)
    if urls and len(dead) > len(urls) / 2:
        log.error("%s of %s covers look dead; assuming a site problem, nothing pruned", len(dead), len(urls))
        return 0
    for r in rows:
        if "covers" in r:
            r["covers"] = [u for u in r["covers"] if u not in dead]
    if dead:
        log.info("Pruned %s dead cover URLs", len(dead))
    return len(dead)

def inline_rows(rows):
    """What index.html embeds for first-run/offline use: catalogue rows without remote covers or source URLs."""
    return [{k: v for k, v in r.items() if k not in ("covers", "source")} for r in rows]

def embed_inline(rows, html_path="index.html"):
    """Rewrite the marker-delimited catalogue block in index.html. Returns True if the file changed."""
    path = Path(html_path)
    html = path.read_text(encoding="utf-8")
    blob = json.dumps(inline_rows(rows), ensure_ascii=False, separators=(",", ":"))
    new, n = INLINE_RE.subn(lambda m: m.group(1) + blob + m.group(2), html, count=1)
    if n != 1:
        raise ValueError("Catalogue markers not found in " + html_path)
    if new == html:
        return False
    path.write_text(new, encoding="utf-8")
    return True

def main():
    logging.basicConfig(level=logging.INFO,format="%(levelname)s %(message)s")
    path=Path("kingpin-catalog.json")
    rows=json.loads(path.read_text(encoding="utf-8"))
    session=requests.Session()
    session.headers["User-Agent"]="WebVault catalogue updater (public comic metadata)"
    session.mount("https://",HTTPAdapter(max_retries=Retry(total=2,backoff_factor=1,status_forcelist=[429,500,502,503,504],allowed_methods=["GET"])))
    matches=[]
    for seeds in ([SHOP], [BASE,BASE+"?limitstart=20",BASE+"?limitstart=40"]):
        queue=list(seeds)
        seen=set()
        while queue and len(seen)<12:
            url=queue.pop(0)
            if url in seen or not allowed(url):
                continue
            seen.add(url)
            try:
                response=session.get(url,timeout=25)
                response.raise_for_status()
                if not allowed(response.url):
                    raise ValueError("Unexpected redirect")
                soup=BeautifulSoup(response.content,"html.parser")
                batch=list(extract(soup,response.url))
                matches.extend(batch)
                log.info("%s status=%s matches=%s",url,response.status_code,len(batch))
                for a in soup.select("a[href]"):
                    link=urljoin(response.url,a["href"])
                    if allowed(link) and re.search(r"a-hihetetlen-p(?:o|%|ó)",link,re.I) and link not in seen and link not in queue:
                        queue.append(link)
            except (requests.RequestException,ValueError) as exc:
                log.warning("%s: %s",url,exc)
    if not matches:
        log.error("No matches from either source; existing catalogue preserved")
        return 1
    before=json.dumps(rows,ensure_ascii=False,sort_keys=True)
    if "--check-covers" in sys.argv[1:]:
        prune_dead(rows,session)
    merge(rows,matches)
    if before == json.dumps(rows,ensure_ascii=False,sort_keys=True):
        log.info("No catalogue changes")
        if embed_inline(rows):
            log.info("Refreshed inline catalogue in index.html")
        return 0
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(rows,f,ensure_ascii=False,indent=2)
            f.write("\n")
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    embed_inline(rows)
    log.info("Matched %s listings; %s catalogue records",len(matches),len(rows))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
