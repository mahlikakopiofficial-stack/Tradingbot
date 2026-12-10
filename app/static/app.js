const $=selector=>document.querySelector(selector);
const fmt=(value,digits=4)=>value==null||!Number.isFinite(Number(value))?"—":Number(value).toLocaleString(undefined,{maximumFractionDigits:digits});
const money=value=>value==null?"—":(Number(value)<0?"−":"")+"$"+fmt(Math.abs(Number(value)),2);
const esc=value=>String(value??"").replace(/[&<>"']/g,char=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
const pct=value=>value==null?"—":(Number(value)*100).toFixed(2)+"%";
const ageLabel=timestamp=>{if(!timestamp)return"—";const seconds=Math.max(0,Math.round((Date.now()-new Date(timestamp).getTime())/1000));return seconds<60?seconds+"s":Math.round(seconds/60)+"m"};
async function get(path){const response=await fetch(path,{cache:"no-store"});if(!response.ok)throw Error(path+" · HTTP "+response.status);return response.json()}
function setText(selector,value){$(selector).textContent=value}
function statusClass(value){return value?"good":"bad"}
function drawEquity(rows){
 const canvas=$("#equity-chart"),wrap=canvas.parentElement,empty=$("#chart-empty");
 const points=(rows||[]).slice().reverse().filter(row=>Number.isFinite(Number(row.equity)));
 if(points.length<2){empty.hidden=false;canvas.hidden=true;return}
 empty.hidden=true;canvas.hidden=false;
 const ratio=window.devicePixelRatio||1,width=Math.max(320,wrap.clientWidth),height=220;
 canvas.width=width*ratio;canvas.height=height*ratio;canvas.style.width="100%";canvas.style.height=height+"px";
 const ctx=canvas.getContext("2d");ctx.scale(ratio,ratio);
 const values=points.map(row=>Number(row.equity)),min=Math.min(...values),max=Math.max(...values),range=max-min||1;
 const pad={left:12,right:12,top:18,bottom:24},plotW=width-pad.left-pad.right,plotH=height-pad.top-pad.bottom;
 ctx.clearRect(0,0,width,height);ctx.strokeStyle="rgba(143,169,201,.18)";ctx.lineWidth=1;
 for(let i=0;i<4;i++){const y=pad.top+i*plotH/3;ctx.beginPath();ctx.moveTo(pad.left,y);ctx.lineTo(width-pad.right,y);ctx.stroke()}
 ctx.beginPath();values.forEach((value,index)=>{const x=pad.left+(index/(values.length-1))*plotW,y=pad.top+(1-(value-min)/range)*plotH;if(index===0)ctx.moveTo(x,y);else ctx.lineTo(x,y)});
 ctx.strokeStyle=values.at(-1)>=values[0]?"#54d6a0":"#f08b83";ctx.lineWidth=2.5;ctx.stroke();
 ctx.lineTo(width-pad.right,height-pad.bottom);ctx.lineTo(pad.left,height-pad.bottom);ctx.closePath();ctx.fillStyle="rgba(84,214,160,.08)";ctx.fill();
 ctx.fillStyle="#91a6c2";ctx.font="11px system-ui";ctx.fillText(money(max),pad.left,pad.top-5);ctx.fillText(money(min),pad.left,height-5);
}
function renderMarkets(items){
 setText("#market-count",items.length+" instruments");
 $("#markets-table").innerHTML=items.map(item=>{const mid=item.mid??item.last;return `<tr><td><strong>${esc(item.symbol)}</strong></td><td>${esc(item.asset_class)}</td><td>${fmt(mid,6)}</td><td>${fmt(item.bid,6)}</td><td>${fmt(item.ask,6)}</td><td>${item.spread_bps==null?"Not quoted":fmt(item.spread_bps,2)+" bps"}</td><td><span class="tag ${statusClass(item.depth_available)}">${item.depth_available?"Available":"Unavailable"}</span></td><td>${esc(item.source)}</td><td>${ageLabel(item.timestamp)}</td></tr>`}).join("")||'<tr><td colspan="9" class="empty">No market snapshots received.</td></tr>';
}
function renderSignals(items){
 $("#signals-table").innerHTML=items.map(item=>{
  const strategy=item.components?.daily_range_ema200||{},ind=strategy.indicators||{},action=strategy.action||"hold";
  const eligible=Boolean(strategy.entry_allowed);
  const valueArea=ind.val==null&&ind.vah==null?"—":fmt(ind.val,6)+" / "+fmt(ind.vah,6);\n  const dailyRange=ind.daily_low==null?"—":fmt(ind.daily_low,6)+" / "+fmt(ind.daily_high,6);
  return `<tr><td><strong>${esc(item.symbol)}</strong><small class="subcell">${esc(item.asset_class)}</small></td><td><span class="tag ${action==="buy"?"good":action==="sell"?"bad":"neutral"}">${esc(action.toUpperCase())}</span></td><td>${fmt(strategy.score,3)}</td><td><span class="tag ${eligible?"good":"neutral"}">${eligible?"Eligible":"Blocked / none"}</span></td><td>${fmt(ind.ema200,6)}</td><td>${fmt(ind.poc,6)}</td><td>${valueArea}</td><td>${dailyRange}</td><td class="reason-cell">${esc(strategy.reason||"No signal details")}</td></tr>`;
 }).join("")||'<tr><td colspan="9" class="empty">No strategy output yet.</td></tr>';
}
function renderTimeframes(data){
 const counts=data.history_counts||{},missing=new Set(data.missing||[]);
 const entries=Object.entries(counts);
 $("#timeframe-grid").innerHTML=entries.map(([key,count])=>{const timeframe=key.split(":").at(-1);const absent=missing.has(key);return `<div class="timeframe-item"><span>${esc(key)}</span><strong class="${absent?"bad-text":"good-text"}">${absent?"Missing":fmt(count,0)+" bars"}</strong></div>`}).join("")||'<div class="empty">No timeframe histories received.</div>';
 setText("#strategy-footnote","Primary strategy timeframe: "+data.strategy_timeframe+" · Configured: "+(data.configured||[]).join(", ")+" · Other intervals are monitored, not mandatory entry confirmations.");
}
function renderPositions(items){
 setText("#position-count",String(items.length));
 $("#positions-table").innerHTML=items.map(item=>`<tr><td><strong>${esc(item.symbol)}</strong><small class="subcell">${esc(item.asset_class)}</small></td><td>${Number(item.quantity)>=0?"Long":"Short"}</td><td>${fmt(Math.abs(item.quantity),6)}</td><td>${fmt(item.average_price,6)}</td><td>${fmt(item.mark_price,6)}</td></tr>`).join("")||'<tr><td colspan="5" class="empty">No open simulated positions.</td></tr>';
}
function renderOrders(items){
 $("#orders-table").innerHTML=items.slice(0,12).map(item=>`<tr><td>${esc(ageLabel(item.created_at))}</td><td>${esc(item.symbol)}</td><td>${esc(item.side)}</td><td>${fmt(item.quantity,6)}</td><td>${esc(item.status)}</td><td>${fmt(item.fill_price,6)}</td></tr>`).join("")||'<tr><td colspan="6" class="empty">No paper orders yet.</td></tr>';
}
function renderEvents(automation){
 setText("#automation-status",automation.enabled?"Paper automation enabled":"Paper automation disabled");
 const events=automation.events||[];
 $("#automation-events").innerHTML=events.slice(0,10).map(event=>`<div class="event-row"><span class="event-time">${esc(new Date(event.time).toLocaleTimeString())}</span><span class="tag neutral">${esc(event.type)}</span><strong>${esc(event.symbol)}</strong><span>${esc(event.detail)}</span></div>`).join("")||'<div class="empty">No automatic paper activity recorded. Automatic entries are disabled by default.</div>';
}
function renderReadiness(readiness){
 const ready=Boolean(readiness.ready_to_configure);
 setText("#readiness-chip",ready?"Feeds currently ready":"Checks outstanding");
 $("#readiness-details").innerHTML=`<strong>${ready?"Feed checks passed":"Feed checks need attention"}</strong> · ${readiness.feeds_seen||0} market snapshots · ${readiness.candle_histories_seen||0} primary histories · ${readiness.multi_timeframe_histories_seen||0} timeframe histories. <br>External checks: ${(readiness.external_checks_required||[]).map(esc).join(" · ")}`;
}
function renderDiagnostics(health,readiness,risk){
 const checks=[
  ["Service",health.status||"unknown",health.status==="ok"],
  ["Paper-only enforcement",health.paper_only?"Enabled":"Not confirmed",Boolean(health.paper_only)],
  ["Automatic entries",health.auto_trading?"Enabled":"Disabled (safe default)",!health.auto_trading],
  ["Feed readiness",readiness.ready_to_configure?"Ready":"Incomplete",Boolean(readiness.ready_to_configure)],
  ["Daily risk lock",risk.locked?"Locked":"Clear",!risk.locked],
  ["FX bid/ask",readiness.fx_provider==="public"?"Public indicative feed; order entry blocked without bid/ask":readiness.fx_provider==="mt5"?"Requires target-terminal verification":"Not configured",readiness.fx_provider!=="public"]
 ];
 $("#diagnostics").innerHTML=checks.map(([label,value,good])=>`<div class="diagnostic"><span>${esc(label)}</span><strong class="${good?"good-text":"warn-text"}">${esc(value)}</strong></div>`).join("");
}
async function refresh(){
 try{
  const [overview,markets,signals,positions,orders,automation,timeframes,equity,health,readiness,risk]=await Promise.all([
   get("/api/overview"),get("/api/markets"),get("/api/signals"),get("/api/positions"),get("/api/orders"),get("/api/automation"),get("/api/timeframes"),get("/api/equity"),get("/api/health"),get("/api/readiness"),get("/api/risk")
  ]);
  setText("#equity",money(overview.equity));setText("#cash",money(overview.cash));setText("#pnl",money(overview.realized_pnl));setText("#gross",money(overview.gross_exposure));
  setText("#exposure-note",overview.risk_locked?"Risk lock active":"Gross paper exposure");
  setText("#system-status",health.status==="ok"?"Systems operational":health.status==="degraded"?"Degraded feed / checks":"Starting services");
  setText("#last-updated","Updated "+new Date().toLocaleTimeString());
  renderMarkets(markets);renderSignals(signals);renderTimeframes(timeframes);renderPositions(positions);renderOrders(orders);renderEvents(automation);renderReadiness(readiness);
  setText("#daily-dd",pct(risk.daily_drawdown_fraction));setText("#daily-limit",pct(risk.daily_loss_limit_fraction));setText("#risk-lock",risk.locked?"ACTIVE":"CLEAR");
  $("#risk-lock").className=risk.locked?"bad-text":"good-text";
  setText("#risk-summary","Portfolio risk ceiling "+pct(risk.max_portfolio_risk_fraction)+" · Max positions "+risk.max_positions+" · Gross exposure cap "+fmt(risk.max_gross_exposure_multiple,2)+"x.");
  drawEquity(equity);renderDiagnostics(health,readiness,risk);
 }catch(error){setText("#system-status","API connection issue");$("#diagnostics").textContent=error.message}
}
async function showBacktest(url){
 const output=$("#backtest-result");output.textContent="Loading historical candles and running simulation…";
 try{const response=await fetch(url);const result=await response.json();if(!response.ok)throw Error(result.detail||"Backtest failed");output.textContent=JSON.stringify(result,null,2)}
 catch(error){output.textContent=error.message}
}
$("#run-bybit").addEventListener("click",()=>{const symbol=encodeURIComponent($("#backtest-symbol").value.trim().toUpperCase());const interval=encodeURIComponent($("#backtest-interval").value);showBacktest("/api/backtest/bybit/"+symbol+"?interval="+interval+"&limit=500")});
$("#run-public-fx").addEventListener("click",()=>{const symbol=encodeURIComponent($("#public-fx-symbol").value.trim().toUpperCase());const interval=encodeURIComponent($("#public-fx-interval").value);showBacktest("/api/backtest/fx/"+symbol+"?interval="+interval+"&limit=500")});
$("#run-mt5").addEventListener("click",()=>{const symbol=encodeURIComponent($("#mt5-symbol").value.trim().toUpperCase());const timeframe=encodeURIComponent($("#mt5-timeframe").value);showBacktest("/api/backtest/mt5/"+symbol+"?timeframe="+timeframe+"&limit=500")});
$("#run-backtest").addEventListener("click",async()=>{
 const output=$("#backtest-result");
 try{const candles=JSON.parse($("#backtest-input").value);const response=await fetch("/api/backtest",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({candles})});const result=await response.json();if(!response.ok)throw Error(result.detail||"Backtest failed");output.textContent=JSON.stringify(result,null,2)}
 catch(error){output.textContent=error.message}
});
$("#order-form").addEventListener("submit",async event=>{
 event.preventDefault();const button=event.submitter;button.disabled=true;button.textContent="Submitting simulation…";
 try{
  const data=new FormData(event.currentTarget);
  const body={asset_class:data.get("asset_class"),symbol:String(data.get("symbol")).trim().toUpperCase(),side:data.get("side"),quantity:Number(data.get("quantity")),mode:"paper",order_type:"market"};
  const response=await fetch("/api/paper/order",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const result=await response.json();if(!response.ok)throw Error(result.detail||"Paper order rejected");
  $("#order-result").textContent=JSON.stringify(result,null,2);await refresh();
 }catch(error){$("#order-result").textContent=error.message}
 finally{button.disabled=false;button.textContent="Simulate paper order"}
});
window.addEventListener("resize",()=>get("/api/equity").then(drawEquity).catch(()=>{}));
refresh();setInterval(refresh,5000);