import csv
import json

import pytest

from cite_to_outreach import cli, contacts as C, drafts as D, sources as S
from cite_to_outreach.extract import extract
from cite_to_outreach.names import find_emails, match_emails

TEMPLATE = "Subject: Hello\n\nHi {{first_name}}, on {{date}} we cite {{citation}}. {{how_cited}} Read it: {{link}}\n"
P1, P2 = "https://arxiv.org/abs/2401.00001", "https://arxiv.org/abs/2401.00002"


def row(name, email="", notes="", paper=P1):
    return {"Paper cited": paper, "Authors": name, "Email": email, "Notes": notes}


def test_extract_dedupes_versions_and_reads_html():
    rows = extract(open("examples/blog.md").read())
    assert [r["paper"] for r in rows] == [P1, P2]
    assert " | " in rows[0]["context"]
    assert extract(f'<p>See <a href="{P1}">this</a>.</p>')[0]["paper"] == P1


def test_find_emails_expands_groups():
    assert find_emails("{ana.diaz, bob}@uni.edu and c@x.org.") == ["ana.diaz@uni.edu", "bob@uni.edu", "c@x.org"]


def test_match_only_when_clear():
    m, left = match_emails(["Mei Zhang", "Zi-Han Zhang", "Tomáš Novák"],
                           ["zhzhang@u.edu", "novak@v.cz", "zhang@u.edu", "qq17@u.edu"])
    assert m == {"Zi-Han Zhang": "zhzhang@u.edu", "Tomáš Novák": "novak@v.cz"}
    assert left == ["zhang@u.edu", "qq17@u.edu"]


def fake_get(url, params=None, headers=None, secret=None, gap=0):
    if "export.arxiv" in url:
        return (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A\n  Title</title>'
                b"<author><name>Ana Diaz</name></author><author><name>Bo Li</name></author></entry></feed>")
    if "openalex" in url:
        return json.dumps({"authorships": [{"author": {"display_name": "Bo Li", "orcid": "https://orcid.org/0000-1"},
                                            "institutions": [{"display_name": "Uni B"}]}]}).encode()
    if "orcid" in url:
        return json.dumps({"researcher-urls": {"researcher-url": [{"url": {"value": "https://x.com/boli"}},
                                                                   {"url": {"value": "https://bo.example"}}]},
                           "emails": {"email": [{"email": "bo@b.example"}]}}).encode()
    raise S.SourceError("semanticscholar: HTTP 429")


def test_build_merges_sources_and_survives_a_failure(monkeypatch):
    monkeypatch.setattr(S, "get", fake_get)
    monkeypatch.setattr(S, "arxiv_front_text", lambda pid: "Corresponding author: ana.diaz@a.example")
    warnings = []
    title, rows = C.build(P1, warnings.append)
    assert title == "A Title" and len(warnings) == 1
    ana, bo = rows
    assert ana["Email"] == "ana.diaz@a.example" and ana["Notes"].startswith("Corresponding author")
    assert (bo["Email"], bo["X"], bo["Website"]) == ("bo@b.example", "https://x.com/boli", "https://bo.example")


def test_error_does_not_leak_key(monkeypatch, tmp_path):
    class R:
        ok, status_code = False, 403
    monkeypatch.setattr(S, "CACHE", tmp_path)
    monkeypatch.setattr(S.requests, "get", lambda *a, **k: R())
    with pytest.raises(S.SourceError) as e:
        S.get("https://api.openalex.org/x", secret={"api_key": "SECRET"})
    assert "SECRET" not in str(e.value)


def test_pick_order():
    rows = [row("A A", "a@x"), row("B B", "b@x"), row("C C", "c@x", "Corresponding author. X"), row("D D", "d@x")]
    assert [r["Authors"] for r in D.pick(rows)] == ["A A", "C C"]
    assert len(D.pick(rows, 0)) == 4


def test_drafts_merge_person_flag_and_export(tmp_path):
    rows = [row("Ana Diaz", "a@x.org"), row("Ana Diaz", "A@x.org", "Moved: now at Y.", P2), row("No Mail")]
    papers = {"2401.00001": {"title": "One", "how_cited": "It helped."}, "2401.00002": {"title": "Two", "how_cited": ""}}
    drafts, missing = D.make(rows, papers, TEMPLATE)
    assert len(drafts) == 1 and len(missing) == 1
    d = drafts[0]
    assert d["status"] == "CHECK" and 'your papers "One" and "Two"' in d["body"]
    d["approved"] = "yes"
    D.write_csv(tmp_path / "d.csv", drafts)
    assert D.export(tmp_path / "d.csv", tmp_path / "s.csv") == (0, ["Ana Diaz"])
    drafts, _ = D.make(rows, papers, TEMPLATE, "January 5", "https://e.org")
    D.write_csv(tmp_path / "d.csv", drafts)
    assert D.export(tmp_path / "d.csv", tmp_path / "s.csv") == (0, [])
    drafts[0]["approved"] = "yes"
    D.write_csv(tmp_path / "d.csv", drafts)
    assert D.export(tmp_path / "d.csv", tmp_path / "s.csv") == (1, [])


def test_compare():
    got = C.compare([row("Tomas Novak", "t@x"), row("B B")], [row("Tomáš Novák", "t@x"), row("B B", "b@x")])
    assert [g[1] for g in got] == ["same", "missed"]


def test_cli_does_not_overwrite_approvals(tmp_path):
    out = tmp_path / "d"
    (tmp_path / "d.csv").write_text("keep")
    assert cli.main(["draft", "-o", str(out)]) == 1
    assert (tmp_path / "d.csv").read_text() == "keep"
