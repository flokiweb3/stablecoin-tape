// Stablecoin Tape frontend. Talks only to our own backend (/api/snapshot).
// The CoinGecko API key never reaches the browser.
// ?refresh=N (seconds, min 10) overrides the default 30 s refresh
const REFRESH_MS = Math.max(10, Number(new URLSearchParams(location.search).get("refresh")) || 30) * 1000;
const $ = (s) => document.querySelector(s);
function showBanner(msg) {
  let b = document.getElementById("banner");
  if (!msg) { if (b) b.remove(); return; }
  if (!b) {
    b = document.createElement("div"); b.id = "banner";
    document.body.insertBefore(b, document.querySelector("header").nextSibling);
  }
  b.textContent = msg;
}
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function usd(v, d = 2) {
  if (v == null || isNaN(v)) return '<span class="mut">n/a</span>';
  const a = Math.abs(v);
  if (a >= 1e12) return "$" + (v / 1e12).toFixed(d) + "T";
  if (a >= 1e9) return "$" + (v / 1e9).toFixed(d) + "B";
  if (a >= 1e6) return "$" + (v / 1e6).toFixed(d) + "M";
  if (a >= 1e3) return "$" + (v / 1e3).toFixed(1) + "K";
  return "$" + v.toFixed(2);
}
function pct(v, d = 2) {
  if (v == null || isNaN(v)) return '<span class="mut">n/a</span>';
  const cls = v > 0.0005 ? "up" : v < -0.0005 ? "dn" : "mut";
  return `<span class="${cls}">${v > 0 ? "+" : ""}${v.toFixed(d)}%</span>`;
}
const price = (v) => (v == null ? '<span class="mut">n/a</span>' : "$" + Number(v).toFixed(4));
const short = (a) => (a ? a.slice(0, 4) + "…" + a.slice(-4) : "");
const hhmmss = (iso) => (iso ? iso.slice(11, 19) : "");
const coin = (img, sym, name) => `<div class="coin">${img ? `<img src="${esc(img)}" alt="">` : ""}<b>${esc(sym)}</b>${name ? `<small>${esc(name)}</small>` : ""}</div>`;

function renderKpis(d) {
  const c = d.global.category, st = d.solana.stables;
  const solVol = st.reduce((a, s) => a + (s.volume_24h_usd || 0), 0);
  const solSup = st.reduce((a, s) => a + (s.solana_supply_value_usd || 0), 0);
  const solLiq = st.reduce((a, s) => a + (s.total_reserve_usd || 0), 0);
  const k = [
    ["Stablecoin market cap", usd(c.market_cap), `24h ${pct(c.market_cap_change_24h_pct)}`, ""],
    ["Stablecoin 24h volume", usd(c.volume_24h), "all venues · CoinGecko category", ""],
    ["Stables tracked on Solana", String(st.length), "official mints via platform data", ""],
    ["Solana DEX volume 24h", usd(solVol), "sum across tracked stables", "calc"],
    ["Solana pool liquidity", usd(solLiq), "sum of token reserves in pools", "calc"],
    ["Supply minted on Solana", usd(solSup), c.market_cap ? `${((solSup / c.market_cap) * 100).toFixed(2)}% of category mcap` : "", "calc"],
  ];
  $("#kpis").innerHTML = k.map(([l, v, s, cls]) => `<div class="kpi ${cls}"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${s}</div></div>`).join("");
}

function renderGlobal(d) {
  const total = d.global.category.market_cap || 1;
  $("#global tbody").innerHTML = d.global.coins.map((c, i) => {
    const share = (c.market_cap / total) * 100;
    return `<tr><td class="mut">${i + 1}</td><td class="n">${coin(c.image, c.symbol, c.name)}</td>
      <td class="r">${usd(c.market_cap)}</td>
      <td><div class="share"><div class="b"><i style="width:${Math.min(100, share).toFixed(2)}%"></i></div><span>${share.toFixed(2)}%</span></div></td>
      <td class="r">${pct(c.market_cap_change_24h_pct)}</td><td class="r">${price(c.price)}</td>
      <td class="r">${pct(c.price_change_7d_pct, 3)}</td><td class="r">${pct(c.price_change_30d_pct, 3)}</td><td class="r">${usd(c.volume_24h)}</td></tr>`;
  }).join("");
}

function renderVenues(d) {
  const ins = Object.fromEntries(d.insight.rows.map((r) => [r.symbol, r]));
  $("#venues tbody").innerHTML = d.solana.stables.map((s) => {
    const r = ins[s.symbol] || {}, tp = (s.top_pools || [])[0];
    const sh = r.share_of_supply_on_solana_pct;
    return `<tr><td class="n">${coin(s.image, s.symbol)}</td>
      <td><a href="https://solscan.io/token/${esc(s.mint)}" target="_blank" rel="noopener">${short(s.mint)}</a></td>
      <td class="r">${price(s.price_usd)}</td><td class="r">${pct(s.price_change_24h_pct)}</td>
      <td class="r">${usd(s.volume_24h_usd)}</td><td class="r">${usd(s.total_reserve_usd)}</td>
      <td class="r">${usd(s.solana_supply_value_usd)}</td>
      <td class="r">${sh == null ? '<span class="mut">n/a</span>' : sh.toFixed(1) + "%"}${r.supply_share_flag ? '<span class="flag" title="Onchain supply value exceeds reported market cap">⚑</span>' : ""}</td>
      <td class="n">${tp ? `${esc(tp.name)} <span class="mut">· ${esc(tp.dex)}</span>` : '<span class="mut">n/a</span>'}</td></tr>`;
  }).join("");
  const pools = [...d.solana.pools].sort((a, b) => (b.volume_24h_usd || 0) - (a.volume_24h_usd || 0)).slice(0, 12);
  $("#pools tbody").innerHTML = pools.map((p) => `<tr><td class="n"><b>${esc(p.name)}</b></td><td class="mut">${esc(p.dex)}</td><td>${esc(p.for_symbol)}</td>
      <td class="r">${p.reserve_usd == null ? '<span class="mut" title="Not reported for this venue">n/a</span>' : usd(p.reserve_usd)}${p.reserve_flag ? '<span class="flag" title="Pool reserve exceeds 2× the token\'s total Solana reserve: likely mispriced counter-token">⚑</span>' : ""}</td>
      <td class="r">${usd(p.volume_24h_usd)}</td><td class="r">${(p.tx_24h || 0).toLocaleString("en-US")}</td><td class="r">${pct(p.price_change_24h_pct)}</td>
      <td><a href="https://www.geckoterminal.com/solana/pools/${esc(p.address)}?utm_source=stablecoin-tape&utm_medium=referral" target="_blank" rel="noopener">${short(p.address)}</a></td></tr>`).join("");
  const h = d.solana.hidden_low_volume || [];
  $("#hidden-note").innerHTML = `Liquidity = token reserve across Solana pools. Supply on Solana = onchain mint supply × price. ⚑ = flagged value, see tooltip.` +
    (h.length ? ` Hidden for &lt;${usd(d.solana.min_volume_usd, 0)} Solana DEX volume: ${h.map(esc).join(", ")}.` : "");
}

function renderInsight(d) {
  const ins = d.insight;
  let hl = esc(ins.headline || "");
  hl = hl.replace(/(\d+\.\d%)/g, "<b>$1</b>");
  $("#headline").innerHTML = hl;
  const rows = ins.rows.slice(0, 8);
  const max = Math.max(...rows.map((r) => Math.max(r.global_mcap_share_pct, r.solana_dex_volume_share_pct)), 1);
  $("#bars").innerHTML = rows.map((r) => `<div class="bar"><div class="sym">${esc(r.symbol)}</div>
    <div class="tracks"><div class="t a"><i style="width:${(r.global_mcap_share_pct / max) * 100}%"></i></div><div class="t b"><i style="width:${(r.solana_dex_volume_share_pct / max) * 100}%"></i></div></div>
    <div class="nums">${r.global_mcap_share_pct.toFixed(1)}% mcap<br><b>${r.solana_dex_volume_share_pct.toFixed(1)}% vol</b></div></div>`).join("");
  $("#method").textContent = "Method: " + ins.method;
}

let seenTx = new Set(), firstTape = true;
function renderTape(d) {
  const t = d.tape;
  $("#tape-pools").textContent = t.pools.map((p) => `${p.name} · ${p.dex}`).join("  |  ") || "—";
  $("#tape").innerHTML = t.trades.slice(0, 34).map((x) => {
    const isNew = !firstTape && !seenTx.has(x.tx_hash);
    return `<div class="trow${isNew ? " new" : ""}"><span class="mut">${hhmmss(x.time)}</span><span class="pool">${esc(x.pool)}</span>
      <span class="sw">${fmtAmt(x.from_amount)} ${esc(x.from_symbol)}<span class="ar">→</span>${fmtAmt(x.to_amount)} ${esc(x.to_symbol)}</span>
      <span class="usd${(x.volume_usd || 0) >= 10000 ? " big" : ""}">${usd(x.volume_usd)}</span>
      <a href="https://solscan.io/tx/${esc(x.tx_hash)}" target="_blank" rel="noopener">${esc((x.tx_hash || "").slice(0, 5))}</a></div>`;
  }).join("");
  seenTx = new Set(t.trades.map((x) => x.tx_hash));
  firstTape = false;
}
function fmtAmt(v) {
  if (v == null) return "?";
  if (v >= 1e6) return (v / 1e6).toFixed(2) + "M";
  if (v >= 1e3) return (v / 1e3).toFixed(1) + "K";
  return v >= 1 ? v.toFixed(2) : v.toFixed(4);
}

async function load() {
  const pill = $("#live");
  try {
    const r = await fetch("/api/snapshot", { cache: "no-store" });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      if (d.error === "key_not_configured") {
        showBanner(d.message || "COINGECKO_API_KEY is not set on the server. Add it in your host's environment variables and redeploy.");
        pill.className = "pill err";
        pill.querySelector("span").textContent = "key not configured";
        return;
      }
      if (d.error === "upstream_auth_failed") {
        showBanner(d.message || "CoinGecko rejected the API key (HTTP 401). Check that COINGECKO_API_KEY is the correct Pro/Analyst key, with no extra spaces, quotes, or newlines, then redeploy.");
        pill.className = "pill err";
        pill.querySelector("span").textContent = "key rejected";
        return;
      }
      throw new Error(d.message || d.error || d.detail || String(r.status));
    }
    showBanner();
    renderKpis(d); renderGlobal(d); renderVenues(d); renderInsight(d); renderTape(d);
    $("#updated").textContent = d.generated_at.replace("T", " ").replace("Z", " UTC");
    pill.className = "pill ok"; pill.querySelector("span").textContent = `live · ${REFRESH_MS / 1000}s refresh`;
    document.body.dataset.ready = "1";
  } catch (e) {
    pill.className = "pill err"; pill.querySelector("span").textContent = "error: " + e.message;
  }
}
setInterval(() => { $("#clock").textContent = new Date().toISOString().slice(11, 19); }, 250);
load(); setInterval(load, REFRESH_MS);
