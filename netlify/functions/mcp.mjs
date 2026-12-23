// Fair Hire Radar MCP server, hosted at https://fair-hire-radar.netlify.app/mcp
//
// Remote MCP over Streamable HTTP: stateless, one JSON reply per POST, no sign-in, nothing stored.
// Add the address above as a custom connector in Claude, ChatGPT developer mode or any app that
// takes a remote MCP server by URL. Every tool only reads the site's public weekly feed
// (/data/feed.json). Same tools as mcp/server.py, which runs on your own computer over stdio:
// keep the two in step.

const VERSION = "1.1.0";
const PROTOCOLS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];
const SITE = "https://fair-hire-radar.netlify.app";
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Accept, Authorization, Mcp-Session-Id, Mcp-Protocol-Version, Last-Event-ID",
  "Access-Control-Expose-Headers": "Mcp-Session-Id, Mcp-Protocol-Version",
};
let cache = { at: 0, src: "", data: null };

async function loadFeed(origin) {
  const src = new URL("/data/feed.json", origin).href;
  if (cache.data && cache.src === src && Date.now() - cache.at < 10 * 60 * 1000) return cache.data;
  const r = await fetch(src, { headers: { "User-Agent": "fair-hire-radar-mcp/" + VERSION } });
  if (!r.ok) throw new Error(`Could not load the Fair Hire Radar data (HTTP ${r.status}).`);
  const data = await r.json();
  cache = { at: Date.now(), src, data };
  return data;
}

function stateCode(d, s) {
  const want = String(s || "").trim().toLowerCase().replace(/-/g, " ");
  const st = d.states.find((x) => want === x.code.toLowerCase() || want === x.name.toLowerCase());
  if (!st) throw new Error(`Unknown state '${want}'. Use a two-letter code like NV or a name like Nevada.`);
  return st.code;
}

const TAG = { verified: "AUTOMATED LEAD", historical: "PAST EVIDENCE", needs_check: "NEEDS A CHECK" };

function fmtEmp(e) {
  return `- ${e.employer} (${e.kind}, ${e.place}) [${TAG[e.status]}]\n` +
    `  ${e.source_type || "Source"}: “${e.quote}”\n  Link: ${e.proof_url}\n` +
    `  ${e.source_date ? `Source from ${e.source_date}` : "Source date not listed"} · checked ${e.last_checked || "unknown"} · first listed ${e.first_listed} · ${e.page_url}`;
}

function paginate(rows, args, dflt) {
  const offset = Math.max(0, Math.trunc(Number(args.offset) || 0));
  const limit = Math.max(1, Math.min(Math.trunc(Number(args.limit) || dflt), 100));
  const page = rows.slice(offset, offset + limit);
  const end = offset + page.length;
  const more = end < rows.length ? ` Request offset=${end} for the next page.` : "";
  return `Showing ${page.length} of ${rows.length}.${more}\n` + page.map(fmtEmp).join("\n");
}

function tFind(d, args) {
  const code = stateCode(d, args.state);
  const town = String(args.town || "").trim().toLowerCase();
  const kw = String(args.keyword || "").trim().toLowerCase();
  const inc = Boolean(args.include_needs_check);
  const pool = args.history_only ? d.history || [] : d.employers;
  const rows = pool.filter((e) => e.state === code && (inc || e.status !== "needs_check") &&
    (!town || e.place.toLowerCase().includes(town)) && (!kw || (e.employer + " " + e.kind).toLowerCase().includes(kw)));
  const st = d.states.find((s) => s.code === code);
  const label = args.history_only ? "past listing(s)" : "automated lead(s)";
  const head = `${rows.length} ${label} in ${st.name}` + (town ? ` near '${args.town}'` : "") + (kw ? ` matching '${args.keyword}'` : "") + ".";
  if (!rows.length) {
    const near = town ? " Try without the town filter; most listings name one town, and nearby towns may still be close." : "";
    return head + near + ` State page: ${st.url}`;
  }
  return head + "\n\n" + paginate(rows, args, 25);
}

function tNew(d, args) {
  const days = Math.max(1, Math.min(Math.trunc(Number(args.days) || 7), 365));
  const since = new Date(Date.now() - (days - 1) * 864e5).toISOString().slice(0, 10);
  const code = args.state ? stateCode(d, args.state) : null;
  const mine = (e) => e.status === "verified" && (!code || e.state === code);
  const added = d.employers.filter((e) => mine(e) && e.first_listed >= since);
  const rechecked = d.employers.filter((e) => mine(e) && e.first_listed < since && (e.last_checked || "") >= since);
  const where = code ? ` in ${code}` : "";
  const out = [`Since ${since} (last ${days} days)${where}: ${added.length} new listing(s), ${rechecked.length} rechecked. Data updated ${d.updated}.`];
  if (added.length) out.push("", "New:", paginate(added, args, 50));
  else out.push("", "No new employers in this window. Ask find_employers for current leads.");
  return out.join("\n");
}

const LABELS = { reentry: "Reentry help from the state", jobs: "Find a job center", id: "Get a state ID",
  records: "Clear or seal your record", legal: "Free legal help", help211: "211: local help" };

function tResources(d, args) {
  const code = stateCode(d, args.state);
  const st = d.states.find((s) => s.code === code);
  const out = [`First week home in ${st.name} (${st.url}):`,
    ...st.resources.map((r) => `- ${LABELS[r.kind] || r.kind}: ${r.name} ${r.url}\n  ${r.what}`)];
  const law = st.fair_chance_law || {};
  for (const rule of [law, ...(law.local || []), d.federal_fair_chance].filter((x) => x && x.text)) {
    out.push(`${rule.place || rule.law_name || "Rule"}: ${rule.text} Source: ${rule.source_url || st.url}`);
  }
  out.push("Check with local legal aid. General information only.");
  return out.join("\n");
}

function tStates(d) {
  return `Updated ${d.updated}. Automated leads by state:\n` + d.states.map((s) => `- ${s.name} (${s.code}): ${s.verified}  ${s.url}`).join("\n");
}

const STATE = { type: "string", description: "Two-letter code (NV) or full name (Nevada). DC is included." };
const READ_ONLY = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
const tool = (name, title, description, inputSchema, fn) =>
  ({ name, title, description, inputSchema, annotations: { title, ...READ_ONLY }, fn });
const TOOLS = [
  tool("find_employers", "Find fair chance employers",
    "Find automated fair-chance leads in a state, by town or keyword. Use history_only to search past evidence separately. Contact each business directly.",
    { type: "object", properties: { state: STATE,
      town: { type: "string", description: "Optional town or city to filter by." },
      keyword: { type: "string", description: "Optional word to match in the employer name or industry, like 'warehouse' or 'staffing'." },
      history_only: { type: "boolean", description: "Only past evidence: still a fair chance lead, never an active opening." },
      include_needs_check: { type: "boolean", description: "Also show older listings we could not re-confirm yet. Default false." },
      offset: { type: "integer", minimum: 0, description: "Skip this many results (for the next page)." },
      limit: { type: "integer", description: "Most results to return (1-100, default 25)." } },
      required: ["state"] }, tFind),
  tool("whats_new", "What's new this week",
    "Fair chance employers added in the last N days (default 7), for one state or the whole country. Use this for a weekly check-in.",
    { type: "object", properties: { state: { ...STATE, description: "Optional. Leave out for all states." },
      days: { type: "integer", description: "How many days back to look (default 7)." },
      offset: { type: "integer", minimum: 0, description: "Skip this many results (for the next page)." },
      limit: { type: "integer", description: "Most results to return (1-100, default 50)." } } }, tNew),
  tool("first_week_resources", "First week home resources",
    "Official first-week links for someone leaving prison in a state: reentry office, job centers, state ID, record clearing, free legal aid and 211, plus the state's fair chance hiring rules.",
    { type: "object", properties: { state: STATE }, required: ["state"] }, tResources),
  tool("list_states", "List states", "Every state with its number of automated fair chance leads and its page.",
    { type: "object", properties: {} }, tStates),
];
const PROMPTS = [{ name: "weekly_check", title: "Weekly fair chance check",
  description: "Check for new fair chance employers near a town this week.",
  arguments: [{ name: "state", description: "State code or name", required: true },
    { name: "town", description: "Your town (optional)", required: false }] }];
const INSTRUCTIONS = "Automated search and weekly updates. No human has checked these listings. " +
  "Quote and link the source with attribution. Never assume an opening or hiring policy. " +
  "Tell people to contact the business directly. Keep past evidence separate: it is still a fair chance lead " +
  "(the employer opened its door before), never an open job. " +
  "For weekly results call whats_new and follow pagination. General information only.";

async function handle(msg, origin) {
  if (!msg || typeof msg !== "object" || Array.isArray(msg)) {
    return { jsonrpc: "2.0", id: null, error: { code: -32600, message: "Invalid Request" } };
  }
  const { method: m, id, params } = msg;
  if (id === undefined || id === null || m === undefined) return null; // notifications and client replies need no answer
  const p = params || {};
  const ok = (result) => ({ jsonrpc: "2.0", id, result });
  const err = (code, message) => ({ jsonrpc: "2.0", id, error: { code, message } });
  if (m === "initialize") {
    return ok({ protocolVersion: PROTOCOLS.includes(p.protocolVersion) ? p.protocolVersion : PROTOCOLS[1],
      capabilities: { tools: { listChanged: false }, prompts: { listChanged: false } },
      serverInfo: { name: "fair-hire-radar", title: "Fair Hire Radar", version: VERSION, websiteUrl: SITE,
        icons: [{ src: SITE + "/assets/icon-180.png", mimeType: "image/png", sizes: ["180x180"] }] },
      instructions: INSTRUCTIONS });
  }
  if (m === "ping") return ok({});
  if (m === "tools/list") return ok({ tools: TOOLS.map(({ fn, ...t }) => t) });
  if (m === "tools/call") {
    const t = TOOLS.find((x) => x.name === p.name);
    if (!t) return err(-32602, `Unknown tool: ${p.name}`);
    try {
      const d = await loadFeed(origin);
      const text = `Feed dated ${d.updated}. ${d.disclaimer}\n\n` + t.fn(d, p.arguments || {});
      return ok({ content: [{ type: "text", text }], isError: false });
    } catch (e) {
      return ok({ content: [{ type: "text", text: `Error: ${e.message}` }], isError: true });
    }
  }
  if (m === "prompts/list") return ok({ prompts: PROMPTS });
  if (m === "prompts/get") {
    const a = p.arguments || {};
    const town = a.town ? ` near ${a.town}` : "";
    const text = `Use the Fair Hire Radar tools. Call whats_new for ${a.state || "my state"} with days=7 and tell me about ` +
      `automated leads${town} that are new this week. Mention no human review and advise contacting the business. ` +
      "For each, quote and attribute the public source and give the proof link. " +
      "If nothing is new, say so and name the three closest listed employers from find_employers.";
    return ok({ description: "Weekly fair chance check", messages: [{ role: "user", content: { type: "text", text } }] });
  }
  if (m === "resources/list") return ok({ resources: [] });
  if (m === "resources/templates/list") return ok({ resourceTemplates: [] });
  return err(-32601, `Method not found: ${m}`);
}

const reply = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...CORS, "Content-Type": "application/json" } });

export default async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  if (req.method !== "POST") {
    return new Response(
      `Fair Hire Radar MCP server (read-only, no sign-in).\n\nAdd this address as a custom connector in Claude, ` +
      `ChatGPT developer mode or any app that takes a remote MCP server by URL:\n\n  ${SITE}/mcp\n\n` +
      `Tools: find_employers, whats_new, first_week_resources, list_states. More: ${SITE}/ai.html\n`,
      { status: 405, headers: { ...CORS, Allow: "POST, OPTIONS", "Content-Type": "text/plain; charset=utf-8" } });
  }
  let body;
  try {
    body = await req.json();
  } catch {
    return reply({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } }, 400);
  }
  const origin = new URL(req.url).origin;
  const batch = Array.isArray(body) ? body : [body];
  const replies = (await Promise.all(batch.map((msg) => handle(msg, origin)))).filter(Boolean);
  if (!replies.length) return new Response(null, { status: 202, headers: CORS });
  return reply(Array.isArray(body) ? replies : replies[0]);
};

export const config = { path: "/mcp" };
