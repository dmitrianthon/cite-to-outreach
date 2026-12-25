"""Contact list: build it from the sources, read it, compare it."""
import csv
import re

from . import sources as S
from .extract import arxiv_id
from .names import find_emails, key, match_emails

COLUMNS = ["Paper cited", "Authors", "X", "Email", "LinkedIn", "Website", "Notes"]


def _clean(v):
    v = (v or "").strip()
    return "" if re.fullmatch(r"[-–—]*", v) else v


def read_contacts(path):
    """Read a contact CSV. Blank rows are skipped; a blank paper repeats the one above."""
    out, paper = [], ""
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            row = {c: _clean(row.get(c)) for c in COLUMNS}
            paper = row["Paper cited"] or paper
            if row["Authors"]:
                out.append({**row, "Paper cited": paper})
    return out


def write_contacts(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows({c: r.get(c) or "—" for c in COLUMNS} for r in rows)


def _place(row, url):
    u = url.lower()
    col = ("X" if re.search(r"//(www\.)?(x|twitter)\.com/", u)
           else "LinkedIn" if "linkedin.com/" in u else "Website")
    row[col] = row.get(col) or url


def build(paper_url, warn=print):
    """Look up one paper. A source that fails is reported and skipped."""
    pid = arxiv_id(paper_url)

    def attempt(fn, *a, default):
        try:
            return fn(*a)
        except Exception as e:
            msg = str(e) if isinstance(e, S.SourceError) else type(e).__name__
            warn(f"  {pid}: skipped {fn.__name__} ({msg})")
            return default

    meta = S.arxiv_meta(pid)
    text = attempt(S.arxiv_front_text, pid, default="")
    matched, left = match_emails(meta["authors"], find_emails(text))
    oa = {key(a["name"]): a for a in attempt(S.openalex_authors, pid, default=[])}
    s2 = {key(a["name"]): a for a in attempt(S.s2_authors, pid, default=[])}
    low = " ".join(text.lower().split())

    rows = []
    for name in meta["authors"]:
        o, s = oa.get(key(name), {}), s2.get(key(name), {})
        row, notes = {"Paper cited": paper_url, "Authors": name}, []
        mail = matched.get(name)
        if mail:
            row["Email"] = mail
            at = low.find(mail)
            if at >= 0 and "correspond" in low[max(0, at - 120): at + 120]:
                notes.append("Corresponding author (likely, from the wording near the email).")
        aff = o.get("affiliation") or s.get("affiliation")
        if aff:
            notes.append(f"{aff}.")
        if o.get("orcid"):
            person = attempt(S.orcid_person, o["orcid"], default={"urls": [], "emails": []})
            for u in person["urls"]:
                _place(row, u)
            if not mail and person["emails"]:
                row["Email"] = person["emails"][0]
                notes.append(f"Email from public ORCID record {o['orcid']}.")
        if s.get("homepage"):
            _place(row, s["homepage"])
        if mail:
            notes.append(f"Email printed on the paper (arXiv {pid}).")
        elif not row.get("Email"):
            notes.append("No public email found.")
            if left:
                notes.append("Unmatched emails on the paper: " + ", ".join(left) + ".")
        row["Notes"] = " ".join(notes)
        rows.append(row)
    return meta["title"], rows


def compare(found, truth):
    """Compare emails with a hand-made list. Returns (author, result, found, expected)."""
    index = {(arxiv_id(r["Paper cited"]), key(r["Authors"])): r["Email"].lower() for r in found}
    out = []
    for r in truth:
        k, want = (arxiv_id(r["Paper cited"]), key(r["Authors"])), r["Email"].lower()
        got = index.get(k)
        result = ("author missing" if got is None else "both blank" if not got and not want
                  else "same" if got == want else "missed" if not got
                  else "new" if not want else "different")
        out.append((r["Authors"], result, got or "", want))
    return out
