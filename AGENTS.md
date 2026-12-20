# Instructions for AI agents working on this repo

This repo builds Fair Hire Radar, a static site of employers that have said in public they hire people with records. Keep it honest: every listing must quote the employer's own words, exactly, from a page you opened.

## Weekly update (run after the Monday GitHub Action, or on a schedule)

1. Read the newest open issue titled "Weekly check ...". For each listing in it, open the proof link.
   - Words still there in different form: update `quote`, `evidence_url`, `evidence_date` and `our_check_date` in `data/employers.csv`.
   - The employer no longer says it hires people with records: set `verdict` to `WEAK` (unsure) or `NOT_FOUND` (it's gone). Do not delete rows.
2. Look for new employers, starting with states that have the fewest verified listings (`python scripts/build.py` prints counts; `data/feed.json` has them per state). Search for the employer's own careers page, a fair chance hiring statement, or a news, government or program page naming it as a reentry employer partner.
3. Add a row only when you have opened the page and copied the words exactly. Fill `ledger_id` (next number, `FCE-0000` style), `state` (the state's slug, like `new-mexico`), `employer`, `where` (`Town, ST · what they do`, in your own words), `verdict` `VERIFIED`, `strength` `public_independent`, `evidence_type`, `evidence_url`, `quote`, `evidence_date`, `our_check_date` (today) and `next_check_due` (today + 90 days).
4. Run `python scripts/build.py`, check the state page you changed, commit with a short message, and close the issue with a note of what you did.

Never invent a quote, a link, or a law. Never mark a listing confirmed by a person (`person_confirmed`); only a person does that.

## Making a copy for another topic

Change `config.json` (name, web address, author), replace the two data files, and run the build. Wording on the state pages lives in `scripts/build.py` (look for `state_page`, `faq_items`, `NATIONAL` and `DISCLAIMER`). Keep a disclaimer on every page.
