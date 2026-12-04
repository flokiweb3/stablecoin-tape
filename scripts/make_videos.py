"""Edit the real recordings (media/raw/*.mp4) into silent 1920x1080 H.264 videos (demo, post1, post2, post3).

Cards and captions are rendered with Pillow in the dashboard's style; ffmpeg does the rest.
No numbers appear on cards except the BUILDLOG lesson figures (observed 4 Dec 2026, 09:47 UTC);
every other number on screen comes from the live recording.
"""
import json, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
RAW, ASSETS, BUILD, OUT = ROOT/"media/raw", ROOT/"media/assets", ROOT/"media/build", ROOT/"media"
BUILD.mkdir(parents=True, exist_ok=True)
W, H, FPS = 1920, 1080, 30
BG = (7, 9, 12); PANEL = (14, 19, 26); LINE = (26, 34, 45); LINE2 = (35, 46, 59)
FG = (230, 237, 243); FG2 = (154, 167, 180); FG3 = (93, 107, 121)
MINT = (0, 229, 160); CYAN = (42, 212, 255); AMBER = (255, 181, 71)
INTER = str(ROOT/"static/fonts/Inter-Variable.ttf"); MONO = str(ROOT/"static/fonts/JetBrainsMono-Variable.ttf")

_fc = {}
def font(kind, size, wght=400):
    k = (kind, size, wght)
    if k not in _fc:
        f = ImageFont.truetype(INTER if kind == "i" else MONO, size)
        try:
            axes = f.get_variation_axes()
            vals = []
            for a in axes:
                n = a["name"].decode() if isinstance(a["name"], bytes) else str(a["name"])
                vals.append(min(max(size, a["minimum"]), a["maximum"]) if "ptical" in n else wght)
            f.set_variation_by_axes(vals)
        except Exception:
            pass
        _fc[k] = f
    return _fc[k]

def tw(d, s, f): return d.textlength(s, font=f)

def wrap(d, text, f, maxw):
    out = []
    for para in text.split("\n"):
        line = ""
        for w in para.split(" "):
            t = (line + " " + w).strip()
            if tw(d, t, f) <= maxw: line = t
            else: out.append(line); line = w
        out.append(line)
    return out

LOGO = Image.open(ASSETS/"coingecko-api-lockup-dark.png").convert("RGBA")

def badge(img, x_right=W-48, y_bottom=H-40, opaque=True):
    """'Data by CoinGecko API' badge with the official logo."""
    d = ImageDraw.Draw(img)
    f = font("i", 17, 500)
    lg = LOGO.resize((int(LOGO.width*26/LOGO.height), 26), Image.LANCZOS)
    label = "Data by"
    w = int(tw(d, label, f)) + 12 + lg.width + 32; h = 46
    x0, y0 = x_right - w, y_bottom - h
    if opaque:
        d.rounded_rectangle([x0, y0, x0+w, y0+h], 10, fill=(10, 13, 18, 235), outline=LINE2 + (255,))
    d.text((x0+16, y0+h/2), label, font=f, fill=FG2, anchor="lm")
    img.alpha_composite(lg, (int(x0+16+tw(d, label, f)+12), int(y0+(h-lg.height)/2)))

def brandmark(img, x=72, y=64):
    d = ImageDraw.Draw(img)
    for i, (hh, c) in enumerate([(12, MINT+(130,)), (30, MINT+(255,)), (20, CYAN+(255,))]):
        d.rectangle([x+i*11, y+30-hh, x+i*11+7, y+30], fill=c)
    f = font("m", 22, 700)
    d.text((x+46, y+15), "STABLECOIN", font=f, fill=FG, anchor="lm")
    d.text((x+46+tw(d, "STABLECOIN ", f)+4, y+15), "TAPE", font=f, fill=MINT, anchor="lm")

def background():
    img = Image.new("RGBA", (W, H), BG + (255,))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); g = ImageDraw.Draw(glow)
    g.ellipse([1150, -500, 2500, 500], fill=(42, 212, 255, 30)); g.ellipse([-500, 600, 700, 1500], fill=(0, 229, 160, 22))
    glow = glow.filter(ImageFilter.GaussianBlur(160)); img.alpha_composite(glow)
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(grid)
    for x in range(0, W, 64): d.line([(x, 0), (x, H)], fill=(255, 255, 255, 9))
    for y in range(0, H, 64): d.line([(0, y), (W, y)], fill=(255, 255, 255, 9))
    img.alpha_composite(grid)
    return img

def save(img, name):
    p = BUILD/name; img.save(p); return p

# ------------------------------------------------------------------ cards ----
def card(name, eyebrow, title, body=(), rows=(), mono_rows=False, foot=None, title_size=84, accent=MINT, cta=None):
    bg = background(); brandmark(bg); badge(bg)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(txt)
    x, maxw = 140, 1500
    blocks_h = 0
    fe, ft, fb = font("m", 22, 600), font("i", title_size, 700), font("i", 36, 400)
    tl = wrap(d, title, ft, maxw)
    bl = [l for b in body for l in (wrap(d, b, fb, 1400) + [""])]
    fr = font("m" if mono_rows else "i", 28 if mono_rows else 32, 500)
    est = 40 + len(tl)*int(title_size*1.12) + 30 + len(bl)*50 + len(rows)*62 + (90 if cta else 0)
    y = max(210, (H - est)//2)
    d.rectangle([x, y+6, x+6, y+28], fill=accent)
    d.text((x+22, y+17), eyebrow, font=fe, fill=accent, anchor="lm"); y += 72
    for l in tl:
        d.text((x, y), l, font=ft, fill=FG); y += int(title_size*1.12)
    y += 44
    for l in bl:
        if l: d.text((x, y), l, font=fb, fill=FG2)
        y += 50 if l else 18
    for r in rows:
        d.rounded_rectangle([x, y+8, x+10, y+18], 2, fill=CYAN)
        d.text((x+32, y), r, font=fr, fill=FG); y += 62
    if cta:
        y += 18
        fc = font("m", 34, 600); w = tw(d, cta, fc) + 60
        d.rounded_rectangle([x, y, x+w, y+74], 12, fill=(0, 229, 160, 28), outline=MINT+(255,), width=2)
        d.text((x+30, y+37), cta, font=fc, fill=MINT, anchor="lm"); y += 74
    if foot:
        d.text((x, H-150), foot, font=font("m", 20, 400), fill=FG3)
    return save(bg, f"{name}_bg.png"), save(txt, f"{name}_txt.png")

def caption(name, eyebrow, head, sub=None, inset=False):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    fe, fh, fs = font("m", 19, 600), font("i", 34, 600), font("m", 19, 400)
    maxw = 1180
    hl = wrap(d, head, fh, maxw); sl = wrap(d, sub, fs, maxw) if sub else []
    w = int(max([tw(d, eyebrow, fe)] + [tw(d, l, fh) for l in hl] + [tw(d, l, fs) for l in sl])) + 64
    h = 30 + 26 + len(hl)*44 + (12 + len(sl)*28 if sl else 0) + 26
    x0, y0 = 48, H - 40 - h
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ImageDraw.Draw(shadow).rounded_rectangle([x0, y0+10, x0+w, y0+h+10], 14, fill=(0, 0, 0, 150))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0, y0, x0+w, y0+h], 14, fill=(9, 12, 17, 238), outline=LINE2+(255,))
    d.rectangle([x0, y0+18, x0+4, y0+h-18], fill=MINT)
    y = y0 + 28
    d.text((x0+32, y), eyebrow, font=fe, fill=MINT); y += 34
    for l in hl: d.text((x0+32, y), l, font=fh, fill=FG); y += 44
    if sl:
        y += 8
        for l in sl: d.text((x0+32, y), l, font=fs, fill=CYAN); y += 28
    badge(img)
    return save(img, f"{name}_cap.png")

# ------------------------------------------------------------------ ffmpeg ----
X264 = ["-c:v", "libx264", "-preset", "slow", "-crf", "16", "-profile:v", "high", "-level", "4.1",
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", "60", "-bf", "2", "-movflags", "+faststart", "-an"]
FADE = 0.35

def run(args): subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + args, check=True)

def seg_card(name, dur, bg, txt):
    out = BUILD/f"seg_{name}.mp4"
    fc = (f"[0:v]format=rgba[b];[1:v]format=rgba,fade=t=in:st=0.15:d=0.6:alpha=1[t];"
          f"[b][t]overlay=0:0:format=auto,fade=t=in:st=0:d={FADE},fade=t=out:st={dur-FADE}:d={FADE},format=yuv420p[v]")
    run(["-loop", "1", "-t", str(dur), "-framerate", str(FPS), "-i", str(bg),
         "-loop", "1", "-t", str(dur), "-framerate", str(FPS), "-i", str(txt),
         "-filter_complex", fc, "-map", "[v]", "-t", str(dur)] + X264 + [str(out)])
    return out

def seg_rec(name, src, ss, dur, cap, inset=False):
    out = BUILD/f"seg_{name}.mp4"
    if inset:
        bgp = save(background(), f"{name}_insetbg.png")
        fc = (f"[1:v]format=rgba[b];[0:v]crop=1640:960:140:60,scale=1476:864:flags=lanczos[s];"
              f"[b][s]overlay=222:36[m];[2:v]format=rgba,fade=t=in:st=0.4:d=0.5:alpha=1[c];"
              f"[m][c]overlay=0:0,fade=t=in:st=0:d={FADE},fade=t=out:st={dur-FADE}:d={FADE},format=yuv420p[v]")
        inputs = ["-ss", str(ss), "-t", str(dur), "-i", str(RAW/f"{src}.mp4"),
                  "-loop", "1", "-t", str(dur), "-framerate", str(FPS), "-i", str(bgp)]
    else:
        fc = (f"[0:v]fps={FPS},format=rgba[s];[1:v]format=rgba,fade=t=in:st=0.4:d=0.5:alpha=1[c];"
              f"[s][c]overlay=0:0,fade=t=in:st=0:d={FADE},fade=t=out:st={dur-FADE}:d={FADE},format=yuv420p[v]")
        inputs = ["-ss", str(ss), "-t", str(dur), "-i", str(RAW/f"{src}.mp4")]
    run(inputs + ["-loop", "1", "-t", str(dur), "-framerate", str(FPS), "-i", str(cap),
                  "-filter_complex", fc, "-map", "[v]", "-t", str(dur)] + X264 + [str(out)])
    return out

def concat(segs, outname):
    lst = BUILD/f"{outname}.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    out = OUT/outname
    run(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out)])
    return out

# ------------------------------------------------------------------ scripts ----
HACK = "superteam.fun/earn/hackathon/long-tail"

def demo():
    S = []
    S.append(seg_card("d01", 6, *card("d01", "LONG TAIL HACKATHON · ANALYTICS, DATA & MEDIA", "Stablecoin Tape",
        ["Global stablecoin float vs where it actually trades on Solana."], title_size=110,
        foot="Built from 4 Dec 2026 during the hackathon · CoinGecko API + Solana onchain data")))
    S.append(seg_card("d02", 9, *card("d02", "THE PROBLEM", "A stablecoin supply headline is a snapshot.",
        ["It tells you how much exists. It doesn't tell you where that liquidity actually trades.",
         "Who it's for: anyone who reads, writes or trades around stablecoin supply numbers and wants to see where the money moves on Solana."])))
    S.append(seg_card("d03", 7, *card("d03", "WHAT I BUILT", "One live dashboard. Float next to flow.", [],
        rows=["Global stablecoin market caps, from CoinGecko market data",
              "Solana venues, top pools and a live trade tape, from onchain data",
              "One derived insight, clearly labelled as our calculation",
              "API key stays on the server. Every call is cached."])))
    S.append(seg_rec("d04", "terminal", 0, 12.4, caption("d04", "STEP 0 · FIRST API CALLS",
        "Verify, don't guess: category id first, then Solana prices",
        "/coins/categories/list  →  /onchain/simple/networks/solana/token_price  ·  key passed as $COINGECKO_API_KEY"), inset=True))
    S.append(seg_rec("d05", "overview", 0.2, 9, caption("d05", "LIVE DASHBOARD",
        "Real CoinGecko data, refreshed live", "FastAPI backend → cached CoinGecko Pro API → this page (the browser never sees the key)")))
    S.append(seg_rec("d06", "global", 0.1, 10, caption("d06", "01 · GLOBAL FLOAT",
        "Stablecoin market caps and each coin's share of the category", "/coins/categories  ·  /coins/markets?category=stablecoins")))
    S.append(seg_rec("d07", "venues", 0.1, 15.5, caption("d07", "02 · SOLANA VENUES",
        "Official Solana mints, read from CoinGecko platform data",
        "/coins/list?include_platform  ·  /onchain/…/tokens/multi  ·  /onchain/simple/…/token_price  ·  /onchain/…/tokens/{mint}/pools")))
    S.append(seg_card("d08", 8.5, *card("d08", "HOW SOLANA IS USED", "Every venue, pool and trade is Solana onchain data.", [],
        rows=["Mint addresses come from CoinGecko's Solana platform data",
              "Price, 24h DEX volume and pool reserves: onchain endpoints, network = solana",
              "Supply on Solana = onchain mint supply × onchain price",
              "Pools link to GeckoTerminal, swaps link to Solscan"], title_size=72)))
    S.append(seg_rec("d09", "insight", 0.1, 13.5, caption("d09", "04 · FLOAT VS FLOW · OUR CALCULATION",
        "The biggest float is not the busiest Solana venue",
        "share of global market cap vs share of Solana DEX 24h volume · method shown on screen")))
    S.append(seg_rec("d10", "tape", 8.0, 16, caption("d10", "03 · TRADE TAPE",
        "Recent swaps in the busiest USDC and USDT pools, live",
        "/onchain/networks/solana/pools/{pool}/trades  ·  new rows flash in on each refresh")))
    S.append(seg_rec("d11", "note", 0.1, 7.8, caption("d11", "05 · READ IT RIGHT",
        "Snapshot, not signal. Not financial advice.", "CoinGecko and GeckoTerminal attribution on every data panel")))
    S.append(seg_card("d12", 12, *card("d12", "ONE HONEST LESSON", "“Liquidity” lied to me.",
        ["Sorting USDC pools by liquidity put look-alike pools on top. One “MONERO / USDC” pool reported a ~$8.06B reserve.",
         "USDC's total reserve across all Solana pools was ~$301M.",
         "Fix: rank pools by 24h volume, and flag any pool claiming more than 2× its token's total reserve."],
        foot="Observed 4 Dec 2026, 09:47 UTC · /onchain/networks/solana/tokens/{mint}/pools · details in BUILDLOG.md", accent=AMBER)))
    S.append(seg_card("d13", 8.5, *card("d13", "UNDER THE HOOD", "7 CoinGecko endpoints at runtime, one cached backend", [],
        rows=["/coins/categories   /coins/markets?category=stablecoins",
              "/coins/list?include_platform=true",
              "/onchain/networks/solana/tokens/multi/{mints}",
              "/onchain/simple/networks/solana/token_price/{mints}",
              "/onchain/networks/solana/tokens/{mint}/pools",
              "/onchain/networks/solana/pools/{pool}/trades"], mono_rows=True, title_size=64,
        foot="(+ /coins/categories/list and /coins/{id} to verify ids and mints during the build)")))
    S.append(seg_card("d14", 8.5, *card("d14", "STABLECOIN TAPE", "Built during Long Tail, a Solana hackathon by CoinGecko API & Superteam.",
        ["Submissions close 15 Dec 2026, 23:59 UTC."], title_size=66, cta="Join → " + HACK,
        foot="Snapshot, not signal · not financial advice")))
    return concat(S, "stablecoin-tape-demo.mp4")

def post1():
    S = []
    S.append(seg_card("a01", 4.5, *card("a01", "BUILDING IN PUBLIC · DAY 1", "Stablecoin Tape",
        ["Global stablecoin float vs where it trades on Solana."], title_size=110)))
    S.append(seg_card("a02", 5.5, *card("a02", "WHY", "Supply headlines are snapshots.",
        ["I want to see where stablecoin liquidity actually trades on Solana."], title_size=84)))
    S.append(seg_rec("a03", "terminal", 0, 12.4, caption("a03", "FIRST API CALLS",
        "Category id first. Then USDC + USDT price and 24h DEX volume on Solana.",
        "/coins/categories/list  ·  /onchain/simple/networks/solana/token_price"), inset=True))
    S.append(seg_rec("a04", "overview", 0.2, 5.5, caption("a04", "FIRST BUILD",
        "Live data, cached backend, key stays on the server")))
    S.append(seg_card("a05", 4.5, *card("a05", "LONG TAIL HACKATHON", "Building on Solana with CoinGecko data.",
        [], title_size=72, cta=HACK)))
    return concat(S, "stablecoin-tape-x-post1.mp4")

def post2():
    S = []
    S.append(seg_card("b01", 4, *card("b01", "BUILDING IN PUBLIC · IT WORKS", "Biggest float ≠ busiest venue.",
        ["Stablecoin Tape, live on CoinGecko data."], title_size=96)))
    S.append(seg_rec("b02", "fullscroll", 0.2, 8, caption("b02", "THE DASHBOARD", "Global caps · Solana venues · live trade tape")))
    S.append(seg_rec("b03", "venues", 0.1, 8, caption("b03", "SOLANA VENUES", "Official mints → onchain price, DEX volume and pools")))
    S.append(seg_rec("b04", "insight", 0.1, 12, caption("b04", "FLOAT VS FLOW · OUR CALCULATION",
        "Share of global market cap vs share of Solana DEX 24h volume", "not a CoinGecko field · not a signal")))
    S.append(seg_rec("b05", "tape", 12.5, 6.5, caption("b05", "LIVE TAPE", "Recent swaps in the busiest USDC and USDT pools")))
    S.append(seg_card("b06", 4.5, *card("b06", "SNAPSHOT, NOT SIGNAL", "Not financial advice. Just the data, side by side.",
        [], title_size=66, cta=HACK)))
    return concat(S, "stablecoin-tape-x-post2.mp4")

REPO = "github.com/flokiweb3/stablecoin-tape"
LIVE = "stablecoin-tape.vercel.app"

def post3():
    """Post 3: shipped. Uses media/raw/live-*.mp4, recorded from the deployed site with
    `python scripts/record.py https://stablecoin-tape.vercel.app overview,insight,tape,repo live-`."""
    S = []
    S.append(seg_card("c01", 3.5, *card("c01", "BUILDING IN PUBLIC · SHIPPED", "Stablecoin Tape is live.",
        ["Global stablecoin float vs where it trades on Solana. Real CoinGecko data."], title_size=96)))
    S.append(seg_rec("c02", "live-overview", 0.3, 5, caption("c02", "LIVE · " + LIVE.upper(),
        "Real CoinGecko data, refreshed live", "FastAPI on Vercel → cached CoinGecko Pro API → this page")))
    S.append(seg_rec("c03", "live-insight", 0.1, 6.5, caption("c03", "FLOAT VS FLOW · OUR CALCULATION",
        "Share of global market cap vs share of Solana DEX 24h volume", "not a CoinGecko field · not a signal")))
    S.append(seg_rec("c04", "live-tape", TAPE_SS, 5.5, caption("c04", "LIVE TAPE",
        "Recent Solana swaps in the busiest USDC and USDT pools")))
    S.append(seg_rec("c05", "live-repo", 1.2, 5.5, caption("c05", "PUBLIC REPO",
        "Code, README and BUILDLOG on GitHub", REPO)))
    S.append(seg_card("c06", 5.5, *card("c06", "BUILT WITH", "CoinGecko API + Solana onchain data",
        ["FastAPI backend with a cache. The API key stays on the server."],
        rows=["/coins/categories  ·  /coins/markets",
              "/coins/list?include_platform=true",
              "/onchain/networks/solana/tokens/multi/{mints}",
              "/onchain/simple/networks/solana/token_price/{mints}",
              "/onchain/networks/solana/tokens/{mint}/pools  ·  …/pools/{pool}/trades"],
        mono_rows=True, title_size=64)))
    S.append(seg_card("c07", 6, *card("c07", "ONE HONEST LESSON", "Look-alike pools, fake liquidity.",
        ["Sorted by liquidity, a “MONERO / USDC” pool reported a ~$8.06B reserve. USDC's total reserve across all Solana pools was ~$301M.",
         "Fix: rank pools by 24h volume, and flag any pool claiming more than 2× its token's total reserve."],
        foot="Observed 4 Dec 2026, 09:47 UTC · /onchain/networks/solana/tokens/{mint}/pools · details in BUILDLOG.md",
        title_size=76, accent=AMBER)))
    S.append(seg_card("c08", 5.5, *card("c08", "LIVE · LONG TAIL HACKATHON", "Try it. Read it. Build on it.",
        [], rows=["Live   " + LIVE, "Repo   " + REPO, "Event  superteam.fun/earn/hackathon/long-tail"],
        mono_rows=True, title_size=72, foot="Snapshot, not signal · Not financial advice · Data by CoinGecko API")))
    return concat(S, "stablecoin-tape-x-post3.mp4")

TAPE_SS = 19.0  # new rows arrive ~22.3s into the raw live-tape clip

if __name__ == "__main__":
    which = sys.argv[1:] or ["demo", "post1", "post2"]
    for w in which: print(globals()[w]())
