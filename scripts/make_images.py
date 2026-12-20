"""Make the share pictures (assets/og/*.png) and the phone icon (assets/icon-180.png).

Run it once after you change the site name, the look, or the list of states:
    python scripts/make_images.py
It needs Chrome, Chromium or Edge (set CHROME=/path/to/browser if it is not found). The pictures
hold no counts or dates, so the weekly build does not need to remake them.
"""
import html, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402  (names, slugs and config)

ROOT = build.ROOT
OUT = ROOT / "assets" / "og"
FONTS = "https://fonts.googleapis.com/css2?family=Pixelify+Sans:wght@500;700&family=Atkinson+Hyperlegible:wght@400;700&display=swap"


def browser():
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]:
        if Path(p).exists():
            return p
    for n in ["google-chrome", "chromium", "chromium-browser", "microsoft-edge"]:
        if shutil.which(n):
            return shutil.which(n)
    raise SystemExit("No Chrome, Chromium or Edge found. Set CHROME to its path.")


def shot(exe, page, out, w, h, prof):
    page_file = Path(prof) / "page.html"
    page_file.write_text(page, encoding="utf-8")
    subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                    f"--user-data-dir={prof}", f"--window-size={w},{h}", "--virtual-time-budget=6000",
                    f"--screenshot={out}", page_file.as_uri()], check=True, capture_output=True)


def card(kicker, headline):
    desk = re.search(r'\.desk\{[^}]*?background-image:(url\("data:image/svg\+xml,[^"]+"\))', (ROOT / "assets/home.css").read_text(encoding="utf-8"))
    pattern = desk.group(1) if desk else "none"
    size = 64 if len(headline) < 48 else 56
    E = html.escape
    return f"""<!doctype html><html><head><meta charset="utf-8"><link href="{FONTS}" rel="stylesheet"><style>
@font-face{{font-family:'FHR C';font-style:normal;font-weight:400 800;font-display:swap;src:url(https://fonts.gstatic.com/s/atkinsonhyperlegible/v12/9Bt73C1KxNDXMspQ1lPyU89-1h6ONRlW45G8Wbc9dCWP.woff2) format('woff2');unicode-range:U+0043}}
html,body{{margin:0;width:1200px;height:630px;overflow:hidden}}
body{{background:#16a3a3 {pattern};display:flex;align-items:center;justify-content:center;font-family:'Atkinson Hyperlegible',sans-serif;color:#111}}
.win{{width:1040px;background:#c0c0c0;border:3px solid;border-color:#fff #111 #111 #fff;box-shadow:inset -3px -3px #808080,14px 14px 0 #111}}
.bar{{height:54px;display:flex;align-items:center;justify-content:space-between;padding:0 10px 0 16px;background:#000080;color:#fff;font:700 30px 'FHR C','Pixelify Sans',monospace}}
.ctl{{display:flex;gap:8px}}.ctl i{{width:34px;height:30px;background:#c0c0c0;border:3px solid;border-color:#fff #111 #111 #fff}}
.in{{background:#fff;margin:10px;border:3px solid;border-color:#808080 #fff #fff #808080;padding:34px 44px 30px}}
.k{{display:inline-block;background:#ffd23f;border:3px solid #111;padding:4px 14px;font:700 24px 'FHR C','Pixelify Sans',monospace;letter-spacing:.03em}}
h1{{font:700 {size}px/1.08 'FHR C','Pixelify Sans',monospace;margin:20px 0 16px}}
p{{font-size:28px;line-height:1.35;margin:0;max-width:30em}}
.f{{display:flex;align-items:center;justify-content:space-between;margin-top:26px;font:700 25px 'FHR C','Pixelify Sans',monospace}}
.f span{{display:flex;align-items:center;gap:12px}}
</style></head><body><div class="win"><div class="bar"><span>Fair Hire Radar</span><span class="ctl"><i></i><i></i></span></div>
<div class="in"><span class="k">{E(kicker)}</span><h1>{E(headline)}</h1>
<p>Employers that said in public they hire people with records, each with its own words and the proof. Free, and checked every week.</p>
<div class="f"><span><img src="{(ROOT / 'assets/icon.svg').as_uri()}" width="44" height="44" alt="">{E(build.SITE)}</span><span>by {E(build.AUTHOR['name'])}</span></div></div></div>
</body></html>"""


def main():
    exe = browser()
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [("home", "A fair chance job search", "Who hires people with records in your state?")]
    for c, n in build.NAMES.items():
        place = "Washington, D.C." if c == "DC" else n
        jobs.append((build.SLUG[c], "Welcome home", f"Who hires people with records in {place}?"))
    with tempfile.TemporaryDirectory() as prof:
        for slug, k, h in jobs:
            shot(exe, card(k, h), str(OUT / f"{slug}.png"), 1200, 630, prof)
        icon = f'<!doctype html><html><body style="margin:0"><img src="{(ROOT / "assets/icon.svg").as_uri()}" width="180" height="180" style="display:block"></body></html>'
        shot(exe, icon, str(ROOT / "assets/icon-180.png"), 180, 180, prof)
    try:  # favicon.ico for browsers that ask for it at the site root (optional: needs Pillow)
        from PIL import Image
        Image.open(ROOT / "assets/icon-180.png").convert("RGBA").save(ROOT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    except ImportError:
        pass
    print(f"Made {len(jobs)} share pictures in assets/og, assets/icon-180.png and favicon.ico.")


if __name__ == "__main__":
    main()
