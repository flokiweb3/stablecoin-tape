"""Record the real running app with Chrome DevTools screencast, segment by segment.

Each segment is saved as JPEG frames plus an ffconcat file with real frame durations,
then converted to a 30 fps H.264 clip in media/raw/. No data is mocked: every frame is
the live dashboard served by app/main.py (or the terminal replay of a real API call).
"""
import asyncio, base64, json, subprocess, sys, time
from pathlib import Path
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8787"
ONLY = set(sys.argv[2].split(",")) if len(sys.argv) > 2 and sys.argv[2] else None
# Optional 3rd arg: prefix for the raw clip names, e.g. "live-" so recordings of the deployed
# site don't overwrite the local ones. The "repo" segment (public GitHub README page) only
# runs when it is named explicitly in the 2nd arg.
PREFIX = sys.argv[3] if len(sys.argv) > 3 else ""
REPO_URL = "https://github.com/flokiweb3/stablecoin-tape"
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "media" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

CURSOR_JS = """
document.addEventListener('DOMContentLoaded', () => {
  if (document.getElementById('__cur')) return;
  const c = document.createElement('div'); c.id='__cur';
  Object.assign(c.style,{position:'fixed',left:'0',top:'0',width:'22px',height:'22px',margin:'-11px 0 0 -11px',
    borderRadius:'50%',border:'2px solid rgba(230,237,243,.85)',background:'rgba(42,212,255,.18)',
    boxShadow:'0 0 0 6px rgba(42,212,255,.08)',pointerEvents:'none',zIndex:99999,transition:'opacity .3s',opacity:'0'});
  document.documentElement.appendChild(c);
  addEventListener('mousemove', e => { c.style.opacity='1'; c.style.transform=`translate(${e.clientX}px,${e.clientY}px)`; }, true);
  window.__hideCur = () => c.style.opacity='0';
});
"""

SCROLL_JS = """
async ([sel, offset, ms]) => {
  const el = typeof sel === 'number' ? null : document.querySelector(sel);
  const z = parseFloat(getComputedStyle(document.body).zoom) || 1;
  const start = scrollY;
  let target = el ? (start + el.getBoundingClientRect().top - offset) : sel;
  target = Math.max(0, Math.min(target, document.documentElement.scrollHeight - innerHeight));
  const t0 = performance.now();
  const ease = t => t < .5 ? 4*t*t*t : 1 - Math.pow(-2*t+2, 3)/2;
  await new Promise(res => { const step = now => { const t = Math.min(1,(now-t0)/ms);
    scrollTo(0, start + (target-start)*ease(t)); t < 1 ? requestAnimationFrame(step) : res(); }; requestAnimationFrame(step); });
}
"""

async def center(page, sel, nth=0):
    return await page.evaluate("""([s,n]) => { const e=document.querySelectorAll(s)[n]; if(!e) return null;
      const r=e.getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }""", [sel, nth])

async def hover(page, sel, nth=0, steps=30, dx=0):
    c = await center(page, sel, nth)
    if c: await page.mouse.move(c[0] + dx, c[1], steps=steps)

async def scroll(page, sel, offset=24, ms=1400):
    await page.evaluate(SCROLL_JS, [sel, offset, ms])

class Rec:
    def __init__(self, page): self.page = page
    async def start(self, name):
        self.name, self.frames = PREFIX + name, []
        self.cdp = await self.page.context.new_cdp_session(self.page)
        def on(p):
            self.frames.append((p["metadata"]["timestamp"], p["data"]))
            asyncio.ensure_future(self.cdp.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]}))
        self.cdp.on("Page.screencastFrame", on)
        self.t0 = time.time()
        await self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 95, "maxWidth": 1920, "maxHeight": 1080, "everyNthFrame": 1})
    async def stop(self):
        t1 = time.time()
        await self.cdp.send("Page.stopScreencast"); await asyncio.sleep(0.2)
        d = RAW / self.name; d.mkdir(exist_ok=True)
        for f in d.glob("*.jpg"): f.unlink()
        fr = sorted(self.frames)
        lines = ["ffconcat version 1.0"]
        for i, (ts, data) in enumerate(fr):
            p = d / f"{i:05d}.jpg"; p.write_bytes(base64.b64decode(data))
            nxt = fr[i+1][0] if i+1 < len(fr) else t1
            start = max(ts, self.t0) if i == 0 else ts
            lines += [f"file '{p.name}'", f"duration {max(0.001, nxt - start):.4f}"]
        lines.append(f"file '{d.name}/{(len(fr)-1):05d}.jpg'".replace(f"{d.name}/", ""))
        (d / "list.ffconcat").write_text("\n".join(lines) + "\n")
        out = RAW / f"{self.name}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(d / "list.ffconcat"),
                        "-vf", "fps=30,scale=1920:1080:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-crf", "14", "-preset", "medium",
                        "-t", f"{t1 - self.t0:.3f}", str(out)], check=True)
        print(f"{self.name}: {len(fr)} frames over {t1-self.t0:.1f}s ({len(fr)/(t1-self.t0):.1f} fps captured)", flush=True)

async def zoom(page, z):
    await page.evaluate(f"document.body.style.zoom='{z}'"); await page.wait_for_timeout(400)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome",
                                    args=["--no-sandbox", "--hide-scrollbars", "--force-color-profile=srgb"])
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        await ctx.add_init_script(CURSOR_JS)
        page = await ctx.new_page()
        r = Rec(page)
        want = lambda n: ONLY is None or n in ONLY

        if want("terminal"):
            await page.goto(BASE + "/static/terminal-demo.html", wait_until="networkidle")
            await r.start("terminal")
            await page.wait_for_selector("body[data-done='1']", timeout=60000)
            await page.wait_for_timeout(2500)
            await r.stop()

        await page.goto(BASE + "/?refresh=10", wait_until="networkidle")
        await page.wait_for_selector("body[data-ready='1']", timeout=60000)
        await page.add_style_tag(content="html{scrollbar-width:none}::-webkit-scrollbar{display:none}")
        await page.wait_for_timeout(1500)
        await page.mouse.move(1500, 600)

        if want("overview"):
            await zoom(page, 1); await scroll(page, 0, ms=10)
            await r.start("overview")
            await page.wait_for_timeout(1200)
            for i in range(6): await hover(page, ".kpi", i, steps=22); await page.wait_for_timeout(450)
            await hover(page, "#global tbody tr", 0, steps=30); await page.wait_for_timeout(700)
            await hover(page, "#bars .bar", 0, steps=35); await page.wait_for_timeout(900)
            await hover(page, "#bars .bar", 2, steps=25); await page.wait_for_timeout(1200)
            await r.stop()

        if want("fullscroll"):
            await zoom(page, 1); await scroll(page, 0, ms=10); await page.mouse.move(1700, 300)
            await r.start("fullscroll")
            await page.wait_for_timeout(800)
            await scroll(page, ".p-venues", 20, ms=2600); await page.wait_for_timeout(1200)
            await scroll(page, ".p-note", 200, ms=2200); await page.wait_for_timeout(1200)
            await scroll(page, 0, ms=2400); await page.wait_for_timeout(800)
            await r.stop()

        if want("global"):
            await zoom(page, 1.35); await scroll(page, ".p-global", 30, ms=10)
            await r.start("global")
            await page.wait_for_timeout(700)
            for i in range(5): await hover(page, "#global tbody tr", i, steps=18, dx=-250); await page.wait_for_timeout(650)
            await scroll(page, ".p-global .pf", 680, ms=2400)
            await hover(page, ".p-global .pf .attr", steps=30); await page.wait_for_timeout(1800)
            await r.stop()

        if want("venues"):
            await zoom(page, 1.15); await scroll(page, ".p-venues", 30, ms=10)
            await r.start("venues")
            await page.wait_for_timeout(700)
            for i in (0, 2, 3, 7): await hover(page, "#venues tbody tr", i, steps=22, dx=-200); await page.wait_for_timeout(900)
            await scroll(page, "#pools", 160, ms=2600)
            for i in (0, 1, 6): await hover(page, "#pools tbody tr", i, steps=22, dx=-150); await page.wait_for_timeout(800)
            await scroll(page, ".p-venues .pf", 680, ms=1800)
            await hover(page, ".p-venues .pf .attr", steps=28); await page.wait_for_timeout(1800)
            await r.stop()

        if want("insight"):
            await zoom(page, 1.35); await scroll(page, ".p-insight", 30, ms=10)
            await r.start("insight")
            await page.wait_for_timeout(900)
            await hover(page, "#headline", steps=30); await page.wait_for_timeout(1600)
            for i in (0, 2, 3, 1): await hover(page, "#bars .bar", i, steps=22); await page.wait_for_timeout(1000)
            await scroll(page, "#method", 360, ms=1800)
            await hover(page, "#method", steps=28); await page.wait_for_timeout(3000)
            await r.stop()

        if want("tape"):
            await zoom(page, 1.35); await scroll(page, ".p-tape", 30, ms=10)
            await page.mouse.move(1800, 500)
            await r.start("tape")
            await page.wait_for_timeout(2000)
            await hover(page, "#tape .trow", 0, steps=30); await page.wait_for_timeout(1500)
            await hover(page, "#tape .trow", 3, steps=20)
            await page.wait_for_timeout(22000)  # at least two live refreshes at refresh=10
            await r.stop()

        if want("note"):
            await zoom(page, 1.2); await scroll(page, ".p-note", 200, ms=10)
            await r.start("note")
            await page.wait_for_timeout(900)
            await hover(page, ".isnot div", 0, steps=30); await page.wait_for_timeout(1700)
            await hover(page, ".isnot div", 1, steps=30); await page.wait_for_timeout(1700)
            await hover(page, ".foot .attr", steps=30); await page.wait_for_timeout(2200)
            await r.stop()

        if ONLY is not None and "repo" in ONLY:
            gh = await ctx.new_page()
            await gh.goto(REPO_URL, wait_until="networkidle"); await gh.wait_for_timeout(1500)
            await gh.add_style_tag(content="html{scrollbar-width:none}::-webkit-scrollbar{display:none}")
            await gh.mouse.move(1300, 420)
            rr = Rec(gh)
            await rr.start("repo")
            await gh.wait_for_timeout(1400)
            await hover(gh, "a[title='README.md']", steps=30); await gh.wait_for_timeout(900)
            await scroll(gh, "article.markdown-body", 90, ms=1800); await gh.wait_for_timeout(1500)
            y = await gh.evaluate("""() => { const h=[...document.querySelectorAll('article.markdown-body h2')]
              .find(x => x.textContent.includes('Screenshots')); return h ? h.getBoundingClientRect().top + scrollY : 0; }""")
            await scroll(gh, max(0, y - 160), ms=2000); await gh.wait_for_timeout(1800)
            await rr.stop()
        await b.close()

asyncio.run(main())
