/**
 * Signal Card — Entry / Stop / T1 / T2 zonalari aniq ko'rinadigan komponent
 * TradingView AI indicator uslubida
 */

window.PF = window.PF || {};

PF.renderSignalCard = function (trade, containerId) {
  const el = document.getElementById(containerId);
  if (!el || !trade) return;

  const isBuy = (trade.side || "").toLowerCase() === "buy";
  const sideColor = isBuy ? "#22c55e" : "#ef4444";
  const sideBg = isBuy ? "rgba(34,197,94,0.12)" : "rgba(239,68,68,0.12)";

  // Narx oralig'ini hisoblash (Stop → T2)
  const prices = [trade.stop, trade.entry, trade.t1, trade.t2].filter(Boolean);
  const minP = Math.min(...prices);
  const maxP = Math.max(...prices);
  const range = maxP - minP || 1;

  function pct(price) {
    return ((price - minP) / range) * 100;
  }

  const stopPct = pct(trade.stop);
  const entryPct = pct(trade.entry);
  const t1Pct = pct(trade.t1);
  const t2Pct = pct(trade.t2);

  el.innerHTML = `
    <div class="signal-card" style="
      background: #141418;
      border: 1px solid #22222a;
      border-radius: 16px;
      padding: 18px;
      margin-bottom: 12px;
    ">
      <!-- Header -->
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
        <div style="display:flex; align-items:center; gap:10px;">
          <div style="
            background:${sideBg}; color:${sideColor};
            font-weight:700; font-size:13px; padding:4px 10px; border-radius:8px;
          ">${isBuy ? "BUY" : "SELL"}</div>
          <div style="font-size:18px; font-weight:600;">${trade.symbol}</div>
          ${trade.strong ? '<span style="font-size:11px; color:#f97316; background:rgba(249,115,22,0.12); padding:2px 7px; border-radius:6px;">STRONG</span>' : ''}
        </div>
        <div style="text-align:right; font-size:12px; color:#8b8b9a;">
          ${trade.confidence ? `AI ${trade.confidence}/10` : ''}
          ${trade.score ? `<br>${trade.score}/${trade.of || 6} checks` : ''}
        </div>
      </div>

      <!-- Price Zone Visual -->
      <div style="position:relative; height:56px; background:#0b0b0f; border-radius:10px; margin-bottom:16px; overflow:hidden;">
        <!-- Zones background -->
        <div style="position:absolute; left:0; right:0; top:0; bottom:0; display:flex;">
          <div style="flex:1; background:rgba(239,68,68,0.08);"></div>
          <div style="flex:1.2; background:rgba(34,197,94,0.06);"></div>
          <div style="flex:1; background:rgba(34,197,94,0.12);"></div>
        </div>

        <!-- Stop line -->
        <div style="position:absolute; left:${stopPct}%; top:0; bottom:0; width:2px; background:#ef4444;"></div>
        <div style="position:absolute; left:${stopPct}%; top:4px; transform:translateX(-50%); font-size:10px; color:#ef4444; font-weight:600;">STOP</div>

        <!-- Entry marker -->
        <div style="position:absolute; left:${entryPct}%; top:50%; transform:translate(-50%,-50%);">
          <div style="
            width:14px; height:14px; border-radius:50%;
            background:${sideColor}; border:2px solid #fff;
            box-shadow:0 0 8px ${sideColor};
          "></div>
        </div>
        <div style="position:absolute; left:${entryPct}%; bottom:4px; transform:translateX(-50%); font-size:10px; color:${sideColor}; font-weight:600;">ENTRY</div>

        <!-- T1 line -->
        <div style="position:absolute; left:${t1Pct}%; top:0; bottom:0; width:2px; background:#22c55e; opacity:0.8;"></div>
        <div style="position:absolute; left:${t1Pct}%; top:4px; transform:translateX(-50%); font-size:10px; color:#22c55e; font-weight:600;">T1</div>

        <!-- T2 line -->
        <div style="position:absolute; left:${t2Pct}%; top:0; bottom:0; width:2px; background:#4ade80; opacity:0.6;"></div>
        <div style="position:absolute; left:${t2Pct}%; top:4px; transform:translateX(-50%); font-size:10px; color:#4ade80; font-weight:600;">T2</div>
      </div>

      <!-- Numbers -->
      <div style="display:grid; grid-template-columns:repeat(4,1fr); gap:8px; text-align:center;">
        <div>
          <div style="font-size:11px; color:#8b8b9a; margin-bottom:2px;">Stop</div>
          <div style="font-size:14px; font-weight:600; color:#ef4444;">$${Number(trade.stop).toFixed(2)}</div>
        </div>
        <div>
          <div style="font-size:11px; color:#8b8b9a; margin-bottom:2px;">Entry</div>
          <div style="font-size:14px; font-weight:600;">$${Number(trade.entry).toFixed(2)}</div>
        </div>
        <div>
          <div style="font-size:11px; color:#8b8b9a; margin-bottom:2px;">T1</div>
          <div style="font-size:14px; font-weight:600; color:#22c55e;">$${Number(trade.t1).toFixed(2)}</div>
        </div>
        <div>
          <div style="font-size:11px; color:#8b8b9a; margin-bottom:2px;">T2</div>
          <div style="font-size:14px; font-weight:600; color:#4ade80;">$${Number(trade.t2).toFixed(2)}</div>
        </div>
      </div>

      ${trade.reason ? `
        <div style="margin-top:12px; padding-top:10px; border-top:1px solid #22222a; font-size:12px; color:#8b8b9a;">
          ${trade.reason}
        </div>
      ` : ''}
    </div>
  `;
};

// Demo
PF.demoSignal = function (containerId) {
  PF.renderSignalCard({
    symbol: "AAPL",
    side: "buy",
    entry: 178.45,
    stop: 174.20,
    t1: 184.80,
    t2: 191.50,
    strong: true,
    confidence: 8,
    score: 5,
    of: 6,
    reason: "Trend: price > EMA50 > EMA200 · RSI 41 · Volume spike"
  }, containerId);
};
