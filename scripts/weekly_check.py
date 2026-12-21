"""Reopen each public source and look for the full recorded quote.

Run python scripts/weekly_check.py before the build. Save attempts and source
availability separately from content reviews. The weekly Action opens an issue
for changed sources, expired postings or repeated access problems.
"""
import concurrent.futures as cf, csv, datetime as dt, html, json, re, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TODAY = dt.date.today().isoformat()


def norm(s):
    s = html.unescape(s).lower()
    s = s.translate(str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u00a0": " "}))
    return re.sub(r"[^\w']+|_+", " ", s).strip()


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
    page = text_of(body)
    if r.get("evidence_type") == "job_posting" and any(marker in page for marker in (
            "this job has expired", "this posting has expired", "this position has been filled",
            "this job is no longer available", "this posting is no longer available")):
        return r, "gone", code
    if q and (" " + q + " ") in (" " + page + " "):
        return r, "ok", code
    if len(page.split()) < 250:
        return r, "thin", code  # page builds its text with JavaScript; a browser or AI confirms these
    return r, "words_missing", code


def main():
    with (ROOT / "data/employers.csv").open(encoding="utf-8", newline="") as ledger:
        rows = [r for r in csv.DictReader(ledger) if r["verdict"] in ("VERIFIED", "WEAK", "HISTORICAL")]
    cp = ROOT / "data/checks.json"
    checks = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    info = json.loads((ROOT / "data/state_resources.json").read_text(encoding="utf-8"))
    res = info["states"]
    with cf.ThreadPoolExecutor(10) as ex:
        results = list(ex.map(check_listing, rows))
        links = [(c, r) for c, s in res.items() for r in s["resources"]]
        def add_source(code, law):
            if law and law.get("source_url"):
                links.append((code, {"url": law["source_url"], "name": law.get("place", "Policy source")}))
        for code, state in res.items():
            law = state.get("fair_chance_law") or {}
            add_source(code, law)
            for local in law.get("local", []):
                add_source(code, local)
        for key in ("federal_fair_chance", "clean_slate"):
            add_source("US", info.get(key))
        links.append(("US", {"name": "Federal bonding", "url": "https://bonds4jobs.com/"}))
        urls = sorted({r["url"] for _, r in links})
        codes = dict(zip(urls, ex.map(lambda u: fetch(u)[0], urls)))
    tally, problems, blocked = {}, [], []
    for r, result, code in results:
        c = checks.setdefault(r["ledger_id"], {})
        prev = c.get("last_counted", c.get("last_try"))  # a hand run in the same week must not count as another week
        new_week = not prev or (dt.date.fromisoformat(TODAY) - dt.date.fromisoformat(prev)).days >= 6
        c["last_try"], c["last_result"] = TODAY, result
        tally[result] = tally.get(result, 0) + 1
        if result in ("gone", "words_missing") and r["verdict"] == "VERIFIED":
            c.setdefault("archived_since", TODAY)
        if result == "ok":
            c.pop("archived_since", None)
            if r["verdict"] == "HISTORICAL":
                problems.append((r, "past source reappeared, review in context before restoring"))
            c["last_ok"], c["blocked_weeks"] = TODAY, 0
        elif result in ("blocked", "pdf", "thin"):
            if new_week or not c.get("blocked_weeks"):
                c["last_counted"] = TODAY
                c["blocked_weeks"] = c.get("blocked_weeks", 0) + 1
            if r["verdict"] == "HISTORICAL" or c.get("archived_since"):
                continue
            why = {"blocked": f"could not open (HTTP {code})", "pdf": "PDF, confirm by hand or with AI", "thin": "short or dynamic page, check in a browser"}[result]
            (problems if c["blocked_weeks"] >= 3 else blocked).append((r, f"{why}, {c['blocked_weeks']} week(s) running"))
        else:
            c["blocked_weeks"] = 0
            if r["verdict"] == "HISTORICAL" or (c.get("archived_since") and c["archived_since"] != TODAY):
                continue
            problems.append((r, "page missing or posting expired" if result == "gone" else "source quote was not found"))
    # Availability and content review are separate. Never advance a review date here.
    lp = ROOT / "data/link_checks.json"
    prior = json.loads(lp.read_text(encoding="utf-8")) if lp.exists() else {}
    availability, dead_links = {}, []
    for url, status in codes.items():
        old = prior.get(url, {})
        entry = {"attempt": TODAY, "status": status}
        if status != 200:
            entry["failed_since"] = old.get("failed_since", TODAY)
        availability[url] = entry
    for code, link in links:
        entry = availability[link["url"]]
        if entry["status"] in (404, 410) or (entry.get("failed_since") and
                (dt.date.fromisoformat(TODAY) - dt.date.fromisoformat(entry["failed_since"])).days >= 14):
            dead_links.append((code, link, entry["status"]))
    lp.write_text(json.dumps(availability, indent=1) + "\n", encoding="utf-8")
    cp.write_text(json.dumps(dict(sorted(checks.items())), indent=1) + "\n", encoding="utf-8")
    pp = ROOT / "data/weekly_problems.md"
    if problems or dead_links:
        out = [f"Weekly check {TODAY}: {len(problems)} listing(s) and {len(dead_links)} resource link(s) need a look.", "",
               "For each listing: open the proof link. If the employer still says it hires people with records, update the quote "
               "and evidence in data/employers.csv. Retain past evidence as HISTORICAL. Use WEAK for uncertain leads. Never delete past leads. Then run python scripts/build.py.", ""]
        out += [f"- [ ] {r['ledger_id']} ({r['state']}): {why}." for r, why in problems]
        out += [f"- [ ] Resource or policy link needs review in {c} (HTTP {code}): {r['name']} {r['url']}" for c, r, _ in dead_links]
        if blocked:
            out += ["", f"<details><summary>{len(blocked)} page(s) blocked automated visits this week (not a problem yet)</summary>", ""]
            out += [f"- {r['ledger_id']}: {why}" for r, why in blocked] + ["", "</details>"]
        pp.write_text("\n".join(out) + "\n", encoding="utf-8")
    elif pp.exists():
        pp.unlink()
    print(f"Checked {len(rows)} listings: {tally}. {len(problems)} problem(s), {len(dead_links)} resource link(s) to review, {len(blocked)} blocked this week.")


if __name__ == "__main__":
    main()
