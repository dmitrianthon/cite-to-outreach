"""Clients for the public scholarly APIs. Responses are cached in .cache/."""
import hashlib
import io
import os
import pathlib
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import requests

CACHE = pathlib.Path(".cache")
ATOM = "{http://www.w3.org/2005/Atom}"
UA = {"User-Agent": "cite-to-outreach/0.1"}
_last = {}


class SourceError(Exception):
    pass


def get(url, params=None, headers=None, secret=None, gap=1.0):
    """GET with cache, spacing and retries. `secret` params never reach cache names or errors."""
    name = hashlib.sha256(repr((url, sorted((params or {}).items()))).encode()).hexdigest()
    path = CACHE / name
    if path.exists():
        return path.read_bytes()
    host = urlparse(url).netloc
    status = "no response"
    for attempt in range(4):
        wait = _last.get(host, 0) + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[host] = time.time()
        try:
            r = requests.get(url, params={**(params or {}), **(secret or {})},
                             headers={**UA, **(headers or {})}, timeout=30)
        except requests.RequestException as e:
            status = type(e).__name__
        else:
            if r.ok:
                CACHE.mkdir(exist_ok=True)
                path.write_bytes(r.content)
                return r.content
            status = f"HTTP {r.status_code}"
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        if attempt < 3:
            time.sleep(2 ** attempt * 2)
    raise SourceError(f"{host}: {status}")


def _json(*a, **k):
    import json
    return json.loads(get(*a, **k))


def arxiv_meta(pid):
    root = ET.fromstring(get("https://export.arxiv.org/api/query", {"id_list": pid}, gap=3))
    entry = root.find(f"{ATOM}entry")
    authors = [] if entry is None else [
        a.findtext(f"{ATOM}name").strip() for a in entry.findall(f"{ATOM}author")]
    if not authors:
        raise SourceError(f"arXiv has no paper {pid}")
    return {"title": " ".join(entry.findtext(f"{ATOM}title").split()), "authors": authors}


def arxiv_front_text(pid):
    """Text of the first two PDF pages, where authors print their emails."""
    from pypdf import PdfReader
    pdf = PdfReader(io.BytesIO(get(f"https://arxiv.org/pdf/{pid}", gap=3)))
    return "\n".join(p.extract_text() or "" for p in pdf.pages[:2])


def openalex_authors(pid):
    k = os.environ.get("OPENALEX_API_KEY")
    w = _json(f"https://api.openalex.org/works/doi:10.48550/arxiv.{pid}",
              secret={"api_key": k} if k else None, gap=0.2)
    return [{"name": a["author"]["display_name"],
             "orcid": (a["author"].get("orcid") or "").rsplit("/", 1)[-1],
             "affiliation": ", ".join(i["display_name"] for i in a.get("institutions") or [])}
            for a in w.get("authorships") or []]


def s2_authors(pid):
    k = os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
    p = _json(f"https://api.semanticscholar.org/graph/v1/paper/arXiv:{pid}",
              {"fields": "authors.name,authors.homepage,authors.affiliations"},
              headers={"x-api-key": k} if k else None, gap=1.1)
    return [{"name": a["name"], "homepage": a.get("homepage") or "",
             "affiliation": ", ".join(a.get("affiliations") or [])} for a in p.get("authors") or []]


def orcid_person(orcid):
    """Links and emails the researcher chose to make public on ORCID."""
    p = _json(f"https://pub.orcid.org/v3.0/{orcid}/person", headers={"Accept": "application/json"}, gap=0.2)
    urls = (p.get("researcher-urls") or {}).get("researcher-url") or []
    mails = (p.get("emails") or {}).get("email") or []
    return {"urls": [u["url"]["value"] for u in urls if u.get("url")],
            "emails": [m["email"] for m in mails if m.get("email")]}
