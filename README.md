# Stablecoin Tape

**Global stablecoin float vs where it actually trades on Solana.**

A live, data-terminal dashboard that puts CoinGecko's global stablecoin market data next to
Solana onchain venues, pools and trades, so a headline supply number is never mistaken for a signal.

Built for the **Long Tail** hackathon (Superteam × CoinGecko), track: **Analytics, Data & Media**.
Built from scratch starting **4 Dec 2026**, during the hackathon window (1–15 Dec 2026).

> Snapshot, not signal. Not financial advice. No price predictions, no buy/sell calls.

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
