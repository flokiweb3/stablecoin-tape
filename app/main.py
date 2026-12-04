"""Stablecoin Tape backend.

Calls the CoinGecko Pro API server-side only. The API key is read from the
environment (or a local .env file) and is never sent to the browser, logged
or returned in any response.
"""
from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "https://pro-api.coingecko.com/api/v3"
NETWORK = "solana"
CATEGORY_ID = "stablecoins"  # verified via /coins/categories/list
TOP_N_GLOBAL = 15            # stablecoins shown in the global panel
SCAN_FOR_SOLANA = 25         # how many top stables to check for a Solana mint
POOLS_PER_STABLE = 5
MIN_SOLANA_VOLUME_USD = 100_000  # hide stables with dust-level Solana DEX volume


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _clean_secret(value: str | None) -> str:
    """Strip whitespace and a single layer of surrounding quotes from an env value."""
    v = (value or "").strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in {"'", '"'}:
        v = v[1:-1].strip()
    return v


_load_dotenv()
API_KEY = _clean_secret(os.environ.get("COINGECKO_API_KEY"))

class UpstreamAuthFailed(Exception):
    """CoinGecko rejected the API key (HTTP 401)."""


app = FastAPI(title="Stablecoin Tape", docs_url=None, redoc_url=None)


@app.exception_handler(UpstreamAuthFailed)
async def _upstream_auth_failed(_request, _exc: UpstreamAuthFailed) -> JSONResponse:
    return JSONResponse(
        {
            "error": "upstream_auth_failed",
            "message": "CoinGecko rejected the API key (HTTP 401). Check that COINGECKO_API_KEY is the correct Pro/Analyst key, with no extra spaces, quotes, or newlines, then redeploy.",
        },
        status_code=502,
    )

# ---------------------------------------------------------------- cache ----
_cache: dict[str, tuple[float, Any]] = {}
_locks: dict[str, asyncio.Lock] = {}
_stats = {"upstream_calls": 0, "cache_hits": 0, "errors": 0}
_client: httpx.AsyncClient | None = None


def client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={"x-cg-pro-api-key": API_KEY, "accept": "application/json"},
            timeout=20.0,
        )
    return _client


async def cg(path: str, params: dict | None = None, ttl: int = 60) -> Any:
    """GET a CoinGecko endpoint with a TTL cache. Serves stale data on error."""
    key = path + "?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        _stats["cache_hits"] += 1
        return hit[1]
    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            _stats["cache_hits"] += 1
            return hit[1]
        try:
            _stats["upstream_calls"] += 1
            r = await client().get(path, params=params)
            if r.status_code == 401:
                raise UpstreamAuthFailed()
            r.raise_for_status()
            data = r.json()
            _cache[key] = (time.time(), data)
            return data
        except UpstreamAuthFailed:
            raise
        except Exception as exc:  # never include headers (key) in errors
            _stats["errors"] += 1
            if hit:
                return hit[1]
            status = getattr(getattr(exc, "response", None), "status_code", "network")
            raise HTTPException(502, f"CoinGecko request failed ({status}) for {path}")


def f(v: Any) -> float | None:
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------ data layer ----
async def global_stables() -> dict:
    cats = await cg("/coins/categories", ttl=300)
    cat = next((c for c in cats if c.get("id") == CATEGORY_ID), None)
    markets = await cg(
        "/coins/markets",
        {
            "vs_currency": "usd",
            "category": CATEGORY_ID,
            "order": "market_cap_desc",
            "per_page": SCAN_FOR_SOLANA,
            "page": 1,
            "price_change_percentage": "24h,7d,30d",
        },
        ttl=120,
    )
    coins = [
        {
            "id": m["id"],
            "symbol": (m.get("symbol") or "").upper(),
            "name": m.get("name"),
            "image": m.get("image"),
            "price": m.get("current_price"),
            "market_cap": m.get("market_cap"),
            "market_cap_change_24h_pct": m.get("market_cap_change_percentage_24h"),
            "volume_24h": m.get("total_volume"),
            "price_change_24h_pct": m.get("price_change_percentage_24h_in_currency"),
            "price_change_7d_pct": m.get("price_change_percentage_7d_in_currency"),
            "price_change_30d_pct": m.get("price_change_percentage_30d_in_currency"),
            "circulating_supply": m.get("circulating_supply"),
            "last_updated": m.get("last_updated"),
        }
        for m in markets
    ]
    return {
        "category": {
            "id": CATEGORY_ID,
            "name": cat.get("name") if cat else "Stablecoins",
            "market_cap": cat.get("market_cap") if cat else None,
            "market_cap_change_24h_pct": cat.get("market_cap_change_24h") if cat else None,
            "volume_24h": cat.get("volume_24h") if cat else None,
            "updated_at": cat.get("updated_at") if cat else None,
        },
        "coins": coins,
    }


async def solana_mints(coin_ids: list[str]) -> dict[str, str]:
    """Official Solana mint per coin, read from CoinGecko platform data."""
    full = await cg("/coins/list", {"include_platform": "true"}, ttl=12 * 3600)
    by_id = {c["id"]: c for c in full}
    out = {}
    for cid in coin_ids:
        mint = (by_id.get(cid, {}).get("platforms") or {}).get(NETWORK)
        if mint:
            out[cid] = mint
    return out


async def solana_venues(coins: list[dict]) -> dict:
    mints = await solana_mints([c["id"] for c in coins])
    if not mints:
        return {"stables": [], "pools": []}
    addrs = ",".join(mints.values())
    multi, price = await asyncio.gather(
        cg(f"/onchain/networks/{NETWORK}/tokens/multi/{addrs}", ttl=90),
        cg(
            f"/onchain/simple/networks/{NETWORK}/token_price/{addrs}",
            {
                "include_24hr_vol": "true",
                "include_24hr_price_change": "true",
                "include_total_reserve_in_usd": "true",
                "include_market_cap": "true",
            },
            ttl=60,
        ),
    )
    attrs = {t["attributes"]["address"]: t["attributes"] for t in multi.get("data", [])}
    pa = price.get("data", {}).get("attributes", {})
    meta = {c["id"]: c for c in coins}

    stables = []
    for cid, mint in mints.items():
        a = attrs.get(mint, {})
        decimals = a.get("decimals") or 0
        supply_raw = f(a.get("total_supply"))
        supply = supply_raw / (10 ** decimals) if supply_raw is not None and decimals else None
        stables.append(
            {
                "coin_id": cid,
                "symbol": meta[cid]["symbol"],
                "name": meta[cid]["name"],
                "image": meta[cid]["image"],
                "mint": mint,
                "price_usd": f(pa.get("token_prices", {}).get(mint)) or f(a.get("price_usd")),
                "price_change_24h_pct": f(pa.get("h24_price_change_percentage", {}).get(mint)),
                "volume_24h_usd": f(pa.get("h24_volume_usd", {}).get(mint)) or f((a.get("volume_usd") or {}).get("h24")),
                "total_reserve_usd": f(pa.get("total_reserve_in_usd", {}).get(mint)) or f(a.get("total_reserve_in_usd")),
                "solana_supply": supply,
                "solana_supply_value_usd": f(a.get("fdv_usd")),
                "global_market_cap": meta[cid]["market_cap"],
            }
        )
    hidden = [s["symbol"] for s in stables if (s["volume_24h_usd"] or 0) < MIN_SOLANA_VOLUME_USD]
    stables = [s for s in stables if (s["volume_24h_usd"] or 0) >= MIN_SOLANA_VOLUME_USD]
    stables.sort(key=lambda s: s["volume_24h_usd"] or 0, reverse=True)

    # top pools by 24h volume (sorting by liquidity surfaces look-alike pools
    # with implausible reserves, see BUILDLOG.md)
    pool_lists = await asyncio.gather(
        *[
            cg(
                f"/onchain/networks/{NETWORK}/tokens/{s['mint']}/pools",
                {"sort": "h24_volume_usd_desc", "include": "dex", "page": 1},
                ttl=180,
            )
            for s in stables
        ],
        return_exceptions=True,
    )
    pools, seen = [], set()
    for s, pl in zip(stables, pool_lists):
        s["top_pools"] = []
        if isinstance(pl, Exception):
            continue
        for p in pl.get("data", [])[:POOLS_PER_STABLE]:
            at = p["attributes"]
            row = {
                "address": at["address"],
                "name": at.get("name"),
                "dex": p.get("relationships", {}).get("dex", {}).get("data", {}).get("id"),
                "reserve_usd": f(at.get("reserve_in_usd")),
                "volume_24h_usd": f((at.get("volume_usd") or {}).get("h24")),
                "price_change_24h_pct": f((at.get("price_change_percentage") or {}).get("h24")),
                "tx_24h": sum((at.get("transactions") or {}).get("h24", {}).get(k, 0) for k in ("buys", "sells")),
                "created_at": at.get("pool_created_at"),
                "for_symbol": s["symbol"],
            }
            # sanity flag: a single pool claiming more liquidity than the
            # token's whole Solana reserve is a look-alike/mispriced pool
            tr = s.get("total_reserve_usd")
            row["reserve_flag"] = bool(row["reserve_usd"] and tr and row["reserve_usd"] > 2 * tr)
            s["top_pools"].append(row)
            if row["address"] not in seen:
                seen.add(row["address"])
                pools.append(row)
    return {"stables": stables, "pools": pools, "hidden_low_volume": hidden,
            "min_volume_usd": MIN_SOLANA_VOLUME_USD}


def insight(global_coins: list[dict], stables: list[dict]) -> dict:
    """OUR CALCULATION. Compares each stable's share of global stablecoin market
    cap with its share of Solana DEX 24h volume among the stables tracked here,
    plus the share of each stable's global supply minted on Solana."""
    tracked = [s for s in stables if s["global_market_cap"] and s["volume_24h_usd"]]
    mc_total = sum(s["global_market_cap"] for s in tracked) or 1
    vol_total = sum(s["volume_24h_usd"] for s in tracked) or 1
    rows = []
    for s in tracked:
        mc_share = s["global_market_cap"] / mc_total * 100
        vol_share = s["volume_24h_usd"] / vol_total * 100
        on_sol = (
            s["solana_supply_value_usd"] / s["global_market_cap"] * 100
            if s["solana_supply_value_usd"] and s["global_market_cap"]
            else None
        )
        rows.append(
            {
                "symbol": s["symbol"],
                "global_mcap_share_pct": mc_share,
                "solana_dex_volume_share_pct": vol_share,
                "ratio": vol_share / mc_share if mc_share else None,
                "share_of_supply_on_solana_pct": on_sol,
                # >100% means onchain supply value exceeds the reported market
                # cap (circulating vs total supply, timing). Shown, but flagged.
                "supply_share_flag": bool(on_sol and on_sol > 100),
            }
        )
    rows.sort(key=lambda r: r["solana_dex_volume_share_pct"], reverse=True)
    return {
        "label": "Our calculation, not a CoinGecko field",
        "method": (
            "Shares are computed across the stablecoins listed in the Solana panel only. "
            "Global share = coin market cap / sum of their market caps (CoinGecko /coins/markets). "
            "Solana volume share = token 24h DEX volume on Solana / sum of the same "
            "(CoinGecko onchain token price). On-Solana supply = onchain mint total supply "
            "value (fdv_usd from onchain token data) / global market cap. "
            "A USDT/USDC swap counts toward both tokens' volume, so volume shares overlap."
        ),
        "rows": rows,
        "headline": _headline(rows),
    }


def _headline(rows: list[dict]) -> str | None:
    by = {r["symbol"]: r for r in rows}
    if "USDC" in by and "USDT" in by:
        u, t = by["USDC"], by["USDT"]
        return (
            f"USDT is {t['global_mcap_share_pct']:.1f}% of these stables' global market cap "
            f"but {t['solana_dex_volume_share_pct']:.1f}% of their Solana DEX volume. "
            f"USDC is {u['global_mcap_share_pct']:.1f}% of market cap and "
            f"{u['solana_dex_volume_share_pct']:.1f}% of Solana DEX volume."
        )
    return None


async def trade_tape(venues: dict, limit: int = 40) -> dict:
    """Recent trades in the highest-volume USDC and USDT pools on Solana."""
    chosen = []
    for sym in ("USDC", "USDT"):
        s = next((x for x in venues["stables"] if x["symbol"] == sym), None)
        if s and s.get("top_pools"):
            p = s["top_pools"][0]
            if p["address"] not in [c["address"] for c in chosen]:
                chosen.append(p)
    results = await asyncio.gather(
        *[cg(f"/onchain/networks/{NETWORK}/pools/{p['address']}/trades", ttl=10) for p in chosen],
        return_exceptions=True,
    )
    sym_by_mint = {s["mint"]: s["symbol"] for s in venues["stables"]}
    trades = []
    for p, res in zip(chosen, results):
        if isinstance(res, Exception):
            continue
        for t in res.get("data", [])[:limit]:
            a = t["attributes"]
            trades.append(
                {
                    "time": a.get("block_timestamp"),
                    "pool": p["name"],
                    "pool_address": p["address"],
                    "dex": p["dex"],
                    "kind": a.get("kind"),
                    "volume_usd": f(a.get("volume_in_usd")),
                    "from_amount": f(a.get("from_token_amount")),
                    "to_amount": f(a.get("to_token_amount")),
                    "from_symbol": sym_by_mint.get(a.get("from_token_address"), _short(a.get("from_token_address"))),
                    "to_symbol": sym_by_mint.get(a.get("to_token_address"), _short(a.get("to_token_address"))),
                    "tx_hash": a.get("tx_hash"),
                    "block": a.get("block_number"),
                    "anomalous": a.get("is_anomalous"),
                }
            )
    trades.sort(key=lambda t: t["time"] or "", reverse=True)
    return {"pools": chosen, "trades": trades[: limit * 2]}


WSOL = "So11111111111111111111111111111111111111112"


def _short(addr: str | None) -> str:
    if not addr:
        return "?"
    if addr == WSOL:
        return "SOL"
    return addr[:4] + "…" + addr[-4:]


# ----------------------------------------------------------------- routes ----
@app.get("/api/snapshot")
async def snapshot() -> JSONResponse:
    if not API_KEY:
        return JSONResponse(
            {
                "error": "key_not_configured",
                "message": "COINGECKO_API_KEY is not set on the server. Add it in your host's environment variables and redeploy.",
            },
            status_code=503,
        )
    g = await global_stables()
    venues = await solana_venues(g["coins"])
    tape = await trade_tape(venues)
    payload = {
        "generated_at": now_iso(),
        "global": {"category": g["category"], "coins": g["coins"][:TOP_N_GLOBAL]},
        "solana": venues,
        "insight": insight(g["coins"], venues["stables"]),
        "tape": tape,
        "attribution": {
            "market": "Data provided by CoinGecko",
            "onchain": "On-chain data provided by GeckoTerminal (CoinGecko API)",
        },
    }
    return JSONResponse(payload)


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True, "key_configured": bool(API_KEY), "cache_entries": len(_cache), **_stats}


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
