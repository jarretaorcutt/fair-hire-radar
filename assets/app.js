// Use the same publication decisions as the state pages. Search terms stay in memory.
(function () {
  "use strict";

  const NAMES = {AL:"Alabama",AK:"Alaska",AZ:"Arizona",AR:"Arkansas",CA:"California",CO:"Colorado",CT:"Connecticut",DE:"Delaware",DC:"District of Columbia",FL:"Florida",GA:"Georgia",HI:"Hawaii",ID:"Idaho",IL:"Illinois",IN:"Indiana",IA:"Iowa",KS:"Kansas",KY:"Kentucky",LA:"Louisiana",ME:"Maine",MD:"Maryland",MA:"Massachusetts",MI:"Michigan",MN:"Minnesota",MS:"Mississippi",MO:"Missouri",MT:"Montana",NE:"Nebraska",NV:"Nevada",NH:"New Hampshire",NJ:"New Jersey",NM:"New Mexico",NY:"New York",NC:"North Carolina",ND:"North Dakota",OH:"Ohio",OK:"Oklahoma",OR:"Oregon",PA:"Pennsylvania",RI:"Rhode Island",SC:"South Carolina",SD:"South Dakota",TN:"Tennessee",TX:"Texas",UT:"Utah",VT:"Vermont",VA:"Virginia",WA:"Washington",WV:"West Virginia",WI:"Wisconsin",WY:"Wyoming"};
  // Tile map: [row, column] on a 12 x 8 grid.
  const GRID = {AK:[0,0],ME:[0,11],VT:[1,10],NH:[1,11],WA:[2,1],ID:[2,2],MT:[2,3],ND:[2,4],MN:[2,5],IL:[2,6],WI:[2,7],MI:[2,8],NY:[2,9],RI:[2,10],MA:[2,11],
    OR:[3,1],NV:[3,2],WY:[3,3],SD:[3,4],IA:[3,5],IN:[3,6],OH:[3,7],PA:[3,8],NJ:[3,9],CT:[3,10],
    CA:[4,1],UT:[4,2],CO:[4,3],NE:[4,4],MO:[4,5],KY:[4,6],WV:[4,7],VA:[4,8],MD:[4,9],DE:[4,10],
    AZ:[5,2],NM:[5,3],KS:[5,4],AR:[5,5],TN:[5,6],NC:[5,7],SC:[5,8],DC:[5,9],
    OK:[6,4],LA:[6,5],MS:[6,6],AL:[6,7],GA:[6,8],HI:[7,0],TX:[7,4],FL:[7,9]};
  const slugToCode = {};
  Object.keys(NAMES).forEach((c) => { slugToCode[NAMES[c].toLowerCase().replace(/ /g, "-")] = c; });

  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const host = (url) => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return ""; } };
  const fmtDate = (iso) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
    if (!m) return iso || "";
    return new Date(+m[1], +m[2] - 1, +m[3]).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  };
  const MARK = {
    verified: ["AUTOMATED LEAD", "t-ver", "No human review. Call the business about openings and hiring rules."],
    needs_check: ["NEEDS A CHECK", "t-weak", "The evidence is uncertain or unreadable. Contact the business directly."],
    historical: ["PAST EVIDENCE", "t-weak", "The posting came down, but this employer opened its door to people with records before. Still a lead: ask the business what applies today."]
  };
  let ALL = [], ver = {};
  const S = { st: "NV", scope: "verified", q: "" };

  function shade(n) {
    return n >= 6 ? "s6" : n >= 3 ? "s3" : n >= 1 ? "s1" : "s0";
  }

  function drawTiles() {
    const box = $("tiles");
    if (box.children.length) {
      for (const b of box.children) {
        b.classList.toggle("on", b.dataset.code === S.st);
        b.setAttribute("aria-pressed", String(b.dataset.code === S.st));
      }
      return;
    }
    box.replaceChildren(...Object.keys(GRID).map((c) => {
      const [r, col] = GRID[c], n = ver[c] || 0;
      const b = el("button", "tile " + shade(n) + (c === S.st ? " on" : ""));
      b.type = "button"; b.dataset.code = c;
      b.style.gridRow = String(r + 1); b.style.gridColumn = String(col + 1);
      b.setAttribute("aria-label", NAMES[c] + ": " + n + " leads");
      b.setAttribute("aria-pressed", c === S.st ? "true" : "false");
      b.append(document.createTextNode(c), el("small", null, n ? String(n) : "-"));
      b.addEventListener("click", () => { S.st = c; update(); });
      return b;
    }));
  }

  function card(r) {
    const [mark, tcls] = MARK[r.status];
    const a = el("article", "emp" + (r.status !== "verified" ? " is-weak" : ""));
    const top = el("div", "top");
    top.append(el("h3", null, r.employer));
    const tags = el("span", "tags");
    tags.append(el("b", "tag " + tcls, mark));
    top.append(tags);
    a.append(top);
    a.append(el("span", "where", r.place + " · " + r.kind + " · " + r.source_type));
    a.append(el("p", "quote", "“" + r.quote + "”"));
    const meta = el("div", "meta");
    const link = el("a", null, r.status === "historical" ? "Original link (may be offline)" : "Open source >");
    link.href = r.proof_url; link.rel = "noopener noreferrer"; link.target = "_blank";
    meta.append(link, el("span", "src", host(r.proof_url)),
      el("span", "dates", (r.source_date ? "Source from " + r.source_date : "Source date not listed") + " · " +
        (r.status === "historical" ? "Last recorded " : "Checked ") + fmtDate(r.last_checked)),
      el("span", null, "Automated · No human review · Contact the business directly"));
    a.append(meta);
    return a;
  }

  function update() {
    const { st, scope } = S;
    const q = S.q.trim().toLowerCase();
    drawTiles();
    $("state").value = st;
    $("scope").value = scope;
    const matches = ALL.filter(r => (!st || r.state === st) &&
      (!q || [r.employer, r.place, r.kind, r.state_name].join(" ").toLowerCase().includes(q)));
    const list = matches.filter(r => r.status === scope)
      .sort((a, b) => a.state.localeCompare(b.state) || a.employer.localeCompare(b.employer));
    for (const opt of $("scope").options) {
      const n = matches.filter(r => r.status === opt.value).length;
      opt.textContent = MARK[opt.value][0] + " (" + n + ")";
    }
    $("results").replaceChildren(...list.map(card));
    const sp = $("state-page");
    sp.href = st ? "states/" + NAMES[st].toLowerCase().replace(/ /g, "-") + "/" + (scope === "historical" ? "#history" : "") : "states/";
    sp.textContent = st ? "Open the full " + NAMES[st] + " page >" : "All 51 state pages >";
    $("res-t").textContent = (st ? NAMES[st] : "All states") + ": employers";
    $("count").textContent = list.length + (list.length === 1 ? " result" : " results");
    $("scope-note").textContent = MARK[scope][2];
    $("none").hidden = !!list.length;
    if (!list.length) {
      $("none-t").textContent = "No matches in this section.";
      $("none-x").textContent = "Change the section above or widen your search.";
      const chips = [];
      function chip(label, action) {
        const b = el("button", "b", label);
        b.type = "button";
        b.addEventListener("click", () => { action(); update(); });
        chips.push(b);
      }
      if (st) chip("Search all states", () => { S.st = ""; });
      if (q) chip("Clear search", () => { S.q = ""; $("q").value = ""; });
      $("near").replaceChildren(...chips);
    }
    const p = new URLSearchParams({ state: st || "all" });
    if (scope !== "verified") p.set("section", scope);
    history.replaceState(null, "", "?" + p + location.hash);
  }

  // System messages: OK / Yes / No / Retry close a window; one button brings them all back.
  const pops = Array.from(document.querySelectorAll("#pops .pop"));
  const reopen = $("reopen");
  pops.forEach((w) => w.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
    w.classList.add("closed"); reopen.hidden = false;
  })));
  reopen.addEventListener("click", () => { pops.forEach((w) => w.classList.remove("closed")); reopen.hidden = true; });

  // State list for the dropdown.
  Object.keys(NAMES).sort((a, b) => NAMES[a].localeCompare(NAMES[b])).forEach((c) => {
    const o = el("option", null, NAMES[c]); o.value = c; $("state").append(o);
  });

  fetch("data/feed.json", { cache: "no-cache" }).then(r => {
    if (!r.ok) throw Error("Feed unavailable");
    return r.json();
  }).then(data => {
    ALL = data.employers.concat(data.history || []);
    for (const row of data.states) ver[row.code] = row.verified;
    $("tb-v").textContent = data.employers.filter(r => r.status === "verified").length + " leads";
    $("tb-s").textContent = Object.values(ver).filter(Boolean).length + " of 51 states";
    $("last").textContent = fmtDate(data.updated);

    const p = new URLSearchParams(location.search);
    const ps = (p.get("state") || "").trim();
    if (ps.toLowerCase() === "all") S.st = "";
    else if (NAMES[ps.toUpperCase()]) S.st = ps.toUpperCase();
    else if (slugToCode[ps.toLowerCase()]) S.st = slugToCode[ps.toLowerCase()];
    if (p.get("q")) { S.q = p.get("q"); $("q").value = S.q; }
    if (p.get("evidence") === "all") S.scope = "needs_check";
    if (Object.hasOwn(MARK, p.get("section"))) S.scope = p.get("section");
    $("state").addEventListener("change", e => { S.st = e.target.value; update(); });
    $("scope").addEventListener("change", e => { S.scope = e.target.value; update(); });
    $("q").addEventListener("input", (e) => { S.q = e.target.value; update(); });
    update();
  }).catch(() => { $("count").textContent = "The employer list could not be loaded."; });
})();
