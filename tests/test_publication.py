"""Offline regression checks for the weekly publication process."""
import datetime as dt
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts import build, weekly_check as checker
from mcp import server


class EvidenceTests(unittest.TestCase):
    today = dt.date(2026, 12, 21)
    row = {"verdict": "VERIFIED", "our_check_date": "2026-12-19"}
    quote = ("Our published hiring policy says that our stores welcome applicants "
             "with past convictions for a wide range of jobs in this area")

    def test_full_quote(self):
        listing = {"quote": self.quote, "evidence_url": "https://example.org/"}
        for text, expected in [(self.quote.replace("stores", "<b>stores</b>"), "ok"),
                               (self.quote.replace("welcome", "do not welcome") + " text" * 300, "words_missing")]:
            with patch.object(checker, "fetch", return_value=(200, text, "text/html")):
                self.assertEqual(checker.check_listing(listing)[1], expected)

    def test_source_date(self):
        for raw, iso, words in [("2014", "2014", "2014"), ("2019-10", "2019-10", "October 2019"),
                                ("2019-10-03", "2019-10-03", "October 3, 2019"), ("July 15, 2025", "2025-07-15", "July 15, 2025"),
                                ("Nov 30, 2026", "2026-11-30", "November 30, 2026"), ("Fall 2025", "2025", "2025"),
                                ("2026-02-26 (dated news item listed on the page)", "2026-02-26", "February 26, 2026"),
                                ("2025-2026", "2025", "2025"), ("Spring 2024 to 2026", "2024", "2024"), ("", "", ""), ("\u00a9 2003-2026", "", ""),
                                ("2026 (site footer)", "", ""), ("2026 (copyright footer only)", "", "")]:
            self.assertEqual(build.source_date(raw), (iso, words), raw)
        self.assertEqual(build.source_words({"source_date": "2014"}), "Source from 2014")
        self.assertEqual(build.source_words({"source_date": ""}), "Source date not listed")

    def test_expired_posting(self):
        listing = {"quote": self.quote, "evidence_url": "https://example.org/", "evidence_type": "job_posting"}
        for text, expected in [("This job has expired. " + self.quote, "expired_notice"),  # notice may be another job's
                               ("This job has expired. " + "Other words " * 300, "expired"),
                               ("This position has been filled. " + self.quote, "expired_notice")]:
            with patch.object(checker, "fetch", return_value=(200, text, "text/html")):
                self.assertEqual(checker.check_listing(listing)[1], expected)
        with patch.object(checker, "fetch", return_value=(200, "This job has expired. " + self.quote, "text/html")):
            self.assertEqual(checker.check_listing(dict(listing, evidence_type="news"))[1], "ok")

    def test_pdf_only_confirms(self):
        listing = {"quote": self.quote, "evidence_url": "https://example.org/p.pdf"}
        hyphenated = self.quote.replace("convictions", "con-\nvictions").replace("fi", "\ufb01")
        for text, expected in [(hyphenated, "ok"), ("Unrelated text " * 400, "pdf"), ("", "pdf")]:
            with patch.object(checker, "fetch", return_value=(200, text, "application/pdf")):
                self.assertEqual(checker.check_listing(listing)[1], expected)

    def test_robots_txt(self):
        rules = "User-agent: FairHireRadarBot\nDisallow: /private\n\nUser-agent: *\nDisallow: /\n"
        cases = [((200, rules, "text/plain", b""), "https://a.example/private/x", False),
                 ((200, rules, "text/plain", b""), "https://a.example/jobs", True),
                 ((403, "", "", b""), "https://b.example/jobs", True),
                 ((404, "", "", b""), "https://c.example/jobs", True),
                 ((503, "", "", b""), "https://d.example/jobs", False)]
        for answer, url, allowed in cases:
            with patch.object(checker, "_get", return_value=answer):
                self.assertEqual(checker.robots_allow(url), allowed, url)
        with patch.object(checker, "robots_allow", return_value=False):
            self.assertEqual(checker.check_listing({"quote": self.quote, "evidence_url": "https://e.example/"})[1:],
                             ("blocked", checker.ROBOTS))

    def test_404_from_a_site_that_turns_bots_away(self):
        listing = {"quote": self.quote, "evidence_url": "https://h.example/page"}
        with patch.object(checker, "fetch", return_value=(404, "", "")), \
                patch.object(checker, "robots_allow", return_value=True):
            with patch.object(checker, "_get", return_value=(404, "", "", b"")):  # home page refused too
                self.assertEqual(checker.check_listing(listing)[1], "blocked")
            with patch.object(checker, "_get", return_value=(200, "", "text/html", b"")):
                listing["evidence_url"] = "https://i.example/page"  # home page opens: the page is really gone
                self.assertEqual(checker.check_listing(listing)[1], "gone")

    def test_retries_only_short_lived_errors(self):
        class Page:
            status, headers = 200, {"Content-Type": "text/html"}
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n): return b"hello"
        def answers(*codes):
            it = iter(codes)
            def urlopen(req, timeout):
                self.assertTrue(req.get_header("User-agent").startswith("FairHireRadarBot/"))
                code = next(it)
                if code == 200:
                    return Page()
                raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)
            return urlopen
        with patch.object(checker.time, "sleep"):
            for codes, expected, calls in [((503, 503, 200), 200, 3), ((403, 200), 403, 1), ((429, 429, 429), 429, 3)]:
                opener = answers(*codes)
                with patch.object(checker.urllib.request, "urlopen", side_effect=opener) as m:
                    self.assertEqual(checker._get("https://f.example/", "f.example")[0], expected)
                    self.assertEqual(m.call_count, calls)
            with patch.object(checker.urllib.request, "urlopen",
                              side_effect=urllib.error.HTTPError("u", 429, "x", {"Retry-After": "3600"}, None)) as m:
                self.assertEqual(checker._get("https://g.example/", "g.example")[0], 429)
                self.assertEqual(m.call_count, 1)  # asked to wait an hour: stop, don't hammer

    def test_past_is_separate_from_temporary_failure(self):
        for result, status in [("gone", "weak"), ("words_missing", "weak"), ("expired", "weak"), ("expired_notice", "weak"), ("ok", "ok"),
                               ("blocked", "ok"), ("thin", "ok"), ("pdf", "ok")]:
            check = {"last_ok": "2026-12-19", "last_result": result, "last_try": "2026-12-21"}
            self.assertEqual(build.source_status(self.row, check, self.today), status)
        # A same-day confirmation survives a later failed try; an old one does not.
        same_day = {"last_ok": "2026-12-21", "last_result": "blocked", "last_try": "2026-12-21"}
        self.assertEqual(build.source_status(self.row, same_day, self.today), "ok")
        old_row = dict(self.row, our_check_date="2026-11-20")
        for result in ("blocked", "thin", "pdf"):
            stale = {"last_ok": "2026-12-01", "last_result": result, "last_try": "2026-12-21"}
            self.assertEqual(build.source_status(old_row, stale, self.today), "weak")
        check["archived_since"] = "2026-12-20"
        self.assertEqual(build.source_status(self.row, check, self.today), "past")

    def test_explicit_verdict_wins(self):
        for verdict, status in [("HISTORICAL", "past"), ("WEAK", "weak")]:
            row = dict(self.row, verdict=verdict, strength="person_confirmed")
            self.assertEqual(build.source_status(row, {"last_result": "ok"}, self.today), status)
        self.assertEqual(build.source_status(self.row, {}, self.today + dt.timedelta(days=17)), "weak")

    def test_repeated_runs_and_restoration(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(checker, "ROOT", Path(temp)):
            data = Path(temp) / "data"
            data.mkdir()
            (data / "employers.csv").write_text(
                "ledger_id,state,employer,evidence_url,quote,verdict\n"
                "FCE-0001,nevada,Example,https://example.org/,Hiring locally,VERIFIED\n", encoding="utf-8")
            (data / "state_resources.json").write_text('{"states":{}}', encoding="utf-8")
            def run(code, day, text="Hiring locally"):
                with patch.object(checker, "TODAY", day), patch.object(checker, "fetch",
                        return_value=(code, text, "text/html")), \
                        patch.object(checker, "site_turns_bots_away", return_value=False):
                    checker.main()
                return json.loads((data / "checks.json").read_text(encoding="utf-8"))["FCE-0001"]
            first = run(404, "2026-12-21")  # one miss is not enough
            self.assertNotIn("archived_since", first)
            self.assertEqual(first["misses"], 1)
            self.assertEqual(run(404, "2026-12-22")["misses"], 1)  # a second run the same week doesn't count
            self.assertIn("archived_since", run(404, "2026-12-28"))  # missing two weeks running
            self.assertIn("archived_since", run(403, "2026-12-29"))
            self.assertEqual(run(403, "2026-12-29")["blocked_weeks"], 1)
            self.assertEqual(run(403, "2027-01-05")["blocked_weeks"], 2)
            back = run(200, "2027-01-12")
            self.assertNotIn("archived_since", back)
            self.assertNotIn("misses", back)
            self.assertEqual(run(404, "2027-01-19")["misses"], 1)
            self.assertEqual(run(403, "2027-01-26")["misses"], 1)  # a page that won't open adds no miss
            gap = run(200, "2027-02-02", text="Something else entirely " * 100)
            self.assertEqual(gap["misses"], 1)  # not back to back: the blocked week broke the run
            self.assertNotIn("archived_since", gap)
            self.assertIn("archived_since", run(200, "2027-02-10", text="Something else entirely " * 100))  # late timer
            self.assertEqual(run(200, "2027-02-17")["last_result"], "ok")
            self.assertEqual(run(404, "2027-02-24")["misses"], 1)
            self.assertNotIn("archived_since", run(404, "2027-03-10"))  # a week with no check at all

    def test_expired_posting_moves(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(checker, "ROOT", Path(temp)):
            data = Path(temp) / "data"
            data.mkdir()
            (data / "employers.csv").write_text(
                "ledger_id,state,employer,evidence_url,quote,verdict,evidence_type\n"
                "FCE-0001,nevada,Example,https://example.org/,Hiring locally,VERIFIED,job_posting\n", encoding="utf-8")
            (data / "state_resources.json").write_text('{"states":{}}', encoding="utf-8")
            def run(day, text):
                with patch.object(checker, "TODAY", day), patch.object(checker, "fetch",
                        return_value=(200, text, "text/html")):
                    checker.main()
                return json.loads((data / "checks.json").read_text(encoding="utf-8"))["FCE-0001"]
            notice = run("2026-12-21", "This job has expired. Hiring locally")  # quote still there: one miss
            self.assertEqual((notice["last_result"], notice["misses"]), ("expired_notice", 1))
            self.assertNotIn("archived_since", notice)
            self.assertIn("archived_since", run("2026-12-28", "This job has expired. Hiring locally"))
            self.assertNotIn("archived_since", run("2027-01-04", "Hiring locally"))  # back again: confirmed
            gone = run("2027-01-11", "This job has expired. Apply for other roles")  # quote gone: at once
            self.assertEqual((gone["last_result"], gone["archived_since"]), ("expired", "2027-01-11"))

    def test_source_links(self):
        with self.assertRaises(ValueError):
            build.web_link("file:///example")
        with self.assertRaises(ValueError):
            build.web_link("https://user:example@example.org/")


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feed = json.loads((build.ROOT / "data/feed.json").read_text(encoding="utf-8"))

    def test_counts_and_disclosure(self):
        build.validate_output(self.feed)
        self.assertEqual(len(self.feed["states"]), 51)
        self.assertFalse(self.feed["human_reviewed"])
        for st in self.feed["states"]:
            self.assertEqual({r["kind"] for r in st["resources"]}, set(build.RES_LABEL))
            page = (build.ROOT / "states" / build.SLUG[st["code"]] / "index.html").read_text(encoding="utf-8")
            self.assertIn('id="history"', page)
            self.assertNotIn("A federal tax credit employers can claim", page)
            for r in st["resources"]:
                self.assertIn("Reviewed " + r["checked"], page)

    def test_history_out_of_alerts(self):
        active = {e["page_url"] for e in self.feed["employers"] if e["status"] == "verified"}
        national = ET.parse(build.ROOT / "feed.xml")
        self.assertTrue({n.text for n in national.findall("{*}entry/{*}id")} <= active)
        self.assertTrue(all(e["status"] == "historical" for e in self.feed["history"]))
        self.assertFalse(any(e["status"] == "historical" for e in self.feed["employers"]))

    def test_mcp(self):
        with patch.object(server, "feed", return_value=self.feed):
            for e in self.feed["history"]:
                self.assertNotIn(e["page_url"], server.t_find({"state": e["state"]}))
                self.assertIn(e["page_url"], server.t_find({"state": e["state"], "history_only": True,
                                                              "keyword": e["employer"]}))
            self.assertIn("New York City", server.t_resources({"state": "NY"}))
            self.assertIn("Philadelphia", server.t_resources({"state": "PA"}))
            self.assertIn("offset=2", server.paginate(self.feed["employers"], {"limit": 2}, 50))
            for t in server.TOOLS:
                response = server.handle({"id": 1, "method": "tools/call",
                                          "params": {"name": t["name"], "arguments": {"state": "NV"}}})
                self.assertFalse(response["result"]["isError"])
                self.assertIn("No human", response["result"]["content"][0]["text"])
