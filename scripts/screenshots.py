"""Capture dashboard screenshots at 1920x1080 with headless Chrome."""
import asyncio, sys
from pathlib import Path
from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8787/"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        await pg.goto(URL, wait_until="networkidle")
        await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        await pg.wait_for_timeout(1500)
        await pg.screenshot(path=str(OUT / "01-overview-1920x1080.png"))
        await pg.screenshot(path=str(OUT / "02-full-page.png"), full_page=True)
        await pg.locator(".p-venues").screenshot(path=str(OUT / "03-solana-venues.png"))
        await pg.locator(".p-insight").screenshot(path=str(OUT / "04-float-vs-flow-insight.png"))
        await pg.locator(".p-tape").screenshot(path=str(OUT / "05-trade-tape.png"))
        await b.close()

asyncio.run(main())
