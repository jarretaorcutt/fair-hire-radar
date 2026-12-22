"""Offline regression checks for the weekly publication process."""
import datetime as dt
import json
import tempfile
import unittest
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

    def test_expired_posting_with_old_quote(self):
        listing = {"quote": self.quote, "evidence_url": "https://example.org/", "evidence_type": "job_posting"}
        html = "This job has expired. " + self.quote
        with patch.object(checker, "fetch", return_value=(200, html, "text/html")):
            self.assertEqual(checker.check_listing(listing)[1], "gone")

    def test_past_is_separate_from_temporary_failure(self):
        for result, status in [("gone", "past"), ("words_missing", "past"), ("ok", "ok"),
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
            def run(code, day):
                with patch.object(checker, "TODAY", day), patch.object(checker, "fetch",
                        return_value=(code, "Hiring locally", "text/html")):
                    checker.main()
                return json.loads((data / "checks.json").read_text(encoding="utf-8"))["FCE-0001"]
            self.assertIn("archived_since", run(404, "2026-12-21"))
            self.assertIn("archived_since", run(403, "2026-12-22"))
            self.assertEqual(run(403, "2026-12-22")["blocked_weeks"], 1)
            self.assertEqual(run(403, "2026-12-29")["blocked_weeks"], 2)
            self.assertNotIn("archived_since", run(200, "2027-01-04"))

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
