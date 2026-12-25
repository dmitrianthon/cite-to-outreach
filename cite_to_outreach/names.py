"""Name handling and matching printed emails to authors."""
import re
import unicodedata


def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def key(name):
    return " ".join(re.findall(r"[a-z]+", fold(name)))


def first_name(name):
    return name.split()[0]


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}")
GROUP = re.compile(r"[{(]([\w.+\-,;| ]+)[})]\s*@\s*([\w-]+(?:\.[\w-]+)+)")


def find_emails(text):
    """Emails printed in the text, including the {a,b}@site.edu shorthand."""
    out = []
    for m in GROUP.finditer(text):
        out += [f"{u}@{m.group(2)}" for u in re.split(r"[,;|\s]+", m.group(1)) if u]
    out += EMAIL.findall(GROUP.sub(" ", text))
    return list(dict.fromkeys(e.rstrip(".").lower() for e in out))


def _score(name, email):
    local = re.sub(r"\d+", "", fold(email.split("@")[0]))
    flat = re.sub(r"[^a-z]", "", local)
    parts = fold(name).split()
    first = re.sub(r"[^a-z]", "", parts[0])
    last = re.sub(r"[^a-z]", "", parts[-1])
    if flat in (first, last):
        return 3
    has_last = flat.startswith(last) or flat.endswith(last)
    has_first = first in flat
    score = 2 * has_last + 2 * has_first
    if has_last and not has_first:
        rest = flat[: -len(last)] if flat.endswith(last) else flat[len(last):]
        score += rest.startswith(first[0])
        initials = "".join(p[0] for p in re.findall(r"[a-z]+", " ".join(parts[:-1])))
        score += len(initials) > 1 and rest == initials
    elif has_first and not has_last:
        score += flat.replace(first, "", 1) == last[0]
    return score


def match_emails(authors, emails):
    """Map author -> email only where one author is clearly the best fit.

    Returns (matches, leftovers). Leftovers are reported, never assigned.
    """
    matches, left = {}, []
    for e in emails:
        ranked = sorted(((_score(a, e), a) for a in authors), reverse=True)
        clear = ranked and ranked[0][0] >= 3 and (len(ranked) == 1 or ranked[0][0] > ranked[1][0])
        if clear and ranked[0][1] not in matches:
            matches[ranked[0][1]] = e
        else:
            left.append(e)
    return matches, left
