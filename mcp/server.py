"""Fair Hire Radar MCP server: one file, standard library only.

Gives an AI assistant four tools over the Model Context Protocol (stdio):
  find_employers       fair chance employers in a state, filtered by town or keyword
  whats_new            listings added (or re-confirmed) in the last N days
  first_week_resources reentry, job center, ID, record clearing, legal aid and 211 links for a state
  list_states          every state with its count of verified employers

Run:   python server.py
Data:  the public feed at <site>/data/feed.json. Set FHR_FEED to a URL or a local file path to use
       another copy (for example your own fork's feed). Falls back to ../data/feed.json next to this file.

Add to an MCP client (Claude Desktop, Claude Code, others):
  {"mcpServers": {"fair-hire-radar": {"command": "python", "args": ["/path/to/fair-hire-radar/mcp/server.py"]}}}
"""
import datetime as dt, json, os, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CFG_PATH = HERE.parent / "config.json"
CFG = json.loads(CFG_PATH.read_text(encoding="utf-8")) if CFG_PATH.exists() else {}
DEFAULT_FEED = CFG.get("base_url", "https://fair-hire-radar.netlify.app").rstrip("/") + "/data/feed.json"
LOCAL_FEED = HERE.parent / "data" / "feed.json"
VERSION = "1.1.0"
PROTOCOLS = ["2025-06-18", "2025-11-25", "2025-03-26", "2024-11-05"]
_cache = {"at": 0.0, "data": None}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def feed():
    if _cache["data"] and time.time() - _cache["at"] < 6 * 3600:
        return _cache["data"]
    src = os.environ.get("FHR_FEED") or DEFAULT_FEED
    data = None
    fallback = False
    try:
        if src.startswith("http"):
            req = urllib.request.Request(src, headers={"User-Agent": "fair-hire-radar-mcp/" + VERSION})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8"))
        else:
            data = json.loads(Path(src).read_text(encoding="utf-8"))
    except Exception as e:  # network down, site not live yet, bad path
        log(f"feed: could not load {src} ({e}); trying {LOCAL_FEED}")
        if LOCAL_FEED.exists():
            fallback = True
            data = json.loads(LOCAL_FEED.read_text(encoding="utf-8"))
    if not data:
        raise RuntimeError("Could not load the Fair Hire Radar data. Set FHR_FEED to the feed URL or a local feed.json.")
    data["_fallback"] = fallback
    _cache.update(at=time.time(), data=data)
    return data


def state_code(s):
    d = feed()
    s = (s or "").strip().lower().replace("-", " ")
    for st in d["states"]:
        if s in (st["code"].lower(), st["name"].lower()):
            return st["code"]
    raise ValueError(f"Unknown state '{s}'. Use a two-letter code like NV or a name like Nevada.")


def fmt_emp(e):
    tag = {"verified": "AUTOMATED LEAD", "historical": "PAST EVIDENCE", "needs_check": "NEEDS A CHECK"}[e["status"]]
    return (f"- {e['employer']} ({e['kind']}, {e['place']}) [{tag}]\n"
            f"  {e.get('source_type', 'Source')}: “{e['quote']}”\n  Link: {e['proof_url']}\n"
            f"  {'Source from ' + e['source_date'] if e.get('source_date') else 'Source date not listed'} · checked {e['last_checked'] or 'unknown'} · first listed {e['first_listed']} · {e['page_url']}")


def paginate(rows, args, default):
    offset = max(0, int(args.get("offset", 0)))
    limit = max(1, min(int(args.get("limit") or default), 100))
    page = rows[offset:offset + limit]
    end = offset + len(page)
    more = f" Request offset={end} for the next page." if end < len(rows) else ""
    return f"Showing {len(page)} of {len(rows)}.{more}\n" + "\n".join(map(fmt_emp, page))


def t_find(args):
    d = feed()
    code = state_code(args.get("state"))
    town = (args.get("town") or "").strip().lower()
    kw = (args.get("keyword") or "").strip().lower()
    inc = bool(args.get("include_needs_check"))
    pool = d.get("history", []) if args.get("history_only") else d["employers"]
    rows = [e for e in pool if e["state"] == code and (inc or e["status"] != "needs_check")
            and (not town or town in e["place"].lower()) and (not kw or kw in (e["employer"] + " " + e["kind"]).lower())]
    name = next(s["name"] for s in d["states"] if s["code"] == code)
    label = "past listing(s)" if args.get("history_only") else "automated lead(s)"
    head = f"{len(rows)} {label} in {name}" + (f" near '{args['town']}'" if town else "") + (f" matching '{args['keyword']}'" if kw else "") + "."
    if not rows:
        near = "" if not town else " Try without the town filter; most listings name one town, and nearby towns may still be close."
        return head + near + f" State page: {next(s['url'] for s in d['states'] if s['code'] == code)}"
    return head + "\n\n" + paginate(rows, args, 25)


def t_new(args):
    d = feed()
    days = max(1, min(int(args.get("days") or 7), 365))
    since = (dt.date.today() - dt.timedelta(days=days - 1)).isoformat()
    code = state_code(args["state"]) if args.get("state") else None
    added = [e for e in d["employers"] if e["status"] == "verified" and e["first_listed"] >= since and (not code or e["state"] == code)]
    rechecked = [e for e in d["employers"] if e["status"] == "verified" and e["first_listed"] < since and (e["last_checked"] or "") >= since and (not code or e["state"] == code)]
    where = f" in {code}" if code else ""
    out = [f"Since {since} (last {days} days){where}: {len(added)} new listing(s), {len(rechecked)} rechecked. Data updated {d['updated']}."]
    if added:
        out += ["", "New:", paginate(added, args, 50)]
    if not added:
        out += ["", "No new employers in this window. Ask find_employers for current leads."]
    return "\n".join(out)


def t_resources(args):
    d = feed()
    code = state_code(args.get("state"))
    st = next(s for s in d["states"] if s["code"] == code)
    labels = {"reentry": "Reentry help from the state", "jobs": "Find a job center", "id": "Get a state ID",
              "records": "Clear or seal your record", "legal": "Free legal help", "help211": "211: local help"}
    out = [f"First week home in {st['name']} ({st['url']}):"] + [f"- {labels.get(r['kind'], r['kind'])}: {r['name']} {r['url']}\n  {r['what']}" for r in st["resources"]]
    law = st.get("fair_chance_law") or {}
    rules = [law] + law.get("local", []) + [d.get("federal_fair_chance")]
    for rule in filter(None, rules):
        out.append(f"{rule.get('place', rule.get('law_name', 'Rule'))}: {rule['text']} "
                   f"Source: {rule.get('source_url') or st['url']}")
    out.append("Check with local legal aid. General information only.")
    return "\n".join(out)


def t_states(args):
    d = feed()
    return f"Updated {d['updated']}. Automated leads by state:\n" + "\n".join(f"- {s['name']} ({s['code']}): {s['verified']}  {s['url']}" for s in d["states"])


STATE = {"type": "string", "description": "Two-letter code (NV) or full name (Nevada). DC is included."}
TOOLS = [
    {"name": "find_employers", "title": "Find fair chance employers",
     "description": "Find automated fair-chance leads. Use history_only to search past evidence separately. Contact each business directly.",
     "inputSchema": {"type": "object", "properties": {"state": STATE,
                     "town": {"type": "string", "description": "Optional town or city to filter by."},
                     "keyword": {"type": "string", "description": "Optional word to match in the employer name or industry, like 'warehouse' or 'staffing'."},
                     "history_only": {"type": "boolean", "description": "Only past evidence: still a fair chance lead, never an active opening."},
                      "offset": {"type": "integer", "minimum": 0},
                      "include_needs_check": {"type": "boolean", "description": "Also show older listings we could not re-confirm yet. Default false."},
                     "limit": {"type": "integer", "description": "Most results to return (1-100, default 25)."}},
                     "required": ["state"]}, "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": True}, "_fn": t_find},
    {"name": "whats_new", "title": "What's new this week",
     "description": "Fair chance employers added in the last N days (default 7), for one state or the whole country. Use this for a weekly check-in.",
     "inputSchema": {"type": "object", "properties": {"state": {**STATE, "description": "Optional. Leave out for all states."},
                     "days": {"type": "integer", "description": "How many days back to look (default 7)."}}},
     "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": True}, "_fn": t_new},
    {"name": "first_week_resources", "title": "First week home resources",
     "description": "Official first-week links for someone leaving prison in a state: reentry office, job centers, state ID, record clearing, free legal aid and 211.",
     "inputSchema": {"type": "object", "properties": {"state": STATE}, "required": ["state"]},
     "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": True}, "_fn": t_resources},
    {"name": "list_states", "title": "List states", "description": "Every state with its number of automated fair chance leads and its page.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": True}, "_fn": t_states},
]
PROMPTS = [{"name": "weekly_check", "title": "Weekly fair chance check",
            "description": "Check for new fair chance employers near a town this week.",
            "arguments": [{"name": "state", "description": "State code or name", "required": True},
                          {"name": "town", "description": "Your town (optional)", "required": False}]}]
INSTRUCTIONS = ("Automated search and weekly updates. No human has checked these listings. "
                "Quote and link the source with attribution. Never assume an opening or hiring policy. "
                "Tell people to contact the business directly. Keep past evidence separate: it is still a fair chance lead "
                "(the employer opened its door before), never an open job. "
                "For weekly results call whats_new and follow pagination. General information only.")


for _t in TOOLS:  # directories expect the title inside the annotations too
    _t["annotations"]["title"] = _t["title"]


def handle(msg):
    m, mid, p = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if mid is None:
        return None  # notifications (initialized, cancelled) need no reply
    ok = lambda r: {"jsonrpc": "2.0", "id": mid, "result": r}
    err = lambda c, t: {"jsonrpc": "2.0", "id": mid, "error": {"code": c, "message": t}}
    if m == "initialize":
        want = p.get("protocolVersion")
        return ok({"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                   "capabilities": {"tools": {"listChanged": False}, "prompts": {"listChanged": False}},
                   "serverInfo": {"name": "fair-hire-radar", "title": "Fair Hire Radar", "version": VERSION},
                   "instructions": INSTRUCTIONS})
    if m == "ping":
        return ok({})
    if m == "tools/list":
        return ok({"tools": [{k: v for k, v in t.items() if k != "_fn"} for t in TOOLS]})
    if m == "tools/call":
        t = next((t for t in TOOLS if t["name"] == p.get("name")), None)
        if not t:
            return err(-32602, f"Unknown tool: {p.get('name')}")
        try:
            result = t["_fn"](p.get("arguments") or {})
            d = feed()
            fallback = "Local snapshot, live source unavailable. " if d.get("_fallback") else ""
            note = f"{fallback}Feed dated {d['updated']}. {d['disclaimer']}"
            return ok({"content": [{"type": "text", "text": note + "\n\n" + result}], "isError": False})
        except Exception as e:
            return ok({"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True})
    if m == "prompts/list":
        return ok({"prompts": PROMPTS})
    if m == "prompts/get":
        a = p.get("arguments") or {}
        town = f" near {a['town']}" if a.get("town") else ""
        text = (f"Use the Fair Hire Radar tools. Call whats_new for {a.get('state', 'my state')} with days=7 and tell me about "
                f"automated leads{town} that are new this week. Mention no human review and advise contacting the business. For each, quote and attribute the public source and give the proof link. "
                f"If nothing is new, say so and name the three closest listed employers from find_employers.")
        return ok({"description": "Weekly fair chance check", "messages": [{"role": "user", "content": {"type": "text", "text": text}}]})
    if m in ("resources/list",):
        return ok({"resources": []})
    return err(-32601, f"Method not found: {m}")


def main():
    log(f"fair-hire-radar MCP {VERSION} ready (feed: {os.environ.get('FHR_FEED') or DEFAULT_FEED})")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            print(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}), flush=True)
            continue
        batch = msg if isinstance(msg, list) else [msg]
        replies = [r for r in (handle(x) for x in batch) if r]
        for r in replies:
            sys.stdout.write(json.dumps(r, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    main()
