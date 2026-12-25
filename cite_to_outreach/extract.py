"""Find arXiv citations in a blog post."""
import html
import re

ARXIV = re.compile(r"(?:arxiv\.org/(?:abs|pdf|html)/|arxiv:\s*)(\d{4}\.\d{4,5})(?:v\d+)?", re.I)


def arxiv_id(text):
    m = ARXIV.search(text or "")
    return m.group(1) if m else ""


def _plain(text):
    # Keep link targets, then drop tags, so <a href="arxiv..."> still counts.
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    text = re.sub(r'(?is)<a\b[^>]*?href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', r"\2 (\1)", text)
    text = re.sub(r"(?i)</(p|li|h\d|div)>|<br\s*/?>", "\n", text)
    return html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", text))


def extract(text):
    """Return one row per paper, with the sentence of each mention."""
    papers = {}
    for line in _plain(text).splitlines():
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z\[])", line):
            for pid in ARXIV.findall(sentence):
                seen = papers.setdefault(pid, [])
                s = " ".join(sentence.split())
                if s not in seen:
                    seen.append(s)
    return [
        {"paper": f"https://arxiv.org/abs/{pid}", "title": "", "how_cited": "", "context": " | ".join(c)}
        for pid, c in papers.items()
    ]
