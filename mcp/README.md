# Fair Hire Radar MCP server

Lets an AI assistant look up fair chance employers and first-week reentry help. One Python file, standard library only (Python 3.10+).

**No setup needed:** the same server is hosted at `https://fair-hire-radar.netlify.app/mcp`. Add that address as a custom connector in Claude (Settings, then Connectors, then Add custom connector), in ChatGPT developer mode, or in any app that takes a remote MCP server by web address. It is read-only, has no sign-in and stores nothing. Its code is `netlify/functions/mcp.mjs`; keep it in step with `server.py`.

To run it on your own computer instead, follow the steps below.

## Set it up

1. Download this repo (or just `mcp/server.py`).
2. Add it to your app's MCP settings. For Claude Desktop, edit `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "fair-hire-radar": {
      "command": "python",
      "args": ["/full/path/to/fair-hire-radar/mcp/server.py"]
    }
  }
}
```

For Claude Code: `claude mcp add fair-hire-radar -- python /full/path/to/fair-hire-radar/mcp/server.py`

3. Restart the app and ask: "What fair chance employers are new in Ohio this week?"

## Tools

| Tool | What it does |
|---|---|
| `find_employers` | Employers in a state, optionally by town or keyword, each with their own words and a proof link |
| `whats_new` | Listings added in the last N days (default 7), for one state or all |
| `first_week_resources` | Reentry office, job centers, state ID, record clearing, legal aid and 211 for a state |
| `list_states` | Every state with its count |

There is also a `weekly_check` prompt. If your assistant can run scheduled tasks, schedule it weekly.

## Data

By default the server reads the live feed (`<site>/data/feed.json`, from `config.json`). Set `FHR_FEED` to another URL or a local file to use your own copy. If the live feed can't be reached, it uses `data/feed.json` next to it.

## Evidence and pagination

Automated search and weekly updates. No human has checked these listings. Ask the employer directly about openings and eligibility. Quotes are attributed to the named source.

Use history_only=true on find_employers to request past evidence separately. The default excludes uncertain leads. Use include_needs_check=true to include them. Both find_employers and whats_new accept offset and limit. Follow the returned offset until there are no further results. A local fallback is marked with its feed date.
