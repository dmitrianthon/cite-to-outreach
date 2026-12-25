# cite-to-outreach

Turns the arXiv papers cited in a blog post into a contact list and one reviewed email draft per researcher. It never sends email.

![Researcher outreach workflow](cite-to-outreach-workflow.png)

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env    # add your OpenAlex key
pytest
```

## Use

```bash
cite-to-outreach extract blog.md          # or a URL. Writes data/papers.csv
cite-to-outreach enrich                   # writes data/contacts.csv
cite-to-outreach draft --date "January 5" --link "https://..."
```

1. After `extract`, read `context` in `data/papers.csv` (where the post cites each paper). You can fill in `how_cited` with one full sentence, which goes into the email.
2. After `enrich`, fill the gaps in `data/contacts.csv` by hand. Adding "Confirm before writing" or "Moved" to Notes flags that person in the drafts.
3. Read `data/drafts.md`. In `data/drafts.csv`, put `yes` in `approved` for each one you want to send.
4. `cite-to-outreach export` writes the approved drafts to `data/send.csv` and holds back any that still have a placeholder such as `[DATE]` or `[LINK]`.

To write your own email, copy `templates/before_launch.md` to `data/my-template.md`, fill in the brackets, and pass `--template data/my-template.md`. It stays out of git there.

Already have a contact list? Skip `enrich` and pass it in: `draft --contacts my-list.csv`.
To check the tool against a list made by hand: `cite-to-outreach compare data/contacts.csv my-list.csv`.

## Rules it follows

- **Emails:** taken only from the paper's first two pages or a public ORCID record, with the source in Notes. An email that doesn't clearly belong to one author is listed as unmatched, not assigned.
- **Recipients:** two per paper by default: the first author, then the corresponding or last author, then others if those have no email. Change it with `--per-paper` (0 for all). Someone on several papers gets one email.
- **Private data:** everything in `data/`, `.env` and `.cache/` is ignored by git. GitHub's web upload doesn't apply those rules, so never drag in a folder you've already used.

## Limits

- arXiv papers only.
- It doesn't read personal homepages, so new jobs and addresses there need a manual check.
- PDF text can be messy, so some printed emails will be missed.

## License

MIT
