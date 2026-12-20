/* Fair Hire Radar: the opening screen. Windows asking "what do I do next?" pop in one by one.
   One click (or any key) clears them all and lets you in. Shown once per visit; add ?intro=1 to see it again.
   Skipped for links that go straight to a state, a search or a section. */
(function () {
  var box = document.getElementById("intro");
  if (!box) return;
  var q = new URLSearchParams(location.search);
  var force = q.get("intro") === "1";
  var seen = false;
  try { seen = sessionStorage.getItem("fhr-intro") === "1"; } catch (e) {}
  if (!force && (seen || q.has("state") || q.has("q") || location.hash)) return;
  var still = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var pops = Array.prototype.slice.call(box.querySelectorAll(".ipops .ipop"));
  pops.slice().reverse().forEach(function (w, i) { w.style.setProperty("--o", i); });
  document.documentElement.classList.add("intro-on");
  box.hidden = false;
  var go = document.getElementById("intro-go");
  go.focus({ preventScroll: true });
  var done = false;
  function close() {
    if (done) return;
    done = true;
    try { sessionStorage.setItem("fhr-intro", "1"); } catch (e) {}
    document.removeEventListener("keydown", onKey);
    box.classList.add("out");
    setTimeout(function () {
      box.hidden = true;
      document.documentElement.classList.remove("intro-on");
      var h = document.getElementById("home-h");
      if (h) h.focus({ preventScroll: true });
    }, still ? 0 : 900);
  }
  function onKey(e) {
    if (e.key === "Tab") { e.preventDefault(); go.focus(); return; }
    if (e.key === "Escape" || e.key === "Enter" || e.key === " ") { e.preventDefault(); close(); }
  }
  box.addEventListener("click", close);
  document.addEventListener("keydown", onKey);
})();
