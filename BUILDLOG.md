# Build log: Stablecoin Tape

Times are UTC (Vienna time = UTC+1). Numbers are what the live API returned at that moment.
Source material for build-in-public posts. Keep it honest: only what actually happened.

## 4 Dec 2026

### 09:45 UTC: project start
- Picked the Analytics, Data & Media track. Idea: show the global stablecoin float next to where
  it actually trades on Solana, because a headline supply number is a snapshot, not a signal.
- Stack: Python FastAPI backend (holds the key, caches calls), plain HTML/CSS/JS frontend.

### 09:46 UTC: first working API call
`GET https://pro-api.coingecko.com/api/v3/coins/categories/list` → 200.
Used to find the real category id instead of guessing. Trimmed response:
```json
{"category_id": "stablecoins", "name": "Stablecoins"}
{"category_id": "usd-stablecoin", "name": "USD Stablecoin"}
{"category_id": "fiat-backed-stablecoin", "name": "Fiat-backed Stablecoin"}
```
Then `GET /coins/categories` (trimmed):
```json
{"id": "stablecoins", "name": "Stablecoins", "market_cap": 276978846531.25,
 "market_cap_change_24h": -0.2904, "top_3_coins_id": ["tether", "usd-coin", "usds"],
 "volume_24h": 181203251382.26, "updated_at": "2026-12-04T09:42:50.000Z"}
```

### 09:47 UTC: Solana mints from CoinGecko, not memory
`GET /coins/{id}` platform data gave the official Solana mints:
- USDT `Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB`
- USDC `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v`
- PYUSD `2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo`
- USDS `USDSwr9ApdHk5bvJKMjzff41FfuX8bSxdKcR81vTwcA`

The app reads these at runtime from `/coins/list?include_platform=true` (one call, cached 12 h),
so any top-25 stablecoin with a Solana mint is picked up automatically.

First onchain call, `GET /onchain/simple/networks/solana/token_price/{USDC},{USDT}?include_24hr_vol=true&...` (trimmed):
```json
{"token_prices": {"EPjF…Dt1v": "1.0000592", "Es9v…nwNYB": "0.9934643"},
 "h24_volume_usd": {"EPjF…Dt1v": "1099690193.15", "Es9v…nwNYB": "41892582.07"}}
```
That was the moment the idea got real: about $1.10B of USDC DEX volume on Solana in 24h vs about
$41.9M of USDT, while USDT is about 2.5× bigger by global market cap.

### 09:47 UTC: problem: "liquidity" ranking is full of junk
`/onchain/networks/solana/tokens/{USDC}/pools` sorted by liquidity (and the default order) put pools like
"MONERO / USDC" with a reported reserve of about $8.06B, "GRAM / USDC" at about $9.99B and "TAO / USDC" at about $5.03B
at the top. Each had well under $2M of 24h volume. These are look-alike or mispriced counter-tokens: USDC's
*total* reserve across all Solana pools was about $301M.
**Fix:** rank pools by `sort=h24_volume_usd_desc`. That gives SOL/USDC on Orca (about $227M in 24h) at the top.
Also added a sanity flag: any pool that claims more than 2× its token's total Solana reserve gets ⚑.

### 09:48 UTC: backend working end to end
`/api/snapshot` returned real data on the first try (about 2 s cold, cached after that). 21 upstream calls cold.

### 09:49 UTC: problems fixed in the derived metrics
- Some stables had dust-level Solana volume (e.g. one at about $128 a day). Hid anything under $100K of
  Solana DEX volume and listed the hidden symbols in a footnote instead of silently dropping them.
- USDGO showed "100.1% of global supply on Solana". Its onchain supply value was a hair above its
  reported market cap (circulating vs total supply, timing). Kept it visible with a ⚑ flag, no rounding it away.
- Volume shares overlap: a USDT/USDC swap counts toward both tokens. Wrote that into the method note.
- Some order-book venues (Manifest) report no reserve. Shown as n/a, not $0.

### 09:50 UTC: dashboard and screenshots
Dark terminal UI, 1920×1080. Five panels: global caps, Solana venues and pools, trade tape,
"float vs flow" (our calculation, labelled), and a what-this-is / is-not note. CoinGecko and
GeckoTerminal attribution sits under each data panel. Screenshots are in `docs/screenshots/`.

Snapshot at 09:50:53 UTC:
- Stablecoin category market cap: $276.98B (−0.29% 24h), 24h volume $181.20B.
- 10 stables with real Solana DEX volume; together about $1.28B of 24h Solana DEX volume, about $458M of pool
  liquidity, and about $14.49B of supply minted on Solana (about 5.2% of the category).
- Our calculation: USDT = 66.0% of these stables' global market cap but 3.3% of their Solana
  DEX volume; USDC = 26.1% of market cap and 85.9% of Solana DEX volume.
- Our calculation: share of each stable's supply on Solana: PYUSD about 31.1%, USD1 about 27.0%, USDC about 11.2%,
  USDT about 2.2%.
- Busiest stable pool: SOL/USDC on Orca, about $227.2M in 24h, 182,995 txns, about $17.3M liquidity.

### Lessons so far
- Verify ids and addresses from the API itself. The category id and every mint came from CoinGecko.
- "Liquidity" fields need a sanity check on Solana. Volume is a better first sort.
- Keep the key on the server. The frontend only calls our own `/api/snapshot`.
