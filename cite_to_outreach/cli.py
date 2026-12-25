import argparse
import csv
import os
import pathlib
import sys

from . import contacts as C
from . import drafts as D
from .extract import arxiv_id, extract
from .sources import SourceError, get

PAPER_FIELDS = ["paper", "title", "how_cited", "context"]


def load_env(path=".env"):
    p = pathlib.Path(path)
    for line in p.read_text().splitlines() if p.exists() else []:
        k, eq, v = line.partition("=")
        if eq and not k.lstrip().startswith("#") and v.strip():
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def read_papers(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_papers(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, PAPER_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cite-to-outreach")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("extract", help="blog post -> papers.csv")
    p.add_argument("blog", help="URL or .md/.html/.txt file")
    p.add_argument("-o", "--out", default="data/papers.csv")
    p = sub.add_parser("enrich", help="papers.csv -> contacts.csv")
    p.add_argument("--papers", default="data/papers.csv")
    p.add_argument("-o", "--out", default="data/contacts.csv")
    p = sub.add_parser("draft", help="contacts.csv -> drafts.csv and drafts.md")
    p.add_argument("--contacts", default="data/contacts.csv")
    p.add_argument("--papers", default="data/papers.csv")
    p.add_argument("--template", default="templates/before_launch.md")
    p.add_argument("--date", default="")
    p.add_argument("--link", default="")
    p.add_argument("--per-paper", type=int, default=2, help="authors per paper, 0 for all")
    p.add_argument("-o", "--out", default="data/drafts", help="path without extension")
    p.add_argument("--force", action="store_true", help="overwrite existing drafts and approvals")
    p = sub.add_parser("export", help="approved drafts -> send.csv")
    p.add_argument("--drafts", default="data/drafts.csv")
    p.add_argument("-o", "--out", default="data/send.csv")
    p = sub.add_parser("compare", help="check found emails against a hand-made list")
    p.add_argument("found")
    p.add_argument("truth")
    a = ap.parse_args(argv)
    load_env()
    try:
        if getattr(a, "out", None):
            pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        return run(a)
    except (SourceError, ValueError, FileNotFoundError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def run(a):
    if a.cmd == "extract":
        if a.blog.startswith(("http://", "https://")):
            text = get(a.blog).decode("utf-8", "replace")
        else:
            text = pathlib.Path(a.blog).read_text(encoding="utf-8")
        rows = extract(text)
        if not rows:
            raise ValueError("No arXiv links found in that post.")
        write_papers(a.out, rows)
        print(f"{len(rows)} papers -> {a.out}")
    elif a.cmd == "enrich":
        papers, rows, failed = read_papers(a.papers), [], 0
        for p in papers:
            print(p["paper"])
            try:
                p["title"], found = C.build(p["paper"])
                rows += found
            except SourceError as e:
                failed += 1
                print(f"  not looked up: {e}")
        if not rows:
            raise ValueError("No papers could be looked up, so nothing was written.")
        write_papers(a.papers, papers)
        C.write_contacts(a.out, rows)
        print(f"{len(rows)} authors, {sum(bool(r.get('Email')) for r in rows)} with email -> {a.out}")
        return 1 if failed else 0
    elif a.cmd == "draft":
        if pathlib.Path(a.out + ".csv").exists() and not a.force:
            raise ValueError(f"{a.out}.csv exists. Use --force to replace it and its approvals.")
        papers = {arxiv_id(p["paper"]): p for p in read_papers(a.papers)}
        template = pathlib.Path(a.template).read_text(encoding="utf-8")
        drafts, missing = D.make(C.read_contacts(a.contacts), papers, template, a.date, a.link, a.per_paper)
        D.write_csv(a.out + ".csv", drafts)
        D.write_md(a.out + ".md", drafts, missing)
        print(f"{len(drafts)} drafts, {sum(d['status'] == 'CHECK' for d in drafts)} to check, "
              f"{len(missing)} authors without email -> {a.out}.csv, {a.out}.md")
    elif a.cmd == "export":
        n, blocked = D.export(a.drafts, a.out)
        print(f"{n} approved drafts -> {a.out}")
        if blocked:
            print("Held back, placeholders still to fill in: " + ", ".join(blocked))
            return 1
    elif a.cmd == "compare":
        rows = C.compare(C.read_contacts(a.found), C.read_contacts(a.truth))
        for name, result, got, want in rows:
            print(f"{result:15} {name:25} found={got or '-'}  yours={want or '-'}")
        print({r: sum(x[1] == r for x in rows) for r in dict.fromkeys(x[1] for x in rows)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
