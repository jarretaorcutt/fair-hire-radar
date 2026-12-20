// Fair Hire Radar, retro desktop home: reads data/employers.csv and draws the state map,
// the results window and the closable system messages. No build step, no tracking.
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

  // RFC 4180 CSV parser: quoted fields, doubled quotes, commas and newlines inside quotes.
  function parseCSV(text) {
    const rows = [];
    let row = [], field = "", i = 0, q = false;
    while (i < text.length) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { field += '"'; i += 2; continue; } q = false; i++; continue; }
        field += c; i++; continue;
      }
      if (c === '"') { q = true; i++; continue; }
      if (c === ",") { row.push(field); field = ""; i++; continue; }
      if (c === "\r") { i++; continue; }
      if (c === "\n") { row.push(field); rows.push(row); row = []; field = ""; i++; continue; }
      field += c; i++;
    }
    if (field !== "" || row.length) { row.push(field); rows.push(row); }
    const head = rows.shift() || [];
    return rows.filter((r) => r.length > 1).map((r) => Object.fromEntries(head.map((h, k) => [h, r[k] || ""])));
  }

  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const host = (url) => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return ""; } };
  const fmtDate = (iso) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
    if (!m) return iso || "";
    return new Date(+m[1], +m[2] - 1, +m[3]).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  };
  const today = new Date().toISOString().slice(0, 10);

  const MARK = {
    person_confirmed: ["CONFIRMED", "t-conf", "v"],
    public_independent: ["VERIFIED", "t-ver", "v"],
    public_seed_only: ["VERIFIED", "t-ver", "v"],
    weak: ["NEEDS A CHECK", "t-weak", "w"]
  };

  let ALL = [], ver = {}, all = {};
  const S = { st: "NV", weak: false, q: "" };

  function shade(n) {
    return n >= 6 ? "s6" : n >= 3 ? "s3" : n >= 1 ? "s1" : "s0";
  }

  function drawTiles() {
    const box = $("tiles");
    box.replaceChildren(...Object.keys(GRID).map((c) => {
      const [r, col] = GRID[c], n = ver[c] || 0;
      const b = el("button", "tile " + shade(n) + (c === S.st ? " on" : ""));
      b.type = "button";
      b.style.gridRow = String(r + 1); b.style.gridColumn = String(col + 1);
      b.setAttribute("aria-label", NAMES[c] + ": " + n + " verified");
      b.setAttribute("aria-pressed", c === S.st ? "true" : "false");
      b.append(document.createTextNode(c), el("small", null, n ? String(n) : "-"));
      b.addEventListener("click", () => { S.st = c; update(); });
      return b;
    }));
  }

  function card(r) {
    const [mark, tcls, kind] = MARK[r.strength];
    const a = el("article", "emp" + (kind === "w" ? " is-weak" : ""));
    const top = el("div", "top");
    top.append(el("h3", null, r.employer));
    const tags = el("span", "tags");
    tags.append(el("b", "tag " + tcls, mark));
    if (r.next_check_due && r.next_check_due < today) tags.append(el("b", "tag t-weak", "CHECK OVERDUE"));
    top.append(tags);
    a.append(top);
    const parts = (r.where || "").split(" · ");
    let place = parts[0] || NAMES[r.code];
    if (!S.st && place.indexOf(NAMES[r.code]) < 0 && !new RegExp("\\b" + r.code + "$").test(place)) place += " · " + NAMES[r.code];
    a.append(el("span", "where", place + (parts[1] ? " · " + parts.slice(1).join(" · ") : "")));
    if (r.quote) a.append(el("p", "quote", "\u201c" + r.quote.replace(/^["\u201c]|["\u201d]$/g, "") + "\u201d"));
    const meta = el("div", "meta");
    if (r.evidence_url) {
      const link = el("a", null, "See the proof >");
      link.href = r.evidence_url; link.rel = "noopener noreferrer"; link.target = "_blank";
      meta.append(link, el("span", "src", host(r.evidence_url)));
    }
    meta.append(el("span", "dates", "Checked " + fmtDate(r.our_check_date)));
    a.append(meta);
    return a;
  }

  function near(code) {
    const [sr, sc] = GRID[code];
    return Object.keys(GRID).filter((c) => c !== code && (ver[c] || 0) > 0)
      .map((c) => ({ c, d: Math.abs(GRID[c][0] - sr) + Math.abs(GRID[c][1] - sc) }))
      .sort((a, b) => a.d - b.d || ver[b.c] - ver[a.c]).slice(0, 4).map((x) => x.c);
  }

  function chip(text, fn) { const b = el("button", "b", text); b.type = "button"; b.addEventListener("click", fn); return b; }

  function update() {
    const { st, weak } = S;
    const q = S.q.trim().toLowerCase();
    drawTiles();
    $("state").value = st;
    $("weak").checked = weak;
    const list = ALL.filter((r) => (!st || r.code === st) && (weak || r.kind === "v") &&
      (!q || (r.employer + " " + r.where + " " + NAMES[r.code]).toLowerCase().includes(q)))
      .sort((a, b) => (st ? 0 : a.code.localeCompare(b.code)) || (a.kind === b.kind ? a.employer.localeCompare(b.employer) : a.kind === "v" ? -1 : 1));
    $("results").replaceChildren(...list.map(card));
    const nv = list.filter((r) => r.kind === "v").length, nw = list.length - nv;
    const sp = $("state-page");
    if (sp) { sp.href = st ? "states/" + NAMES[st].toLowerCase().replace(/ /g, "-") + "/" : "states/"; sp.textContent = st ? "Open the full " + NAMES[st] + " page >" : "All 51 state pages >"; }
    $("res-t").textContent = (st ? NAMES[st] : "All states") + ": employers" + (q ? " matching \u201c" + S.q.trim() + "\u201d" : "");
    const allW = ALL.filter((r) => (!st || r.code === st) && r.kind === "w" && (!q || (r.employer + " " + r.where).toLowerCase().includes(q))).length;
    const needs = (n) => n + (n === 1 ? " needs" : " need") + " a check";
    $("count").textContent = nv + " verified" + (weak && nw ? " · " + needs(nw) : (!weak && allW ? " · " + allW + " more" + needs(allW).slice(String(allW).length) : ""));
    const none = $("none");
    none.hidden = list.length > 0;
    if (!list.length) {
      const chips = [];
      if (q) {
        $("none-t").textContent = "Nothing matches \u201c" + S.q.trim() + "\u201d" + (st ? " in " + NAMES[st] : "") + ".";
        $("none-x").textContent = "Check the spelling, or widen the search.";
        if (st) chips.push(chip("Search all states", () => { S.st = ""; update(); }));
        chips.push(chip("Clear the search", () => { S.q = ""; $("q").value = ""; update(); }));
      } else {
        $("none-t").textContent = "No verified employers in " + NAMES[st] + " yet.";
        $("none-x").textContent = (allW ? allW + (allW === 1 ? " is" : " are") + " waiting on a fresh check (tick the box above). " : "") + "We keep looking. Try a nearby state:";
        near(st).forEach((c) => chips.push(chip(NAMES[c] + " (" + ver[c] + ")", () => { S.st = c; update(); })));
      }
      $("near").replaceChildren(...chips);
    }
    const p = new URLSearchParams();
    if (st) p.set("state", st); else p.set("state", "all");
    if (S.q.trim()) p.set("q", S.q.trim());
    if (weak) p.set("evidence", "all");
    history.replaceState(null, "", "?" + p);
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

  fetch("data/employers.csv", { cache: "no-cache" }).then((r) => r.text()).then((text) => {
    ALL = parseCSV(text).filter((r) => MARK[r.strength] && slugToCode[r.state])
      .map((r) => Object.assign(r, { code: slugToCode[r.state], kind: MARK[r.strength][2] }));
    ALL.forEach((r) => { all[r.code] = (all[r.code] || 0) + 1; if (r.kind === "v") ver[r.code] = (ver[r.code] || 0) + 1; });
    const nV = ALL.filter((r) => r.kind === "v").length;
    $("tb-v").textContent = nV + " verified";
    $("tb-s").textContent = Object.keys(ver).length + " of 51 states";
    $("last").textContent = fmtDate(ALL.map((r) => r.our_check_date).filter(Boolean).sort().pop());

    const p = new URLSearchParams(location.search);
    const ps = (p.get("state") || "").trim();
    if (ps.toLowerCase() === "all") S.st = "";
    else if (NAMES[ps.toUpperCase()]) S.st = ps.toUpperCase();
    else if (slugToCode[ps.toLowerCase()]) S.st = slugToCode[ps.toLowerCase()];
    if (p.get("q")) { S.q = p.get("q"); $("q").value = S.q; }
    if (p.get("evidence") === "all") S.weak = true;

    $("state").addEventListener("change", (e) => { S.st = e.target.value; update(); });
    $("weak").addEventListener("change", (e) => { S.weak = e.target.checked; update(); });
    $("q").addEventListener("input", (e) => { S.q = e.target.value; update(); });
    update();
  }).catch(() => { $("count").textContent = "The employer list could not be loaded."; });
})();
