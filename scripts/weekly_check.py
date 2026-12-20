"""Weekly check: re-open every proof link and confirm the employer's words are still on the page.

    python scripts/weekly_check.py

Updates data/checks.json (last time each listing's words were found). Writes data/weekly_problems.md
when something needs a person or an AI to look: the words are gone, or the page is gone. The weekly
GitHub Action turns that file into an issue, which notifies the repo owner.

Pages that block automated visits (403, 429, timeouts) are listed as "could not open" but do not
count as problems on their own; three weeks in a row of that does. Standard library only.
"""
import concurrent.futures as cf, csv, datetime as dt, html, json, re, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TODAY = dt.date.today().isoformat()


def norm(s):
    s = html.unescape(s).lower()
    s = s.translate(str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u00a0": " "}))
    return re.sub(r"[^a-z0-9']+", " ", s).strip()


def text_of(raw):
    raw = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
    return norm(re.sub(r"(?s)<[^>]+>", " ", raw))


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read(3_000_000)
            ctype = r.headers.get("Content-Type", "")
            return r.status, body.decode("utf-8", "replace") if "pdf" not in ctype else "", ctype
    except urllib.error.HTTPError as e:
        return e.code, "", ""
    except Exception:
        return 0, "", ""


def check_listing(r):
    code, body, ctype = fetch(r["evidence_url"])
    if code in (404, 410):
        return r, "gone", code
    if code != 200:
        return r, "blocked", code
    if "pdf" in ctype:
        return r, "pdf", code  # PDF text is not checked here; an AI or person confirms these
    q = norm(r["quote"])
    words = q.split()
    page = text_of(body)
    if q and q in page:
        return r, "ok", code
    if len(words) >= 8 and " ".join(words[:8]) in page and " ".join(words[-8:]) in page:
        return r, "ok", code
    if len(page.split()) < 250:
        return r, "thin", code  # page builds its text with JavaScript; a browser or AI confirms these
    return r, "words_missing", code


def main():
    rows = [r for r in csv.DictReader((ROOT / "data/employers.csv").open(encoding="utf-8", newline="")) if r["verdict"] in ("VERIFIED", "WEAK")]
    cp = ROOT / "data/checks.json"
    checks = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    res = json.loads((ROOT / "data/state_resources.json").read_text(encoding="utf-8"))["states"]
    with cf.ThreadPoolExecutor(10) as ex:
        results = list(ex.map(check_listing, rows))
        links = [(c, r) for c, s in res.items() for r in s["resources"]]
        link_codes = list(ex.map(lambda cr: fetch(cr[1]["url"])[0], links))
    tally, problems, blocked = {}, [], []
    for r, result, code in results:
        c = checks.setdefault(r["ledger_id"], {})
        prev = c.get("last_try")  # a hand run in the same week must not count as another week
        new_week = not prev or (dt.date.fromisoformat(TODAY) - dt.date.fromisoformat(prev)).days >= 6
        c["last_try"], c["last_result"] = TODAY, result
        tally[result] = tally.get(result, 0) + 1
        if result == "ok":
            c["last_ok"], c["blocked_weeks"] = TODAY, 0
        elif result in ("blocked", "pdf", "thin"):
            if new_week or not c.get("blocked_weeks"):
                c["blocked_weeks"] = c.get("blocked_weeks", 0) + 1
            why = {"blocked": f"could not open (HTTP {code})", "pdf": "PDF, confirm by hand or with AI", "thin": "page loads its text with JavaScript, confirm in a browser or with AI"}[result]
            (problems if c["blocked_weeks"] >= 3 else blocked).append((r, f"{why}, {c['blocked_weeks']} week(s) running"))
        else:
            problems.append((r, "page is gone" if result == "gone" else "the employer's words are no longer on the page"))
    dead_links = [(c, r, code) for (c, r), code in zip(links, link_codes) if code in (404, 410)]
    cp.write_text(json.dumps(dict(sorted(checks.items())), indent=1) + "\n", encoding="utf-8")
    pp = ROOT / "data/weekly_problems.md"
    if problems or dead_links:
        out = [f"Weekly check {TODAY}: {len(problems)} listing(s) and {len(dead_links)} resource link(s) need a look.", "",
               "For each listing: open the proof link. If the employer still says it hires people with records, update the quote "
               "and evidence in data/employers.csv. If not, change its verdict to WEAK or NOT_FOUND. Then run python scripts/build.py.", ""]
        out += [f"- [ ] {r['ledger_id']} {r['employer']} ({r['state']}): {why}. {r['evidence_url']}" for r, why in problems]
        out += [f"- [ ] Resource link gone in {c}: {r['name']} {r['url']}" for c, r, _ in dead_links]
        if blocked:
            out += ["", f"<details><summary>{len(blocked)} page(s) blocked automated visits this week (not a problem yet)</summary>", ""]
            out += [f"- {r['ledger_id']} {r['employer']}: {why}" for r, why in blocked] + ["", "</details>"]
        pp.write_text("\n".join(out) + "\n", encoding="utf-8")
    elif pp.exists():
        pp.unlink()
    print(f"Checked {len(rows)} listings: {tally}. {len(problems)} problem(s), {len(dead_links)} dead resource link(s), {len(blocked)} blocked this week.")


if __name__ == "__main__":
    main()
