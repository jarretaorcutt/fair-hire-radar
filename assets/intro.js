// Each visible wallpaper window triggers its own synthesized two-tone bell.
(function () {
  "use strict";
  const box = document.getElementById("intro");
  const replay = document.getElementById("replay");
  const sound = document.getElementById("intro-sound");
  const skip = document.getElementById("intro-skip");
  const go = document.getElementById("intro-go");
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const Audio = window.AudioContext || window.webkitAudioContext;
  const pops = Array.from(box.querySelectorAll(".ipops .ipop"));
  pops.slice().reverse().forEach((w, i) => w.style.setProperty("--o", i));
  let ctx, closing = false, returnTo, generation = 0;
  const get = k => { try { return sessionStorage.getItem(k); } catch { return null; } };
  const set = (k,v) => { try { sessionStorage.setItem(k,v); } catch {} };

  function audioOff() {
    if (ctx) ctx.close().catch(() => {});
    ctx = null;
    sound.textContent = "Play with sound";
  }
  function ding() {
    if (!ctx || ctx.state !== "running" || closing || box.hidden || document.hidden) return;
    const t = ctx.currentTime;
    for (const [pitch, volume, decay] of [[932, .055, .21], [1397, .024, .15], [1869, .012, .09]]) {
      const osc = ctx.createOscillator(), env = ctx.createGain();
      osc.frequency.setValueAtTime(pitch, t);
      osc.frequency.exponentialRampToValueAtTime(pitch * .985, t + decay);
      env.gain.setValueAtTime(.0001, t);
      env.gain.linearRampToValueAtTime(volume, t + .006);
      env.gain.exponentialRampToValueAtTime(.0001, t + decay);
      osc.connect(env).connect(ctx.destination);
      osc.start(t);
      osc.stop(t + decay + .01);
    }
  }
  for (const pop of pops) {
    pop.addEventListener("animationstart", e => {
      if (e.animationName === "ipop" && !still.matches) ding();
    });
  }
  function restart() {
    box.classList.add("restart");
    void box.offsetWidth;
    box.classList.remove("restart");
  }
  function audioOn(explicit) {
    if (!Audio) return;
    try {
      if (!ctx) ctx = new Audio();
      const active = ctx;
      const ready = () => {
        if (ctx !== active || closing || box.hidden || active.state !== "running") return;
        sound.textContent = "Mute";
        if (explicit) {
          set("fhr-muted", "0");
          if (still.matches) ding();
          else restart();
        }
      };
      if (active.state === "running") ready();
      else if (explicit) active.resume().then(ready).catch(audioOff);
      else active.onstatechange = ready;
    } catch { audioOff(); }
  }
  function show(explicit) {
    generation++;
    closing = false;
    returnTo = explicit ? replay : document.getElementById("home-h");
    box.classList.remove("out");
    box.hidden = false;
    document.documentElement.classList.add("intro-on");
    skip.focus({preventScroll:true});
    if (explicit || (!still.matches && get("fhr-muted") !== "1")) audioOn(explicit);
  }
  function close() {
    if (closing || box.hidden) return;
    closing = true;
    const id = generation;
    set("fhr-intro", "1");
    audioOff();
    box.classList.add("out");
    setTimeout(() => {
      if (id !== generation) return;
      box.hidden = true;
      document.documentElement.classList.remove("intro-on");
      returnTo.focus({preventScroll:true});
    }, still.matches ? 0 : 900);
  }
  sound.hidden = !Audio;
  if (!Audio) replay.textContent = "Replay intro";
  replay.addEventListener("click", () => show(true));
  sound.addEventListener("click", e => {
    e.stopPropagation();
    if (sound.textContent === "Mute") {
      set("fhr-muted", "1");
      audioOff();
    } else audioOn(true);
  });
  box.addEventListener("click", close);
  document.addEventListener("keydown", e => {
    if (box.hidden) return;
    if (e.key === "Escape") { e.preventDefault(); close(); }
    if (e.key === "Tab") {
      const controls = [sound, skip, go].filter(b => !b.hidden);
      const i = controls.indexOf(document.activeElement);
      e.preventDefault();
      controls[(i + (e.shiftKey ? -1 : 1) + controls.length) % controls.length].focus();
    }
  });
  const q = new URLSearchParams(location.search);
  if (q.get("intro") === "1" || !(get("fhr-intro") || q.has("state") || q.has("q") || q.has("section") || location.hash)) show(false);
})();
