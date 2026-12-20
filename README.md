# Fair Hire Radar

A free, public list of US employers that have said in public they hire people with records, for all 50 states and DC. Every listing quotes the employer's own words and links to the proof. Each state also has a page of first-week help: the state's reentry office, job centers, a state ID, record clearing, free legal aid and 211.

Built by [Jarret Orcutt](https://jarretaorcutt.github.io/) as a worked example of an automated job search: pick one topic, prove every result, and keep it checked every week. Jarret speaks to sentencing commissions, workforce boards and universities about fair chance hiring. [Invite him to speak to your organization](https://jarretaorcutt.github.io/talks/).

## How I built it

I'm Jarret Orcutt. I built Fair Hire Radar with Claude, Anthropic's AI, to show how one person can automate a job search on one topic and make it something anyone can copy.

- **I set the goal.** One question, answered for every state, with proof: who hires people with records?
- **I guided, and Claude built.** I said what I wanted in plain words. Claude wrote the code, the pages and the research prompts.
- **We checked.** AI researchers found employers, first-week help and state laws. Separate AI checkers re-opened every page and matched the exact words. Anything that didn't hold up came off the list.
- **I reprompted.** When a result was thin, wrong or too strict, I sent it back with sharper instructions until it held up.
- **I automated it.** Every week a GitHub Action re-opens every proof link, rebuilds the site and emails me if something breaks. Netlify publishes the result.
- **I gave it away.** The site, the code, the ledger and the prompts are all here, free under the MIT license.

The idea came from the state-by-state employer pages of Steel Man Resumes (steelmanresumes.com), which inspired this project.

## The four parts

| Part | Where | What it does |
|---|---|---|
| The site | Netlify, built from this repo | What people read: a page for every state, the home page map, and guides for job seekers, employers and policymakers |
| The code | `scripts/`, `mcp/` | Builds the pages, checks the proof every week, and serves the data to AI assistants |
| The ledger | `data/employers.csv` | Every listing with its quote, proof link, check date and next check due. Updated every week |
| The prompts | `prompts/` | The exact instructions used to find employers, check proof, research laws and first-week help, and run the weekly AI update |

## Use it

- **Read it:** open the site and pick your state.
- **Point your AI at it:** see `ai.html`. Paste the weekly prompt into any assistant, follow a state's Atom feed, or connect the MCP server in `mcp/`.
- **Use the data:** `data/feed.json` (everything), `data/employers.csv` (the list), `data/state_resources.json` (first-week help), `llms.txt` (a guide for AI).

## How it stays current

Every Monday a GitHub Action (`.github/workflows/weekly.yml`) runs `scripts/weekly_check.py`. It re-opens every proof link and confirms the employer's words are still on the page, then rebuilds the site. If words or pages have gone, it opens an issue so the owner gets an email. New employers are found and verified with AI: see `AGENTS.md`.

The rule for a listing: we found the employer's own words, on its own site or a trusted public page, saying it hires people with records. The words are copied exactly and linked. Anything we can't re-confirm is marked "needs a fresh check".

## Make your own

The same code can track any kind of employer: veteran hiring, apprenticeships, a trade, one city.

1. Copy this repo.
2. Edit `config.json`: your site name, your web address, and your own name and links as the author.
3. Replace `data/employers.csv` with your list (same columns) and `data/state_resources.json` with your resources.
4. Run `python scripts/build.py`. It needs only Python 3.10 or later, with no packages.
5. Publish it: connect the repo to Netlify (it reads `netlify.toml`; no build step needed) or turn on GitHub Pages. Keep the weekly Action on; each weekly commit republishes the site.
6. When you're ready for search engines, set `"index": true` in `config.json` and build again. That opens `robots.txt` and adds canonical links.

`AGENTS.md` tells an AI coding assistant how to do each of these for you.

## Files

| Path | What it is |
|---|---|
| `index.html`, `assets/` | The home page: a map of states and a search |
| `states/<state>/` | One page per state (HTML, a Markdown copy for AI, and an Atom feed); built |
| `ai.html` | How to use the site with an AI assistant; built |
| `seekers.html`, `employers.html`, `policy.html`, `signal.html` | Guides for job seekers, employers and policymakers, and a sample newsletter |
| `scripts/build.py` | Builds the state pages, feeds, sitemap, robots.txt and llms.txt |
| `scripts/weekly_check.py` | The weekly proof check |
| `scripts/make_images.py` | Makes the share pictures and the phone icon (run once; needs Chrome or Edge) |
| `prompts/` | The research and checking prompts, ready to reuse |
| `netlify.toml`, `404.html` | Netlify settings and the not-found page |
| `mcp/server.py` | MCP server for AI assistants (one file, no packages) |
| `data/` | The list, the state resources, and the generated feed |

## Fine print

Fair Hire Radar is an independent project and is not legal advice. A listing is not an endorsement, a job offer, or a promise of a job. See something wrong? Open an issue.

## License

MIT. Use it, copy it and change it for your own job search; keep the license notice. See `LICENSE`.
