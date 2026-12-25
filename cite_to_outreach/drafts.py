"""Pick recipients and write drafts. Nothing in this package sends email."""
import csv
import re

from .extract import arxiv_id
from .names import first_name

FIELDS = ["approved", "status", "check", "name", "email", "papers", "subject", "body"]
# Wording in Notes that means a person should look before the email goes out.
FLAG = re.compile(r"confirm before|likely match|outdated|\bmoved\b|on leave|unmatched", re.I)
CORRESPONDING = re.compile(r"^(co-)?corresponding author", re.I)
PLACEHOLDER = re.compile(r"\[(DATE|LINK|Your [^\]]+|One or two sentences[^\]]*)\]|\{\{\w+\}\}")


def pick(rows, per_paper=2):
    """First author, then corresponding, then last, then the rest. 0 means everyone."""
    order = [rows[0]] + [r for r in rows if CORRESPONDING.match(r["Notes"])] + [rows[-1]] + rows
    chosen = []
    for r in order:
        if r["Email"] and r not in chosen:
            chosen.append(r)
    return chosen[:per_paper] if per_paper else chosen


def flags(notes):
    return " ".join(s for s in re.split(r"(?<=[.;])\s+(?=[A-Z])", notes) if FLAG.search(s))


def _join(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def make(contacts, papers, template, date="", link="", per_paper=2):
    """papers: {arxiv id: {title, how_cited}}. Returns (drafts, authors with no email)."""
    head, body_t = template.split("\n", 1)
    if not head.startswith("Subject:"):
        raise ValueError("The template's first line must start with 'Subject:'")
    groups = {}
    for c in contacts:
        groups.setdefault(arxiv_id(c["Paper cited"]), []).append(c)
    people = {}
    for pid, rows in groups.items():
        for r in pick(rows, per_paper):
            people.setdefault(r["Email"].lower(), []).append((pid, r))
    drafts = []
    for entries in people.values():
        r = entries[0][1]
        info = [papers.get(pid, {}) for pid, _ in entries]
        titles = [f'"{i["title"]}"' for i in info if i.get("title")]
        if titles:
            citation = ("your paper " if len(titles) == 1 else "your papers ") + _join(titles)
        else:
            citation = "your work"
        values = {"first_name": first_name(r["Authors"]), "name": r["Authors"], "citation": citation,
                  "how_cited": " ".join(i["how_cited"] for i in info if i.get("how_cited")),
                  "date": date or "[DATE]", "link": link or "[LINK]"}

        def fill(t):
            # One pass, so text inside a value is never treated as a placeholder.
            t = re.sub(r"\{\{(\w+)\}\}", lambda m: values.get(m.group(1), m.group(0)), t)
            return re.sub(r"(?<=\S) {2,}", " ", t).strip()

        check = " ".join(dict.fromkeys(f for _, e in entries if (f := flags(e["Notes"]))))
        if not titles:
            check = (check + " No paper title, so the citation is generic.").strip()
        drafts.append({"approved": "", "status": "CHECK" if check else "OK", "check": check,
                       "name": r["Authors"], "email": r["Email"],
                       "papers": " ".join(f"https://arxiv.org/abs/{pid}" for pid, _ in entries),
                       "subject": fill(head[len("Subject:"):]), "body": fill(body_t)})
    return drafts, [c for c in contacts if not c["Email"]]


def write_csv(path, drafts):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(drafts)


def write_md(path, drafts, missing):
    n = sum(d["status"] == "CHECK" for d in drafts)
    out = [f"# Outreach drafts\n\n{len(drafts)} drafts, {n} to check before sending.\n"]
    for d in drafts:
        out.append(f"\n## {d['name']} ({d['status']})\n\n**To:** {d['email']}  \n**Subject:** {d['subject']}\n")
        if d["check"]:
            out.append(f"\n> **Check first:** {d['check']}\n")
        out.append(f"\n{d['body']}\n\n---\n")
    if missing:
        out.append("\n## No email found\n\n")
        out += [f"- **{m['Authors']}** ({m['Paper cited']}): {m['Notes']}\n" for m in missing]
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(out)


def export(src, dst):
    """Write only approved drafts with no placeholders left. Returns (written, blocked names)."""
    ready, blocked = [], []
    with open(src, encoding="utf-8-sig", newline="") as f:
        for d in csv.DictReader(f):
            if (d["approved"] or "").strip().lower() not in ("yes", "y", "x", "true"):
                continue
            if PLACEHOLDER.search(d["subject"] + d["body"]):
                blocked.append(d["name"])
            else:
                ready.append({k: d[k] for k in ("name", "email", "subject", "body")})
    with open(dst, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["name", "email", "subject", "body"])
        w.writeheader()
        w.writerows(ready)
    return len(ready), blocked
