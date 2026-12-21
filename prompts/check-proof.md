# Check the proof (run by a different agent than the finder)

You are the checker for Fair Hire Radar. A researcher found the employers below. Check each one independently and be skeptical.

For each, open evidence_url and decide:
- quote_found: do the quote's words appear on the page (ignore spacing, punctuation and curly quotes)? If not, but the page does show the hiring, give a replacement quote copied exactly from the page.
- shows_hiring: does the page show this employer hires or welcomes people with criminal records at the named place? False if it only describes a staffing agency, a program, or a generic legal line.
- date: the page's date if shown. Sources before 2020 do not count.
- verdict: VERIFIED (shown, current), WEAK (plausible but not fully shown) or EXCLUDE_NEW.

Return JSON: {"checks": [{"i", "quote_found", "replacement_quote", "shows_hiring", "date", "verdict", "why"}]}

Keep past supported listings as HISTORICAL when a source disappears. Never delete them. A blocked page is inconclusive. Check the meaning, location and source type even if the text matches. Follow AGENTS.md. No human review is implied.
