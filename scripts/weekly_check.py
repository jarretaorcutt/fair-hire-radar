"""Reopen each public source and look for the full recorded quote.

Run python scripts/weekly_check.py before the build. Save attempts and source
availability separately from content reviews. The weekly Action opens an issue
for changed sources, expired postings or repeated access problems.

How the checker behaves:
- It names itself (FairHireRadarBot), follows each site's robots.txt (RFC 9309)
  and waits between visits to the same site.
- It retries only short-lived errors (timeouts, 408, 429, 5xx), honouring
  Retry-After. A 403 or 404 is never retried.
- It reads PDF text itself when pypdf is installed. A PDF can only confirm a
  quote here, never count as a miss, because PDF text can come out garbled.
- A page it can't open or read is no evidence either way. Some sites answer
  bots with 404 or 403 on every page, so a 404 only counts as "gone" when the
  same site's home page opens for the checker; otherwise it is "blocked".
- When it reads a page and the quote is missing, that is one miss. A source
  moves to past evidence after misses in two weekly checks in a row (a week
  with no miss, or no check, starts the count again), or at once when a job
  posting says it has expired and the quote is gone. A posting that shows an
  expiry notice but still carries the quote counts as one miss, because the
  notice may belong to another job on the same page.
"""
import concurrent.futures as cf, csv, datetime as dt, email.utils, html, json, random, re, threading, time, unicodedata
import urllib.error, urllib.request, urllib.robotparser
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
BOT = "FairHireRadarBot"
UA = f"{BOT}/1.0 (+https://fair-hire-radar.netlify.app/how.html)"
TODAY = dt.date.today().isoformat()
ROBOTS = -1            # status recorded when a site's robots.txt asks bots not to fetch the page
RETRY = {0, 408, 429, 500, 502, 503, 504}
ATTEMPTS = 3
PACE = 1.5             # seconds between requests to the same site
MISSES_TO_PAST = 2
MISS = ("gone", "words_missing", "expired", "expired_notice")
EXPIRED = ("this job has expired", "this posting has expired", "this position has been filled",
           "this job is no longer available", "this posting is no longer available")

_guard = threading.Lock()
_host_locks, _host_last, _robots, _home = {}, {}, {}, {}


def norm(s):
    s = html.unescape(s).lower()
    s = s.translate(str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u00a0": " "}))
    return re.sub(r"[^\w']+|_+", " ", s).strip()


def text_of(raw):
    raw = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
    return norm(re.sub(r"(?s)<[^>]+>", " ", raw))


def has_quote(q, page):
    return bool(q) and (" " + q + " ") in (" " + page + " ")


def pdf_text(data):
    """Text of a PDF, or "" if pypdf is missing or the file can't be read."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    try:
        return "\n".join((p.extract_text() or "") for p in PdfReader(BytesIO(data)).pages[:300])
    except Exception:
        return ""


def pdf_variants(text):
    """The PDF text as is and with words re-joined across hyphenated line breaks."""
    t = unicodedata.normalize("NFKC", text)
    return {norm(t), norm(re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t))}


def _lock_for(host):
    with _guard:
        return _host_locks.setdefault(host, threading.Lock())


def _wait_turn(host):
    wait = _host_last.get(host, 0) + PACE - time.monotonic()
    if wait > 0:
        time.sleep(wait)


def _retry_delay(attempt, retry_after):
    """Seconds to wait before the next try, or None to stop (the site asked for more than a minute)."""
    floor = 0.0
    if retry_after:
        retry_after = retry_after.strip()
        if retry_after.isdigit():
            floor = float(retry_after)
        else:
            try:
                floor = (email.utils.parsedate_to_datetime(retry_after) - dt.datetime.now(dt.timezone.utc)).total_seconds()
            except (TypeError, ValueError):
                floor = 0.0
    if floor > 60:
        return None
    return max(floor, random.uniform(0, min(30, 2 * 2 ** attempt)))  # bounded backoff with full jitter


def _get(url, host, want_body=True, limit=3_000_000):
    """One polite GET with retries for short-lived errors. Returns (status, body, content type, raw bytes)."""
    for attempt in range(ATTEMPTS):
        _wait_turn(host)
        req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                   "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8"})
        after = None
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                ctype = r.headers.get("Content-Type", "")
                if not want_body:
                    return r.status, "", ctype, b""
                if "pdf" in ctype.lower():
                    return r.status, "", ctype, r.read(25_000_000)
                return r.status, r.read(limit).decode("utf-8", "replace"), ctype, b""
        except urllib.error.HTTPError as e:
            code, after = e.code, e.headers.get("Retry-After") if e.headers else None
        except Exception:
            code = 0
        finally:
            _host_last[host] = time.monotonic()
        if code not in RETRY or attempt == ATTEMPTS - 1:
            return code, "", "", b""
        delay = _retry_delay(attempt, after)
        if delay is None:
            return code, "", "", b""
        time.sleep(delay)


def _robots_rules(parts, host):
    """True (all allowed), False (all disallowed) or a parser, per RFC 9309."""
    origin = urlunsplit((parts.scheme, parts.netloc, "", "", ""))
    if origin not in _robots:
        code, body, _, _ = _get(origin + "/robots.txt", host, limit=500_000)
        if code == 200:
            rp = urllib.robotparser.RobotFileParser()
            rp.parse(body.splitlines())
            _robots[origin] = rp
        else:
            # 4xx (including 401/403): no usable rules, so everything is allowed.
            # 5xx or no answer: the site can't say, so assume it asks bots to stay away.
            _robots[origin] = 400 <= code < 500
    return _robots[origin]


def robots_allow(url):
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    with _lock_for(host):
        rules = _robots_rules(parts, host)
    return rules if isinstance(rules, bool) else rules.can_fetch(BOT, url)


def site_turns_bots_away(url):
    """True when the site's home page doesn't open for the checker either (a block, not a missing page)."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    home = urlunsplit((parts.scheme, parts.netloc, "/", "", ""))
    if not robots_allow(home):
        return True
    with _lock_for(host):
        if home not in _home:
            _home[home] = _get(home, host, want_body=False)[0]
    return _home[home] != 200


def link_status(url):
    code = fetch(url, want_body=False)[0]
    return "blocked" if code in (404, 410) and site_turns_bots_away(url) else code


def fetch(url, want_body=True):
    """(status, text, content type). For a PDF the text is its extracted text, "" if unreadable."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if not robots_allow(url):
        return ROBOTS, "", ""
    with _lock_for(host):
        code, body, ctype, raw = _get(url, host, want_body)
    if raw:
        body = pdf_text(raw)
    return code, body, ctype


def check_listing(r):
    code, body, ctype = fetch(r["evidence_url"])
    if code in (404, 410):
        return (r, "blocked", code) if site_turns_bots_away(r["evidence_url"]) else (r, "gone", code)
    if code != 200:
        return r, "blocked", code
    q = norm(r["quote"])
    if "pdf" in ctype.lower():
        # PDF text can come out garbled, so a PDF only ever confirms here; anything else is left for another check.
        return r, ("ok" if any(has_quote(q, v) for v in pdf_variants(body)) else "pdf"), code
    page = text_of(body)
    expired = r.get("evidence_type") == "job_posting" and any(marker in page for marker in EXPIRED)
    if has_quote(q, page):
        # An expiry notice next to the quote may be about another job on the page: one miss, not a move.
        return r, ("expired_notice" if expired else "ok"), code
    if expired:
        return r, "expired", code
    if len(page.split()) < 250:
        return r, "thin", code  # page builds its text with JavaScript; a browser or AI confirms these
    return r, "words_missing", code


def _days_since(last):
    return (dt.date.fromisoformat(TODAY) - dt.date.fromisoformat(last)).days


def _new_week(last):
    return not last or _days_since(last) >= 6


def _week_after(last):
    """The last miss came from the previous weekly check (6-10 days ago, allowing for a late timer)."""
    return bool(last) and 6 <= _days_since(last) <= 10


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
        codes = dict(zip(urls, ex.map(link_status, urls)))
    tally, problems, blocked = {}, [], []
    for r, result, code in results:
        c = checks.setdefault(r["ledger_id"], {})
        new_week = _new_week(c.get("last_counted", c.get("last_try")))  # a hand run in the same week must not count again
        c["last_try"], c["last_result"] = TODAY, result
        tally[result] = tally.get(result, 0) + 1
        if result == "ok":
            for k in ("archived_since", "misses", "last_miss"):
                c.pop(k, None)
            if r["verdict"] == "HISTORICAL":
                problems.append((r, "past source reappeared, review in context before restoring"))
            c["last_ok"], c["blocked_weeks"] = TODAY, 0
        elif result in ("blocked", "pdf", "thin"):
            if new_week or not c.get("blocked_weeks"):
                c["last_counted"] = TODAY
                c["blocked_weeks"] = c.get("blocked_weeks", 0) + 1
            if r["verdict"] == "HISTORICAL" or c.get("archived_since"):
                continue
            why = {"blocked": "the site's robots.txt asks bots not to check it" if code == ROBOTS else
                   f"the site turns bots away (HTTP {code} here and on its home page)" if code in (404, 410) else
                   f"could not open (HTTP {code})",
                   "pdf": "PDF text didn't show the quote, confirm by hand or with AI",
                   "thin": "short or dynamic page, check in a browser"}[result]
            (problems if c["blocked_weeks"] >= 3 else blocked).append((r, f"{why}, {c['blocked_weeks']} week(s) running"))
        else:  # the page was read and the words weren't there
            c["blocked_weeks"] = 0
            if _new_week(c.get("last_miss")):
                # Only back-to-back weekly misses add up; a gap (no check, or a check that couldn't read
                # the page) starts the count again.
                running = c.get("misses", 0) if _week_after(c.get("last_miss")) else 0
                c["misses"], c["last_miss"] = running + 1, TODAY
            if r["verdict"] == "VERIFIED" and (result == "expired" or c["misses"] >= MISSES_TO_PAST):
                c.setdefault("archived_since", TODAY)
            if r["verdict"] == "HISTORICAL" or (c.get("archived_since") and c["archived_since"] != TODAY):
                continue
            what = {"gone": "page missing", "expired": "job posting says it has expired",
                    "expired_notice": "job posting shows an expiry notice, though the quote is still there",
                    "words_missing": "source quote was not found"}[result]
            if c.get("archived_since"):
                what += ", moved to past evidence"
            elif r["verdict"] == "VERIFIED":
                what += ", first miss (moves to past evidence if next week's check misses it too)"
            problems.append((r, what))
    # Availability and content review are separate. Never advance a review date here.
    lp = ROOT / "data/link_checks.json"
    prior = json.loads(lp.read_text(encoding="utf-8")) if lp.exists() else {}
    availability, dead_links = {}, []
    for url, status in codes.items():
        old = prior.get(url, {})
        if status == ROBOTS or status in ("blocked", 401, 403, 429):
            # The checker was turned away: no evidence the link is dead, so it never starts a failure clock.
            availability[url] = {"attempt": TODAY, "status": "robots.txt" if status == ROBOTS else status}
            continue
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
        out += [f"- [ ] Resource or policy link needs review in {c} (HTTP {status}): {r['name']} {r['url']}" for c, r, status in dead_links]
        if blocked:
            out += ["", f"<details><summary>{len(blocked)} page(s) blocked automated visits this week (not a problem yet)</summary>", ""]
            out += [f"- {r['ledger_id']}: {why}" for r, why in blocked] + ["", "</details>"]
        pp.write_text("\n".join(out) + "\n", encoding="utf-8")
    elif pp.exists():
        pp.unlink()
    print(f"Checked {len(rows)} listings: {tally}. {len(problems)} problem(s), {len(dead_links)} resource link(s) to review, {len(blocked)} blocked this week.")


if __name__ == "__main__":
    main()
