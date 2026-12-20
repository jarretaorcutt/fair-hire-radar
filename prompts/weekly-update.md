# Weekly AI update

Run this after the Monday GitHub Action. The full steps are in `../AGENTS.md`; in short:

1. Read the newest "Weekly check" issue. Re-open each flagged proof link. Update the quote and dates if the words moved; mark the row WEAK or NOT_FOUND if the employer no longer says it. Never delete rows.
2. Find new employers for the states with the fewest listings, using `find-employers.md`, then check them with `check-proof.md`.
3. Add only rows whose words you copied from a page you opened. Rebuild with `python scripts/build.py`, commit, and close the issue with a note.

Never invent a quote, a link or a law. Only a person marks a listing as confirmed by a person.
