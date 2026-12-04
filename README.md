# Stablecoin Tape

**Live demo:** [https://stablecoin-tape.vercel.app](https://stablecoin-tape.vercel.app)

**Global stablecoin float vs where it actually trades on Solana.**

A live, data-terminal dashboard that puts CoinGecko's global stablecoin market data next to
Solana onchain venues, pools and trades, so a headline supply number is never mistaken for a signal.

Built for the **Long Tail** hackathon (Superteam × CoinGecko), track: **Analytics, Data & Media**.
Built from scratch starting **4 Dec 2026**, during the hackathon window (1–15 Dec 2026).

> Snapshot, not signal. Not financial advice. No price predictions, no buy/sell calls.


## Live demo

The dashboard is live at [https://stablecoin-tape.vercel.app](https://stablecoin-tape.vercel.app).

## Screenshots

<!-- Replace / trim to 2–4 before submitting -->
| | |
|---|---|
| ![Overview](docs/screenshots/01-overview-1920x1080.png) | ![Solana venues](docs/screenshots/03-solana-venues.png) |
| ![Float vs flow](docs/screenshots/04-float-vs-flow-insight.png) | ![Trade tape](docs/screenshots/05-trade-tape.png) |

## What it shows

1. **Global stablecoin market caps**: the CoinGecko `stablecoins` category total and the top 15 stablecoins (market cap, share of category, 24h market-cap change, price, 7d/30d price change, 24h volume).
2. **Solana venues (official mints)**: for every top-25 stablecoin with a Solana mint in CoinGecko's platform data: Solana price, 24h change, Solana DEX 24h volume, pool liquidity, supply minted on Solana, and the top pools by 24h volume.
3. **Trade tape**: recent onchain swaps in the highest-volume USDC pool and USDT pool on Solana, linked to Solscan.
4. **Float vs flow (our calculation)**: each stable's share of global market cap vs its share of Solana DEX volume, plus the share of its global supply minted on Solana. Clearly labelled as *our calculation, not a CoinGecko field*.
5. **What this is / is not**: a short note on how to read it.
6. Attribution next to each data panel using the official, unmodified CoinGecko and GeckoTerminal logos from the CoinGecko Brand Kit ("Data powered by" / "On-chain data powered by", linked per the attribution guide), plus a last-updated timestamp.

## Setup

Requirements: Python 3.11+.

```bash
git clone <this repo> && cd stablecoin-tape
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp env.example .env          # then put your own CoinGecko API key in .env
uvicorn app.main:app --host 127.0.0.1 --port 8787
# open http://127.0.0.1:8787
```

The key is read **server-side only** from the `COINGECKO_API_KEY` environment variable or `.env`.
The browser only ever calls this app's own `/api/snapshot`. `.env` is git-ignored; never commit it.

Optional screenshots (needs `pip install playwright` and a Chrome/Chromium):
`python scripts/screenshots.py http://127.0.0.1:8787/`

## How CoinGecko API is used

All calls go to `https://pro-api.coingecko.com/api/v3` with the `x-cg-pro-api-key` header, through an
in-memory TTL cache (stale data is served if a call fails). The dashboard refreshes every 30 s; at
steady state that is roughly 15–25 upstream calls per minute, far below the Analyst plan limit.

| Endpoint | Used for | Cache |
|---|---|---|
| `/coins/categories` | Stablecoin category total market cap, 24h change, 24h volume | 5 min |
| `/coins/categories/list` | Verified the category id `stablecoins` (during build) | – |
| `/coins/markets?category=stablecoins&price_change_percentage=24h,7d,30d` | Global table, market-cap shares | 2 min |
| `/coins/list?include_platform=true` | Official Solana mint for each stablecoin (platform data, not hard-coded) | 12 h |
| `/onchain/networks/solana/tokens/multi/{mints}` | Decimals, onchain total supply, supply value on Solana | 90 s |
| `/onchain/simple/networks/solana/token_price/{mints}` | Solana price, 24h change, 24h DEX volume, total pool reserve | 60 s |
| `/onchain/networks/solana/tokens/{mint}/pools?sort=h24_volume_usd_desc` | Top pools per stable: liquidity, 24h volume, txns, 24h change | 3 min |
| `/onchain/networks/solana/pools/{pool}/trades` | Trade tape | 20 s |

Anything computed by the app (shares, ratios, sums, flags) is labelled as our calculation in the UI.

## How Solana is used

- Every venue, pool and trade shown is **Solana onchain data** (network id `solana`), read through
  CoinGecko's onchain (GeckoTerminal) endpoints.
- Stablecoin **mint addresses** are taken from CoinGecko's Solana platform data, then used for the
  onchain token, price, pool and trade queries.
- **Supply on Solana** is the mint's onchain total supply (adjusted for decimals) valued at the onchain price.
- Pool and transaction links open the pool on GeckoTerminal and the transaction on Solscan.

## Data quality notes

- Pools are ranked by **24h volume**, not liquidity: sorting by liquidity surfaced look-alike pools
  with implausible multi-billion-dollar "reserves". A pool claiming more than 2× its token's total
  Solana reserve is flagged ⚑.
- Stables with under $100K of Solana DEX volume are hidden (listed in a footnote).
- A USDT/USDC swap counts toward both tokens' volume, so volume shares overlap.
- "% of global" above 100% (onchain supply value > reported market cap) is shown with a ⚑ flag.
- Order-book venues (e.g. Manifest) may not report a reserve; shown as n/a.

## Notes

- Append `?refresh=10` to the URL for a faster refresh (minimum 10 s); default is 30 s.
- Fonts (Inter, JetBrains Mono, SIL OFL 1.1) are self-hosted in `static/fonts/`.
- In the pools table, "Base token 24h" is the 24h price change of the pool's first token (e.g. SOL in SOL/USDC).


## Deploy on Vercel (recommended free host)

The app is a normal FastAPI project (`app.main:app`). On Vercel it is detected automatically and served as a single [Vercel Function](https://vercel.com/kb/guide/ship-a-fastapi-app-on-vercel) (Fluid compute). Local `uvicorn` and the Render `render.yaml` are unchanged.

A `vercel.json` and `[tool.vercel]` in `pyproject.toml` only tell Vercel which module to load and what to leave out of the function bundle. They do not affect local or Render starts.

**You need to sign in and paste the API key yourself.** This box cannot create a Vercel account or set secrets.

1. Open [vercel.com/signup](https://vercel.com/signup) and sign up with **GitHub** (official account docs: email or a Git provider, including GitHub). Hobby is Vercel's free plan ($0/mo). Official pages describe no payment step at signup; a card is asked for when you [upgrade to Pro](https://vercel.com/docs/plans/hobby#upgrading-to-pro). If a card is ever requested at signup, stop and tell us.
2. Import the repo at [vercel.com/new](https://vercel.com/new): pick `flokiweb3/stablecoin-tape`, branch `main`. Framework should be detected as FastAPI / Python. Leave the build and start commands empty (Vercel does not use `uvicorn` here).
3. Before or right after the first deploy, open the project's **Settings → Environment Variables**. Add `COINGECKO_API_KEY` as a **Secret**, for Production (and Preview if you want preview deploys to work). Redeploy after saving so the key is picked up.
4. The live URL will look like `https://stablecoin-tape.vercel.app` (or a name Vercel assigns). `/api/health` should return 200 even before the key is set; `/api/snapshot` and the page show "key not configured" until the secret is in place.

Hobby usage is capped, not billed. If you hit the included limits, official docs say the project is paused until the period resets — you are not charged. First visits after idle can be a cold start of a few seconds while the function talks to CoinGecko.

The Vercel CLI (`npx vercel`) can deploy and manage env vars after you run `vercel login` on this box. Do not paste the key into chat; set it in the Vercel dashboard (or at a `vercel env add` prompt that only you type into).

## Project layout

```
app/main.py         FastAPI backend, CoinGecko client + cache, derived metrics
static/             index.html, style.css, app.js (no key, no direct CoinGecko calls)
scripts/            screenshot capture
docs/screenshots/   dashboard screenshots
BUILDLOG.md         dev log
env.example         placeholder env file
```

Data provided by CoinGecko · On-chain data provided by GeckoTerminal.
Not affiliated with or endorsed by CoinGecko.
