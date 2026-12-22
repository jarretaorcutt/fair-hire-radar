# Fair Hire Radar

[Search the map](https://fair-hire-radar.netlify.app/) · [Past evidence example](https://fair-hire-radar.netlify.app/states/new-hampshire/#history) · [Weekly maintenance prompt](prompts/weekly-update.md)

**Use it with your AI:** add `https://fair-hire-radar.netlify.app/mcp` as a custom connector in Claude, ChatGPT developer mode or any app that takes a remote MCP server by web address. Read-only, no sign-in. [More ways](https://fair-hire-radar.netlify.app/ai.html)

**Software searches public postings and checks sources weekly. No human has checked these listings.** A lead carries no promise of an opening, an interview or a job. Contact the business directly about its current policy and openings.

## How I built it

I'm [Jarret Orcutt](https://jarretaorcutt.github.io/). I built Fair Hire Radar to show how one person can automate a job search on one topic and share the results. I used Claude and Codex as tools for research, coding and testing. I chose the question, the evidence rules and the way older postings stay accessible. [Invite me to speak](https://jarretaorcutt.github.io/talks/).

The state-by-state employer pages of Steel Man Resumes inspired this project.

## What you can find

- **Automated leads** link to employer pages, job postings, news stories and government or program lists. Quotes belong to the cited source. A report about one hire does not prove current policy.
- **Needs a check** holds uncertain or overdue sources. A page the software can’t open or read stays a lead while another automated check confirmed it in the last 14 days, then moves here. A temporary access problem tells us nothing about an employer’s decision.
- **Past evidence** keeps the original quote, link and date when a previously documented posting disappears or its wording changes: the weekly check moves it there after misses in two weekly checks in a row, or at once when a job posting says it has expired and the quote is gone (an expiry notice next to the quote counts as one miss). A first miss shows under Needs a check. Use the menu on the map or the Past evidence section of any state page. Past listings stay out of current alerts, but they are still leads: an employer that opened its door to people with records before is worth asking. A past listing doesn't lower the bar or mean a job is open.

Each state page includes reentry help, employment services, ID, records, legal aid and 211. Verify rules with the agency or a lawyer. Public GitHub reports should contain only business information and public links. Never include private contact details or case information.

## How the updates work

The Monday GitHub Action at 14:00 UTC checks known sources and rebuilds the site. The checker requires a full normalized quote match. It cannot tell whether a job is open. Availability checks for resources and policy links are separate from content reviews. Build checks compare the published records, disclosures and state feeds before the Action pushes an update.

The separate Monday research task uses [the weekly prompt](prompts/weekly-update.md) to search for additions and review changed sources. A fork needs its own scheduled assistant for this step. See [maintenance instructions](AGENTS.md). Run local tests with python -m unittest discover -s tests.

Use data/feed.json for publication status. The employers array contains automated leads and uncertain rows. The separate history array contains past evidence. The legacy verified key means automated leads only. data/employers.csv is the source ledger. data/checks.json stores automated attempts. The feed combines them. [MCP setup](mcp/README.md) and [AI guide](https://fair-hire-radar.netlify.app/ai.html).

## Make your own

The same code can track any kind of employer: veteran hiring, apprenticeships, a trade, one city.

1. Copy this repo.
2. Edit `config.json`: your site name, your web address, and your own name and links as the author.
3. Start with fresh check and first-listed files when reusing IDs. Replace `data/employers.csv` with your list (same columns) and `data/state_resources.json` with your resources.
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
| `mcp/server.py` | MCP server for AI assistants, run on your own computer (one file, no packages) |
| `netlify/functions/mcp.mjs` | The same MCP server, hosted at `/mcp` for connectors (one file, no packages) |
| `data/` | The list, the state resources, and the generated feed |

## Fine print

Fair Hire Radar is an independent project and is not legal advice. A listing is not an endorsement, a job offer, or a promise of a job. Reports on GitHub are public. Leave out private details.

## License

MIT. Use it, copy it and change it for your own job search; keep the license notice. See `LICENSE`.
