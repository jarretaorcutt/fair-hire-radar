# Fair Hire Radar MCP server

Lets an AI assistant look up fair chance employers and first-week reentry help. One Python file, standard library only (Python 3.10+).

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
