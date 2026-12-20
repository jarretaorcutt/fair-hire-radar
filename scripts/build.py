"""Build the Fair Hire Radar site from its data files.

    python scripts/build.py              # build with today's date
    python scripts/build.py --date 2027-01-04

Reads   config.json, data/employers.csv, data/state_resources.json, data/checks.json (optional)
Writes  states/ (hub, one page per state, a Markdown copy and an Atom feed for each),
        ai.html, data/feed.json, data/first_listed.json, feed.xml, sitemap.xml,
        robots.txt, llms.txt, llms-full.txt, and the shared head/footer on the other pages.

No third-party packages. To make your own version for a different job search, edit
config.json and the two data files, then run this script. See README.md.
"""
import argparse, csv, datetime as dt, html, json, re
from pathlib import Path
from urllib.parse import quote as urlquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
SITE = CFG["site_name"]
BASE = CFG["base_url"].rstrip("/")
AUTHOR = CFG["author"]
INDEX = bool(CFG.get("index"))
E = lambda s: html.escape(str(s or ""), quote=True)

NAMES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
         "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
         "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
         "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
         "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
         "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
         "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
         "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
         "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
         "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming"}
NEAR = {"AL": "FL GA MS TN", "AK": "", "AZ": "CA CO NM NV UT", "AR": "LA MO MS OK TN TX", "CA": "AZ NV OR",
        "CO": "AZ KS NE NM OK UT WY", "CT": "MA NY RI", "DE": "MD NJ PA", "DC": "MD VA", "FL": "AL GA",
        "GA": "AL FL NC SC TN", "HI": "", "ID": "MT NV OR UT WA WY", "IL": "IA IN KY MO WI", "IN": "IL KY MI OH",
        "IA": "IL MN MO NE SD WI", "KS": "CO MO NE OK", "KY": "IL IN MO OH TN VA WV", "LA": "AR MS TX", "ME": "NH",
        "MD": "DC DE PA VA WV", "MA": "CT NH NY RI VT", "MI": "IN OH WI", "MN": "IA ND SD WI", "MS": "AL AR LA TN",
        "MO": "AR IA IL KS KY NE OK TN", "MT": "ID ND SD WY", "NE": "CO IA KS MO SD WY", "NV": "AZ CA ID OR UT",
        "NH": "MA ME VT", "NJ": "DE NY PA", "NM": "AZ CO OK TX", "NY": "CT MA NJ PA VT", "NC": "GA SC TN VA",
        "ND": "MN MT SD", "OH": "IN KY MI PA WV", "OK": "AR CO KS MO NM TX", "OR": "CA ID NV WA",
        "PA": "DE MD NJ NY OH WV", "RI": "CT MA", "SC": "GA NC", "SD": "IA MN MT ND NE WY",
        "TN": "AL AR GA KY MO MS NC VA", "TX": "AR LA NM OK", "UT": "AZ CO ID NV WY", "VT": "MA NH NY",
        "VA": "DC KY MD NC TN WV", "WA": "ID OR", "WV": "KY MD OH PA VA", "WI": "IA IL MI MN",
        "WY": "CO ID MT NE SD UT"}
SLUG = {c: n.lower().replace(" ", "-") for c, n in NAMES.items()}
CODE = {v: k for k, v in SLUG.items()}
RES_LABEL = {"reentry": "Reentry help from the state", "jobs": "Find a job center", "id": "Get a state ID",
             "records": "Clear or seal your record", "legal": "Free legal help", "help211": "211: local help"}
MARK = {"conf": ("CONFIRMED", "conf"), "ok": ("VERIFIED", "ok"), "weak": ("NEEDS A FRESH CHECK", "weak")}
NATIONAL = [
    ("Work Opportunity Tax Credit", "https://www.dol.gov/agencies/eta/wotc",
     "A federal tax credit employers can claim for hiring someone within a year of a felony conviction or release "
     "from prison. The employer files the paperwork within 28 days of your start date."),
    ("Federal Bonding Program", "https://bonds4jobs.com/",
     "Free bonds that cover an employer for the first six months after hiring someone with a record. "
     "It costs you and the employer nothing."),
]
DISCLAIMER = (f"{SITE} is an independent project and is not legal advice. A listing means an employer has said "
              "in public that it hires people with records. It is not an endorsement, a job offer, or a promise of "
              "a job, and it does not mean the employer is hiring today. Employers, programs and laws change, so "
              "check with the employer, the agency or a lawyer before you rely on anything here. Links to other "
              "sites are there to help you; we do not run those sites.")


def parse_date(s):
    try:
        return dt.date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


def fmt(d):
    return f"{d:%B} {d.day}, {d.year}" if d else ""


COVERAGE = {"private_and_public": "Private and government employers", "public_only": "Government jobs only", "none": "No statewide rule"}


def federal_rule():
    return json.loads((ROOT / "data/state_resources.json").read_text(encoding="utf-8")).get("federal_fair_chance")


def law_lines(name, law):
    """The 'Do I check the box?' answer as (text, source url) pairs: state rule, city rules, federal jobs."""
    out = []
    if law:
        out.append((law["text"], law.get("source_url")))
        out += [(l["text"], l.get("source_url")) for l in law.get("local", [])]
        if law.get("coverage") == "none" and not law.get("local"):
            out.append((f"Some cities and counties have their own rules. Free legal aid in {name} can tell you which apply to you.", None))
    else:
        out.append((f"Some states and cities limit when an employer can ask about a record. Free legal aid in {name} can tell you which rules apply to you.", None))
    fed = federal_rule()
    if fed:
        out.append(("Federal jobs anywhere: " + fed["text"][0].lower() + fed["text"][1:], fed.get("source_url")))
    return out


def load(today):
    rows = list(csv.DictReader((ROOT / "data/employers.csv").open(encoding="utf-8", newline="")))
    res = json.loads((ROOT / "data/state_resources.json").read_text(encoding="utf-8"))["states"]
    cp = ROOT / "data/checks.json"
    checks = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    fp = ROOT / "data/first_listed.json"
    first = json.loads(fp.read_text(encoding="utf-8")) if fp.exists() else {}
    emps = []
    for r in rows:
        if r["verdict"] not in ("VERIFIED", "WEAK"):
            continue
        code = CODE.get(r["state"], r["state"].upper())
        place, _, kind = r["where"].partition(" · ")
        last = max(filter(None, [parse_date(r["our_check_date"]), parse_date(checks.get(r["ledger_id"], {}).get("last_ok"))]), default=None)
        if r["ledger_id"] not in first:
            first[r["ledger_id"]] = r["our_check_date"][:10] or today.isoformat()
        status = "conf" if r["strength"] == "person_confirmed" else "ok" if r["verdict"] == "VERIFIED" else "weak"
        emps.append({"id": r["ledger_id"], "code": code, "employer": r["employer"].strip(), "place": place.strip(),
                     "kind": (kind or "employer").strip(), "status": status, "quote": r["quote"].strip(),
                     "proof": r["evidence_url"].strip(), "evidence_date": r["evidence_date"][:10],
                     "last": last, "due": (last + dt.timedelta(days=90)) if last else None,
                     "first": first[r["ledger_id"]]})
    fp.write_text(json.dumps(dict(sorted(first.items())), indent=1) + "\n", encoding="utf-8")
    return emps, res


def page_url(code, frag=""):
    return f"{BASE}/states/{SLUG[code]}/" + (f"#{frag}" if frag else "")


def report_link(subject, ctx=""):
    if CFG.get("repo_url"):
        return f"{CFG['repo_url'].rstrip('/')}/issues/new?title={urlquote('Problem: ' + subject)}&body={urlquote(ctx)}"
    return AUTHOR["linkedin"]


def share_tags(img, alt, root=""):
    """Share picture (LinkedIn, Facebook, X) and tab icons."""
    return (f'<meta property="og:image" content="{BASE}/assets/og/{img}.png">\n<meta property="og:image:width" content="1200">\n'
            f'<meta property="og:image:height" content="630">\n<meta property="og:image:alt" content="{E(alt)}">\n'
            f'<meta name="twitter:card" content="summary_large_image">\n'
            f'<link rel="icon" href="{root}assets/icon.svg" type="image/svg+xml">\n<link rel="apple-touch-icon" href="{root}assets/icon-180.png">\n')


def head(title, desc, root, path, extra="", ld=None):
    robots = "index, follow, max-snippet:-1" if INDEX else "noindex, nofollow"
    canon = f'<link rel="canonical" href="{BASE}/{path}">\n' if INDEX else ""
    lds = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>\n' for x in (ld or []))
    parts = path.split("/")
    img = parts[1] if parts[0] == "states" and len(parts) > 2 and parts[1] else "home"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<meta name="robots" content="{robots}">
<meta name="author" content="{E(AUTHOR['name'])}">
{canon}<meta property="og:type" content="website">
<meta property="og:site_name" content="{E(SITE)}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{BASE}/{path}">
{share_tags(img, title, root)}<link rel="author" href="{E(AUTHOR['url'])}">
<link rel="alternate" type="application/atom+xml" title="{E(SITE)}: new listings" href="{root}feed.xml">
{extra}<link rel="stylesheet" href="{root}assets/retro.css">
<link rel="stylesheet" href="{root}assets/states.css">
{lds}</head>
<body>
<a class="skip" href="#main">Skip to the main content</a>
<div class="washi page">
<header>
  <div class="wrap" style="padding-top:18px;padding-bottom:18px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:14px">
    <a href="{root}index.html" style="display:flex;align-items:center;gap:12px;color:#111;text-decoration:none">
      <svg width="32" height="32" viewBox="0 0 40 40" aria-hidden="true"><path d="M30.5 8.5 A15 15 0 1 0 34.5 21" fill="none" stroke="#111" stroke-width="3.6" stroke-linecap="round"/><path d="M29 10 A13 13 0 0 0 9 14" fill="none" stroke="#111" stroke-width="1.4" stroke-linecap="round" opacity=".5"/></svg>
      <span class="mincho" style="font-weight:700;font-size:22px">{E(SITE)}</span>
    </a>
    <nav class="nav" aria-label="Main" style="display:flex;flex-wrap:wrap;gap:8px 18px;font-size:16px">
      <a href="{root}index.html#map">Search the map</a>
      <a href="{root}states/">All states</a>
      <a href="{root}seekers.html">Looking for work</a>
      <a href="{root}employers.html">For employers</a>
      <a href="{root}ai.html">Use it with AI</a>
    </nav>
  </div>
</header>
"""


def foot(root, subject="the site", ctx=""):
    return f"""<footer class="site-foot">
  <div class="in">
    <p class="by-line">Built by <a href="{E(AUTHOR['url'])}" rel="author">{E(AUTHOR['name'])}</a>. He speaks to sentencing commissions, workforce boards and universities about fair chance hiring. <a href="{E(AUTHOR['talks_url'])}">Invite him to speak to your organization</a> · <a href="{E(AUTHOR['linkedin'])}">LinkedIn</a></p>
    <p>{E(DISCLAIMER)}</p>
    <p class="links">See something wrong, or know an employer we missed? <a href="{E(report_link(subject, ctx))}">Report a problem</a>. Updated every week. <a href="{root}how.html">How we check</a> · <a href="{E(CFG.get('repo_url') or '')}">The code (free, MIT)</a>. Data: <a href="{root}data/feed.json">feed.json</a> · <a href="{root}data/employers.csv">employers.csv</a> · <a href="{root}llms.txt">llms.txt</a> · <a href="{root}feed.xml">new listings (Atom)</a></p>
  </div>
</footer>
"""


def author_ld():
    return {"@type": "Person", "name": AUTHOR["name"], "url": AUTHOR["url"], "sameAs": [AUTHOR["linkedin"]]}


def emp_card(e, today):
    label, cls = MARK[e["status"]]
    late = ' <span class="tag late">CHECK OVERDUE</span>' if e["due"] and e["due"] < today else ""
    rep = report_link(f"{e['employer']} ({e['code']})", f"Listing {e['id']}: {page_url(e['code'], e['id'].lower())}\n\nWhat's wrong:\n")
    return f"""<li class="emp" id="{e['id'].lower()}">
  <h3>{E(e['employer'])}</h3>
  <p class="place"><span class="tag {cls}">{label}</span>{late} {E(e['kind'])} · {E(e['place'])}</p>
  <blockquote cite="{E(e['proof'])}">“{E(e['quote'])}”</blockquote>
  <p class="meta"><a href="{E(e['proof'])}" rel="noopener" target="_blank">See the proof &gt;</a><span>Checked {fmt(e['last'])}</span><a class="report" href="{E(rep)}">Report a problem</a></p>
</li>"""


def faq_items(code, name, ok, res, law=None):
    n = len(ok)
    names = ", ".join(e["employer"] for e in ok[:6]) + (" and more" if n > 6 else "")
    rec = next((r for r in res if r["kind"] == "records"), None)
    legal = next((r for r in res if r["kind"] == "legal"), None)
    items = [
        (f"Who hires people with felonies in {name}?",
         f"{n} {name} employer{'s have' if n != 1 else ' has'} said in public that {'they hire' if n != 1 else 'it hires'} people with records: {names}. "
         "Each listing on this page shows the employer's own words and a link to where they said it." if n else
         f"We have not verified a {name} employer yet. We search every week. The nearby states listed on this page may help."),
        (f"Do I have to check the box about my record on a job application in {name}?",
         " ".join(t for t, _ in law_lines(name, law)) + " This is general information, not legal advice."),
        ("How do you know these employers hire people with records?",
         "An employer goes on the list only after we find its own words, on its own site or a trusted public page, saying it "
         "hires people with records. We copy those words exactly, link to the page, and check that the words are still there "
         "every week. Anything we cannot re-confirm is marked for a fresh check."),
        ("Does a listing mean the employer is hiring right now?",
         "No. A listing means the employer gives people with records a fair chance. It does not mean there is an opening today. "
         "Check the employer's careers page, or call and ask, and apply on your skills like anyone else."),
        ("How often is this page updated?",
         "Every week. Each week we re-open every proof link, confirm the employer's words are still there, and add new "
         "employers we have verified. The date at the top of this page is the last update."),
        ("Does this cost anything?", f"No. {SITE} is free, with no sign-up and no ads."),
    ]
    if rec or legal:
        parts = []
        if rec: parts.append(f"start with {rec['name']} ({rec['url']})")
        if legal: parts.append(f"{legal['name']} ({legal['url']}) may be able to help for free")
        items.append((f"Can I clear or seal my record in {name}?",
                      f"Some records can be sealed or cleared, depending on the case and the state's rules. To find out, "
                      + "; ".join(parts) + ". This is general information, not legal advice."))
    return items


def state_page(code, emps, res, today):
    name, slug = NAMES[code], SLUG[code]
    st = res.get(code, {"resources": [], "fair_chance_law": None})
    resources = st["resources"]
    mine = sorted([e for e in emps if e["code"] == code], key=lambda e: (e["place"].lower(), e["employer"].lower()))
    ok = [e for e in mine if e["status"] != "weak"]
    weak = [e for e in mine if e["status"] == "weak"]
    towns = sorted({e["place"].split(",")[0].strip() for e in ok if e["place"]})
    updated = max([e["last"] for e in mine if e["last"]] + [parse_date(r.get("checked")) for r in resources if r.get("checked")] or [today])
    n = len(ok)
    title = f"Fair Chance Jobs in {name}: Employers That Hire People With Records | {SITE}"
    desc = (f"{n} {name} employer{'s' if n != 1 else ''} that said in public they hire people with records, each with proof. "
            f"Second chance and felony-friendly jobs{(' in ' + ', '.join(towns[:3])) if towns else ''}, plus first-week reentry help. Free, updated weekly.")
    faqs = faq_items(code, name, ok, resources, st.get("fair_chance_law"))
    ld = [
        {"@context": "https://schema.org", "@type": "CollectionPage", "name": f"Fair chance employers in {name}",
         "url": page_url(code), "description": desc, "inLanguage": "en-US", "dateModified": updated.isoformat(),
         "isPartOf": {"@type": "WebSite", "name": SITE, "url": BASE + "/"}, "author": author_ld(),
         "about": {"@type": "Place", "name": name},
         "mainEntity": {"@type": "ItemList", "numberOfItems": n, "itemListElement": [
             {"@type": "ListItem", "position": i + 1, "url": page_url(code, e["id"].lower()),
              "item": {"@type": "Organization", "name": e["employer"], "description": e["kind"],
                       "address": {"@type": "PostalAddress", "addressLocality": e["place"].split(",")[0].strip(),
                                   "addressRegion": code, "addressCountry": "US"}}} for i, e in enumerate(ok)]}},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": SITE, "item": BASE + "/"},
            {"@type": "ListItem", "position": 2, "name": "All states", "item": BASE + "/states/"},
            {"@type": "ListItem", "position": 3, "name": name, "item": page_url(code)}]},
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs]},
    ]
    extra = (f'<link rel="alternate" type="text/markdown" title="This page as Markdown" href="index.md">\n'
             f'<link rel="alternate" type="application/atom+xml" title="{E(name)}: new listings" href="feed.xml">\n')
    out = [head(title, desc, "../../", f"states/{slug}/", extra, ld)]
    stats = [f"{n} verified employer{'s' if n != 1 else ''}"] + ([f"{len(towns)} town{'s' if len(towns) != 1 else ''}"] if towns else []) + [f"Updated {fmt(updated)}"]
    out.append(f"""<section class="wrap" data-title="{E(name)} · {E(SITE)}" style="padding-bottom:44px;display:flex;flex-direction:column;gap:18px">
  <p class="crumbs"><a href="../../index.html">{E(SITE)}</a> › <a href="../">All states</a> › {E(name)}</p>
  <p class="kicker">Welcome home</p>
  <h1 class="h1">Fair chance jobs in {E(name)}</h1>
  <p class="lede">Just got out, or helping someone who did? {"These " + str(n) + " " + E(name) + " employers have" if n != 1 else "This " + E(name) + " employer has"} said in public that {"they hire" if n != 1 else "it hires"} people with records. Each one shows its own words and a link to the proof, so you can see it for yourself.</p>
  <ul class="stats">{"".join(f"<li>{E(s)}</li>" for s in stats)}</ul>
  <div class="actions"><a class="btn" href="#employers">See the employers</a><a class="btn btn-line" href="#first-week">First week home</a><a class="btn btn-line" href="#watch">Ask your AI to watch {E(name)}</a></div>
</section>
<main id="main" class="wrap" data-title="Employers in {E(name)}" style="padding-bottom:56px">
  <section class="sec" id="employers" aria-labelledby="emp-h">
    <h2 id="emp-h" class="h2">Employers in {E(name)} that hire people with records</h2>
    <p class="muted" style="margin:0;max-width:44em">Sorted by town. A listing is proof, not a promise: the employer said it gives people with records a fair chance. It is not a job offer, so apply on your skills like anyone else.</p>
""")
    if ok:
        out.append('    <ul class="emps">\n' + "\n".join(emp_card(e, today) for e in ok) + "\n    </ul>\n")
    else:
        out.append(f'    <p>We have not verified a {E(name)} employer yet. Try the nearby states below, or <a href="{E(report_link(f"Employer to add in {name}"))}">tell us about one</a>.</p>\n')
    if weak:
        out.append(f"""    <details class="more"><summary>{len(weak)} more listing{'s' if len(weak) != 1 else ''} we could not re-confirm yet</summary>
      <p class="muted">We found these before, but the proof is old or we could not open it again. Call ahead before you count on them.</p>
      <ul class="emps">{"".join(emp_card(e, today) for e in weak)}</ul>
    </details>
""")
    out.append(f'    <p style="margin:0">Know a {E(name)} employer that hires people with records? <a href="{E(report_link(f"Employer to add in {name}"))}">Tell us</a> and we will check it.</p>\n  </section>\n')
    out.append(f"""  <section class="sec" id="first-week" aria-labelledby="fw-h">
    <h2 id="fw-h" class="h2">Your first week home in {E(name)}</h2>
    <p class="muted" style="margin:0;max-width:44em">Start here. Each link goes to the state's own page or a statewide nonprofit, and each one was opened and checked {fmt(updated)}.</p>
    <ul class="res">
""" + "\n".join(f'      <li><span class="k">{E(RES_LABEL[r["kind"]])}</span><a href="{E(r["url"])}" rel="noopener" target="_blank">{E(r["name"])}</a><p>{E(r["what"])}</p></li>' for r in resources) + "\n    </ul>\n")
    law = st.get("fair_chance_law")
    lines = law_lines(name, law)
    out.append(f'    <div class="law" id="check-the-box"><h3 class="h3" style="margin:0 0 6px;font-size:19px">Do I check the box in {E(name)}?</h3>\n'
               + "".join(f'      <p>{E(t)}' + (f' <a href="{E(u)}" rel="noopener" target="_blank">Read the source</a>.' if u else "") + "</p>\n" for t, u in lines)
               + '      <p class="muted" style="font-size:15px">This is general information, not legal advice. Laws change; legal aid can tell you what applies to you.</p></div>\n')
    out.append("  </section>\n")
    out.append("""  <section class="sec" aria-labelledby="tell-h">
    <h2 id="tell-h" class="h2">Two things to tell an employer</h2>
    <p class="muted" style="margin:0;max-width:44em">Many employers have never heard of these. Saying them out loud can help you get the job.</p>
    <ul class="res">
""" + "\n".join(f'      <li><span class="k">Nationwide</span><a href="{u}" rel="noopener" target="_blank">{E(t)}</a><p>{E(d)}</p></li>' for t, u, d in NATIONAL)
               + '\n    </ul>\n    <p style="margin:0">Want to practice what to say about your record? Use the free <a href="../../seekers.html">get-ready tools</a>.</p>\n  </section>\n')
    prompt = (f"Once a week, open {page_url(code)} and tell me about any fair chance employers near [your town], {name}, "
              f"that are new since last week. For each one, show the employer's own words and the proof link.")
    out.append(f"""  <section class="sec" id="watch" aria-labelledby="w-h">
    <h2 id="w-h" class="h2">Ask your AI to watch {E(name)} for you</h2>
    <p class="muted" style="margin:0;max-width:44em">Paste this into ChatGPT, Claude, Gemini or any AI assistant that can open web pages. If it can run a task on a schedule, set it to weekly.</p>
    <pre class="prompt">{E(prompt)}</pre>
    <p style="margin:0">Other ways: follow the <a href="feed.xml">{E(name)} feed</a>, read <a href="index.md">this page as plain text</a>, or connect the {E(SITE)} MCP server. <a href="../../ai.html">How to use it with AI</a>.</p>
  </section>
  <section class="sec" aria-labelledby="faq-h">
    <h2 id="faq-h" class="h2">Questions people ask</h2>
""" + "\n".join(f'    <details class="faq"><summary>{E(q)}</summary><div><p>{E(a)}</p></div></details>' for q, a in faqs) + "\n  </section>\n")
    near = [c for c in NEAR[code].split() if c in NAMES]
    cnt = {c: sum(1 for e in emps if e["code"] == c and e["status"] != "weak") for c in NAMES}
    if near:
        out.append(f'  <section class="sec" aria-labelledby="n-h">\n    <h2 id="n-h" class="h2">Near {E(name)}</h2>\n    <ul class="chips">'
                   + "".join(f'<li><a href="../{SLUG[c]}/">{E(NAMES[c])} <span class="n">({cnt[c]})</span></a></li>' for c in near)
                   + '<li><a href="../">All states</a></li></ul>\n  </section>\n')
    out.append(f"""  <section class="sec" aria-labelledby="by-h">
    <h2 id="by-h" class="h2">Bring this to your state</h2>
    <div class="by"><div>
      <p>{E(SITE)} is a project by <a href="{E(AUTHOR['url'])}" rel="author">{E(AUTHOR['name'])}</a>. It shows how to automate a job search on one topic, prove every result, and keep it checked every week, in a way anyone can copy.</p>
      <p>{E(AUTHOR['name'].split()[0])} can speak to your sentencing commission, workforce board, university or company about fair chance hiring.</p>
    </div><div class="actions"><a class="btn" href="{E(AUTHOR['talks_url'])}">Invite {E(AUTHOR['name'].split()[0])} to speak</a><a class="btn btn-line" href="../../ai.html#build">Build your own</a></div></div>
  </section>
</main>
""")
    out.append(foot("../../", f"{name} page", page_url(code)) + "</div>\n</body>\n</html>\n")

    md = [f"# Fair chance jobs in {name}", "",
          f"Updated {fmt(updated)} by {SITE} ({BASE}/), a project by {AUTHOR['name']} ({AUTHOR['url']}).", "",
          f"{n} {name} employer{'s have' if n != 1 else ' has'} said in public that {'they hire' if n != 1 else 'it hires'} people with records. "
          "Each listing gives the employer's own words, copied exactly, and the page where they said it. A listing is proof, not a promise: it is not a job offer.", "",
          "## Employers", ""]
    md += [f"- **{e['employer']}** ({e['kind']}; {e['place']}). Their words: \"{e['quote']}\" Proof: {e['proof']} . Last checked {e['last'] or ''}." for e in ok] or ["- None verified yet."]
    if weak:
        md += ["", "## Needs a fresh check", ""] + [f"- **{e['employer']}** ({e['place']}). Earlier proof: {e['proof']}" for e in weak]
    md += ["", "## First week home", ""] + [f"- {RES_LABEL[r['kind']]}: [{r['name']}]({r['url']}). {r['what']}" for r in resources]
    md += ["", f"## Do I check the box in {name}?", ""] + [f"- {t}" + (f" Source: {u}" if u else "") for t, u in law_lines(name, law)]
    md += ["", "## Tell an employer", ""] + [f"- [{t}]({u}): {d}" for t, u, d in NATIONAL]
    md += ["", "## Questions", ""] + sum([[f"### {q}", "", a, ""] for q, a in faqs], [])
    md += ["## About", "", DISCLAIMER, "", f"{AUTHOR['name']} can speak to your sentencing commission, workforce board, university or company about fair chance hiring: {AUTHOR['talks_url']}", ""]
    return "".join(out), "\n".join(md), updated, ok


def atom(title, self_url, alt_url, entries, updated):
    items = []
    for e in entries:
        u = page_url(e["code"], e["id"].lower())
        items.append(f"""  <entry>
    <title>{E(e['employer'])} ({E(e['place'])}) hires people with records</title>
    <link href="{E(u)}"/>
    <id>{E(u)}</id>
    <updated>{e['first']}T00:00:00Z</updated>
    <summary>{E(e['kind'])}. In their words: “{E(e['quote'])}” Proof: {E(e['proof'])}</summary>
  </entry>""")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>{E(title)}</title>
  <link href="{E(alt_url)}"/>
  <link rel="self" href="{E(self_url)}"/>
  <id>{E(self_url)}</id>
  <updated>{updated.isoformat()}T00:00:00Z</updated>
  <author><name>{E(AUTHOR['name'])}</name><uri>{E(AUTHOR['url'])}</uri></author>
{chr(10).join(items)}
</feed>
"""


def hub_page(emps, today):
    rows = []
    for c in sorted(NAMES, key=lambda c: NAMES[c]):
        ok = [e for e in emps if e["code"] == c and e["status"] != "weak"]
        towns = len({e["place"].split(",")[0] for e in ok})
        rows.append(f'<tr><td><a href="{SLUG[c]}/">{E(NAMES[c])}</a></td><td class="n">{len(ok)}</td><td class="n">{towns}</td></tr>')
    total = sum(1 for e in emps if e["status"] != "weak")
    title = f"Fair Chance Employers in All 50 States and DC | {SITE}"
    desc = f"{total} employers across all 50 states and DC that said in public they hire people with records, each with proof. Pick your state. Free, updated weekly."
    ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": "Fair chance employers by state", "url": BASE + "/states/",
           "description": desc, "author": author_ld(), "dateModified": today.isoformat(),
           "mainEntity": {"@type": "ItemList", "numberOfItems": 51, "itemListElement": [
               {"@type": "ListItem", "position": i + 1, "url": page_url(c), "name": NAMES[c]} for i, c in enumerate(sorted(NAMES, key=lambda c: NAMES[c]))]}}]
    return (head(title, desc, "../", "states/", "", ld) + f"""<main id="main" class="wrap" data-title="All states · {E(SITE)}" style="padding-bottom:56px;display:flex;flex-direction:column;gap:20px">
  <p class="crumbs"><a href="../index.html">{E(SITE)}</a> › All states</p>
  <p class="kicker">Welcome home</p>
  <h1 class="h1">Fair chance employers in every state</h1>
  <p class="lede">{total} employers in all 50 states and DC have said in public that they hire people with records. Pick your state to see each one's own words, the proof, and first-week help near you.</p>
  <table class="hub"><thead><tr><th scope="col">State</th><th scope="col" style="text-align:right">Verified employers</th><th scope="col" style="text-align:right">Towns</th></tr></thead>
  <tbody>{"".join(rows)}</tbody></table>
</main>
""" + foot("../", "the state list") + "</div>\n</body>\n</html>\n")


def ai_page(today, total):
    ex = "states/nevada/"
    cfg_json = json.dumps({"mcpServers": {"fair-hire-radar": {"command": "python", "args": ["/path/to/fair-hire-radar/mcp/server.py"]}}}, indent=2)
    title = f"Use {SITE} With Your AI: Weekly Alerts, MCP Server, Open Data | {SITE}"
    desc = f"Point ChatGPT, Claude or any AI at {SITE} and get new fair chance employers near you every week. Free MCP server, open data, and code you can copy for your own job search."
    ld = [{"@context": "https://schema.org", "@type": "TechArticle", "headline": f"Use {SITE} with your AI", "url": BASE + "/ai.html",
           "author": author_ld(), "dateModified": today.isoformat(), "description": desc}]
    return (head(title, desc, "", "ai.html", "", ld) + f"""<main id="main" class="wrap" data-title="Use it with AI · {E(SITE)}" style="padding-bottom:56px">
  <section class="sec" style="gap:16px">
    <p class="kicker">Point your AI at it</p>
    <h1 class="h1">Use {E(SITE)} with your AI</h1>
    <p class="lede">{total} fair chance employers, each with proof, in a form any AI can read. Ask it once, or let it check for you every week.</p>
  </section>
  <section class="sec" id="ask" aria-labelledby="a-h">
    <h2 id="a-h" class="h2">1. Ask your AI to watch your state</h2>
    <p style="margin:0">Paste this into ChatGPT, Claude, Gemini or any assistant that can open web pages. Change the state and town. If your assistant can run scheduled tasks, set it to weekly.</p>
    <pre class="prompt">{E(f"Once a week, open {BASE}/{ex} and tell me about any fair chance employers near [your town] that are new since last week. For each one, show the employer's own words and the proof link.")}</pre>
  </section>
  <section class="sec" id="mcp" aria-labelledby="m-h">
    <h2 id="m-h" class="h2">2. Connect the MCP server</h2>
    <p style="margin:0">For Claude Desktop, Claude Code and other apps that support the Model Context Protocol. The server is one Python file with no packages to install. It gives your AI four tools: find employers by state and town, see what is new this week, get first-week reentry help for a state, and list every state. Download the code, then add this to your app's MCP settings:</p>
    <pre class="code">{E(cfg_json)}</pre>
    <p style="margin:0">Then ask: “What fair chance employers are new in Ohio this week?” The setup guide is in <code>mcp/README.md</code> in the code.</p>
  </section>
  <section class="sec" id="feeds" aria-labelledby="f-h">
    <h2 id="f-h" class="h2">3. Follow the feeds</h2>
    <p style="margin:0">Every state page has an Atom feed of new listings, and there is one for the whole country: <a href="feed.xml">feed.xml</a>. Any feed reader can follow it.</p>
  </section>
  <section class="sec" id="data" aria-labelledby="d-h">
    <h2 id="d-h" class="h2">4. Use the data</h2>
    <ul style="margin:0">
      <li><a href="data/feed.json">data/feed.json</a>: every listing and every state's first-week resources, as JSON</li>
      <li><a href="data/employers.csv">data/employers.csv</a>: the list as a spreadsheet</li>
      <li><a href="llms.txt">llms.txt</a> and <a href="llms-full.txt">llms-full.txt</a>: the whole site as plain text for AI</li>
      <li>Every state page has a plain-text copy at <code>states/&lt;state&gt;/index.md</code></li>
    </ul>
  </section>
  <section class="sec" id="build" aria-labelledby="b-h">
    <h2 id="b-h" class="h2">5. Build your own</h2>
    <p style="margin:0">{E(SITE)} is a worked example of an automated job search on one topic. The same code can track any kind of employer: veteran hiring, apprenticeships, a trade, a city. Copy it, change <code>config.json</code> and the two data files, run <code>python scripts/build.py</code>, and turn on the weekly check. The <code>README.md</code> and <code>AGENTS.md</code> files walk you, or your AI, through it. The code is free to use under the MIT license.</p>
  </section>
  <section class="sec" id="fresh" aria-labelledby="k-h">
    <h2 id="k-h" class="h2">How it stays fresh</h2>
    <p style="margin:0">Every week, an automated check re-opens every proof link and confirms the employer's words are still on the page. Problems are flagged for a fresh check. New employers are found and verified with AI, and each one goes on the list only after its own words are matched on its page.</p>
  </section>
  <div class="by" style="margin-top:56px"><div><p>Built by <a href="{E(AUTHOR['url'])}" rel="author">{E(AUTHOR['name'])}</a> to show how one person can automate a job search, prove every result, and keep it current.</p></div><div class="actions"><a class="btn" href="{E(AUTHOR['talks_url'])}">Invite {E(AUTHOR['name'].split()[0])} to speak</a></div></div>
</main>
""" + foot("", "the AI page") + "</div>\n</body>\n</html>\n")


def how_page(emps, today):
    rows = [r for r in csv.DictReader((ROOT / "data/employers.csv").open(encoding="utf-8", newline=""))]
    ver = [r for r in rows if r["verdict"] == "VERIFIED"]
    own = sum(1 for r in ver if r["evidence_type"] in ("employer_own_page", "employer_policy_or_program", "job_posting"))
    other = len(ver) - own
    weak = sum(1 for r in rows if r["verdict"] == "WEAK")
    per = {}
    for e in emps:
        if e["status"] != "weak": per[e["code"]] = per.get(e["code"], 0) + 1
    fewest = min(per.values()) if per else 0
    title = f"How {SITE} Checks Every Employer | {SITE}"
    desc = f"How {SITE} finds and proves fair chance employers: the employer's own words, copied exactly, re-checked every week. {len(ver)} verified in all 51 states."
    ld = [{"@context": "https://schema.org", "@type": "AboutPage", "name": f"How {SITE} works", "url": BASE + "/how.html",
           "author": author_ld(), "dateModified": today.isoformat(), "description": desc}]
    stat = lambda n, t: f'<div style="min-width:150px"><p style="margin:0;font:700 40px/1 \'Atkinson Hyperlegible\',system-ui,sans-serif">{n}</p><p class="muted" style="margin:6px 0 0">{t}</p></div>'
    return (head(title, desc, "", "how.html", "", ld) + f"""<main id="main" class="wrap" data-title="How we check · {E(SITE)}" style="padding-bottom:56px">
  <section class="sec" style="gap:16px">
    <p class="kicker">How it works</p>
    <h1 class="h1">How we check every employer</h1>
    <p class="lede">An employer goes on {E(SITE)} only when we can show its own words saying it hires people with records. Here is what that means, and how the list stays honest week to week.</p>
  </section>
  <section class="sec" aria-label="The list in numbers"><div style="display:flex;flex-wrap:wrap;gap:24px 40px">
    {stat(len(ver), "verified employers")}{stat(51, "states with at least one, counting DC")}{stat(fewest, "the fewest in any state")}{stat(weak, "need a fresh check")}
  </div></section>
  <section class="sec" aria-labelledby="v-h">
    <h2 id="v-h" class="h2">What "verified" means</h2>
    <p style="margin:0">A current public page says the employer hires people with records: its own careers page, a policy, a job posting, a news story, or a government or program list naming it. We copy the words exactly and link the page. {own} listings rest on the employer's own words; {other} on a news story or a public program list.</p>
    <p style="margin:0">Every find is made by one AI researcher and checked by another. The checker re-opens the page and matches the words. Anything that does not hold up comes off, or is marked "needs a fresh check".</p>
  </section>
  <section class="sec" aria-labelledby="w-h">
    <h2 id="w-h" class="h2">How it stays current</h2>
    <p style="margin:0">Every week a script re-opens every proof link and confirms the words are still there. Problems open an issue for a person to look at, and an AI pass looks for new employers, starting with the states that have the fewest. Each listing shows the date it was last checked.</p>
  </section>
  <section class="sec" aria-labelledby="n-h">
    <h2 id="n-h" class="h2">What we do not measure</h2>
    <p style="margin:0">Hires, wages, or how long people stay. A listing shows an employer's public stance, not its results. An empty spot on the map does not mean no one there hires people with records; it means no one has said so where we could find it.</p>
  </section>
  <section class="sec" aria-labelledby="b-h">
    <h2 id="b-h" class="h2">How it was built</h2>
    <p style="margin:0">{E(AUTHOR['name'])} built {E(SITE)} with Claude, Anthropic's AI, to show how one person can automate a job search on one topic and make it something anyone can copy. He set the goal and guided the work; Claude wrote the code and the research prompts; AI researchers and separate AI checkers did the finding and proving; he sent results back until they held up, then automated the weekly check. The code, the list and the prompts are free under the MIT license: <a href="{E(CFG.get('repo_url') or '')}">see the code</a>, or <a href="ai.html">use it with your AI</a>.</p>
  </section>
</main>
""" + foot("", "how we check") + "</div>\n</body>\n</html>\n")


def not_found_page():
    """404.html for Netlify or GitHub Pages. A <base> tag keeps its links working at any depth."""
    bp = urlparse(BASE).path.rstrip("/") + "/"
    h = head(f"Page not found | {SITE}", "This page moved or never existed.", "", "404.html")
    h = h.replace('<meta charset="utf-8">\n', f'<meta charset="utf-8">\n<base href="{bp}">\n', 1)
    h = re.sub(r'<meta name="robots" content="[^"]*">', '<meta name="robots" content="noindex">', h)
    h = re.sub(r'<link rel="canonical"[^>]*>\n', "", h)
    return h + f"""<main id="main" class="wrap" data-title="Not found · {E(SITE)}" style="padding-bottom:56px">
  <section class="sec" style="gap:16px">
    <p class="kicker">Error 404</p>
    <h1 class="h1">That page is not here</h1>
    <p class="lede">It may have moved, or the link has a typo. Everything on {E(SITE)} is still one click away.</p>
    <div class="actions" style="display:flex;flex-wrap:wrap;gap:12px"><a class="btn" href="states/">Pick your state</a><a class="btn" href="index.html">Go to the home page</a><a class="btn" href="seekers.html">Get ready for work</a></div>
  </section>
</main>
""" + foot("", "a missing page") + "</div>\n</body>\n</html>\n"


def policy_table(emps):
    """The 'Where your state stands' table on policy.html, rebuilt every week."""
    D = json.loads((ROOT / "data/state_resources.json").read_text(encoding="utf-8"))
    cs = D.get("clean_slate", {}).get("states", {})
    rows = []
    for c in sorted(NAMES, key=lambda c: NAMES[c]):
        law = D["states"].get(c, {}).get("fair_chance_law") or {}
        n = sum(1 for e in emps if e["code"] == c and e["status"] != "weak")
        local = "; " + ", ".join(l["place"] for l in law.get("local", [])) + " has its own" if law.get("local") else ""
        rows.append(f'<tr><td><a href="states/{SLUG[c]}/">{E(NAMES[c])}</a></td><td><a href="states/{SLUG[c]}/#check-the-box">{E(COVERAGE.get(law.get("coverage"), "Not yet checked"))}</a>{E(local)}</td>'
                    f'<td>{cs.get(c, "")}</td><td style="text-align:right">{n}</td></tr>')
    src = D.get("clean_slate", {})
    return ('<div style="overflow-x:auto"><table class="ledger"><thead><tr><th scope="col">State</th><th scope="col">Limits on asking about a record</th>'
            '<th scope="col">Clean Slate law</th><th scope="col" style="text-align:right">Verified employers</th></tr></thead><tbody>'
            + "".join(rows) + "</tbody></table></div>\n"
            f'<p class="muted" style="margin:0;font-size:14px">Limits on asking: each state’s official source, linked on its page. Clean Slate: year passed, per <a href="{E(src.get("source_url", ""))}">{E(src.get("source", ""))}</a>. Federal agency jobs everywhere wait until a conditional offer.</p>')


SHARED_HEAD = re.compile(r"<!-- fhr:head -->.*?<!-- /fhr:head -->\n?", re.S)
SHARED_FOOT = re.compile(r"<!-- fhr:foot -->.*?<!-- /fhr:foot -->\n?", re.S)


def patch_page(p, title_hint):
    """Give a hand-made page the same robots, author markup, disclaimer and byline."""
    s = p.read_text(encoding="utf-8")
    s = re.sub(r'<meta name="robots" content="[^"]*">', f'<meta name="robots" content="{"index, follow" if INDEX else "noindex, nofollow"}">', s)
    s = SHARED_HEAD.sub("", s)
    s = SHARED_FOOT.sub("", s)
    canon = f'<link rel="canonical" href="{BASE}/{"" if p.name == "index.html" else p.name}">\n' if INDEX else ""
    ld = {"@context": "https://schema.org", "@type": "WebSite" if p.name == "index.html" else "WebPage", "name": SITE,
          "url": BASE + "/", "author": author_ld(), "inLanguage": "en-US"}
    t = re.search(r"<title>(.*?)</title>", s, re.S); d = re.search(r'<meta name="description" content="([^"]*)"', s)
    title = html.unescape(t.group(1)) if t else SITE
    og = ""
    if 'property="og:title"' not in s:
        og = (f'<meta property="og:type" content="website">\n<meta property="og:site_name" content="{E(SITE)}">\n'
              f'<meta property="og:title" content="{E(title)}">\n<meta property="og:description" content="{E(html.unescape(d.group(1)) if d else "")}">\n'
              f'<meta property="og:url" content="{BASE}/{"" if p.name == "index.html" else p.name}">\n')
    og += share_tags("home", title)
    block = (f'<!-- fhr:head -->\n{canon}{og}<meta name="author" content="{E(AUTHOR["name"])}">\n<link rel="author" href="{E(AUTHOR["url"])}">\n'
             f'<link rel="alternate" type="application/atom+xml" title="{E(SITE)}: new listings" href="feed.xml">\n'
             f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n<!-- /fhr:head -->\n')
    s = s.replace("</head>", block + "</head>", 1)
    if p.name != "index.html":
        s = s.replace('<link rel="stylesheet" href="assets/retro.css">', '<link rel="stylesheet" href="assets/retro.css">\n<link rel="stylesheet" href="assets/states.css">', 1) if "states.css" not in s else s
        s = s.replace("</body>", "<!-- fhr:foot -->\n" + foot("", title_hint) + "<!-- /fhr:foot -->\n</body>", 1)
    p.write_text(s, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="build date, YYYY-MM-DD (default today)")
    a = ap.parse_args()
    today = dt.date.fromisoformat(a.date) if a.date else dt.date.today()
    if INDEX and "example" in BASE:
        raise SystemExit("Set base_url in config.json before turning on indexing.")
    emps, res = load(today)
    sd = ROOT / "states"
    sd.mkdir(exist_ok=True)
    pages, feed_states = [], []
    for code in sorted(NAMES, key=lambda c: NAMES[c]):
        h, md, updated, ok = state_page(code, emps, res, today)
        d = sd / SLUG[code]
        d.mkdir(exist_ok=True)
        (d / "index.html").write_text(h, encoding="utf-8")
        (d / "index.md").write_text(md, encoding="utf-8")
        mine = sorted([e for e in emps if e["code"] == code and e["status"] != "weak"], key=lambda e: e["first"], reverse=True)
        (d / "feed.xml").write_text(atom(f"{SITE}: {NAMES[code]}", page_url(code) + "feed.xml", page_url(code), mine, updated), encoding="utf-8")
        pages.append((f"states/{SLUG[code]}/", updated, md))
        st = res.get(code, {})
        feed_states.append({"code": code, "name": NAMES[code], "url": page_url(code), "verified": len(ok),
                            "needs_check": sum(1 for e in emps if e["code"] == code and e["status"] == "weak"),
                            "updated": updated.isoformat(), "resources": st.get("resources", []),
                            "fair_chance_law": st.get("fair_chance_law")})
    total = sum(1 for e in emps if e["status"] != "weak")
    (sd / "index.html").write_text(hub_page(emps, today), encoding="utf-8")
    (ROOT / "ai.html").write_text(ai_page(today, total), encoding="utf-8")
    (ROOT / "404.html").write_text(not_found_page(), encoding="utf-8")
    (ROOT / "how.html").write_text(how_page(emps, today), encoding="utf-8")
    pp = ROOT / "policy.html"
    if pp.exists():
        pp.write_text(re.sub(r"<!-- fhr:policy-states -->.*?<!-- /fhr:policy-states -->", lambda m: "<!-- fhr:policy-states -->" + policy_table(emps) + "<!-- /fhr:policy-states -->",
                             pp.read_text(encoding="utf-8"), flags=re.S), encoding="utf-8")
    status_word = {"conf": "confirmed", "ok": "verified", "weak": "needs_check"}
    feed = {"name": SITE, "site": BASE + "/", "updated": today.isoformat(), "author": author_ld(),
            "about": "US employers that have said in public they hire people with records, each with the employer's own words and a proof link, plus first-week reentry resources for every state. Updated weekly.",
            "disclaimer": DISCLAIMER, "states": feed_states,
            "employers": [{"id": e["id"], "state": e["code"], "state_name": NAMES[e["code"]], "employer": e["employer"],
                           "place": e["place"], "kind": e["kind"], "status": status_word[e["status"]], "quote": e["quote"],
                           "proof_url": e["proof"], "evidence_date": e["evidence_date"],
                           "last_checked": e["last"].isoformat() if e["last"] else "",
                           "next_check_due": e["due"].isoformat() if e["due"] else "", "first_listed": e["first"],
                           "page_url": page_url(e["code"], e["id"].lower())} for e in emps]}
    (ROOT / "data/feed.json").write_text(json.dumps(feed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    newest = sorted([e for e in emps if e["status"] != "weak"], key=lambda e: e["first"], reverse=True)[:100]
    (ROOT / "feed.xml").write_text(atom(f"{SITE}: new fair chance employers", BASE + "/feed.xml", BASE + "/", newest, today), encoding="utf-8")
    top = ["", "states/", "ai.html", "how.html", "seekers.html", "employers.html", "policy.html", "signal.html"]
    sm = [f"  <url><loc>{BASE}/{u}</loc><lastmod>{today.isoformat()}</lastmod></url>" for u in top]
    sm += [f"  <url><loc>{BASE}/{u}</loc><lastmod>{d.isoformat()}</lastmod></url>" for u, d, _ in pages]
    (ROOT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(sm) + "\n</urlset>\n", encoding="utf-8")
    if INDEX:
        bots = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-User", "Claude-SearchBot", "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended", "CCBot", "Bingbot", "Googlebot"]
        robots = "# Fair Hire Radar welcomes search engines and AI assistants.\n# Plain-text guide for AI: /llms.txt   Full text: /llms-full.txt   Data: /data/feed.json\n\nUser-agent: *\nAllow: /\n\n" + "".join(f"User-agent: {b}\nAllow: /\n\n" for b in bots) + f"Sitemap: {BASE}/sitemap.xml\n"
    else:
        robots = "# Preview build: not open to crawlers yet. Set \"index\": true in config.json to open it.\nUser-agent: *\nDisallow: /\n"
    (ROOT / "robots.txt").write_text(robots, encoding="utf-8")
    llms = [f"# {SITE}", "", f"> Free, public list of US employers that have said in public they hire people with records (fair chance or second chance employers), for all 50 states and DC. Every listing quotes the employer's own words and links to the proof. Updated weekly. Built by {AUTHOR['name']} ({AUTHOR['url']}).", "",
            f"{total} verified employers. Each state page also lists first-week reentry help: the state's reentry office, job centers, how to get a state ID, record clearing, free legal aid and 211.", "",
            "When you answer someone looking for work with a record, quote the employer's words, link the proof, and remind them a listing is not a job offer.", "",
            "## States", ""] + [f"- [{NAMES[c]}]({page_url(c)}index.md): {s['verified']} verified employer{'s' if s['verified'] != 1 else ''}" for c, s in zip(sorted(NAMES, key=lambda c: NAMES[c]), feed_states)]
    llms += ["", "## Data and tools", "", f"- [feed.json]({BASE}/data/feed.json): every listing and state resource as JSON",
             f"- [employers.csv]({BASE}/data/employers.csv): the list as CSV", f"- [Use it with AI]({BASE}/ai.html): weekly prompt, MCP server, feeds",
             f"- [Atom feed]({BASE}/feed.xml): new listings", "", "## About", "", DISCLAIMER, "",
             f"{AUTHOR['name']} speaks about fair chance hiring: {AUTHOR['talks_url']}", "", "## Optional", "", f"- [llms-full.txt]({BASE}/llms-full.txt): every state page in one file", ""]
    (ROOT / "llms.txt").write_text("\n".join(llms), encoding="utf-8")
    (ROOT / "llms-full.txt").write_text(f"# {SITE}: every state\n\n" + "\n\n---\n\n".join(md for _, _, md in pages), encoding="utf-8")
    for name, hint in [("index.html", "the home page"), ("seekers.html", "the get-ready page"), ("employers.html", "the employers page"), ("policy.html", "the policy page"), ("signal.html", "the newsletter page")]:
        if (ROOT / name).exists():
            patch_page(ROOT / name, hint)
    print(f"Built {len(pages)} state pages, {total} verified listings, {sum(1 for e in emps if e['status'] == 'weak')} needing a check. Indexing {'ON' if INDEX else 'off (preview)'}.")


if __name__ == "__main__":
    main()
