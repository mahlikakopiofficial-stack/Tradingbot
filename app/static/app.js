const fmt=x=>x==null?"—":Number(x).toLocaleString(undefined,{maximumFractionDigits:6});
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function get(path){const response=await fetch(path);if(!response.ok)throw Error(response.statusText);return response.json()}
async function refresh(){
  try{
    const paths=["/api/overview","/api/markets","/api/signals","/api/positions","/api/orders","/api/automation","/api/timeframes"];
    const data=await Promise.all(paths.map(get));
    const overview=data[0],markets=data[1],signals=data[2],positions=data[3],orders=data[4],automation=data[5],timeframes=data[6];
    document.querySelector("#equity").textContent="$"+fmt(overview.equity);
    document.querySelector("#cash").textContent="$"+fmt(overview.cash);
    document.querySelector("#pnl").textContent="$"+fmt(overview.realized_pnl);
    document.querySelector("#gross").textContent="$"+fmt(overview.gross_exposure);
    document.querySelector("#markets").innerHTML=markets.map(item=>"<tr><td>"+esc(item.symbol)+"</td><td>"+esc(item.asset_class)+"</td><td>"+fmt(item.bid)+"</td><td>"+fmt(item.ask)+"</td><td>"+fmt(item.spread_bps)+"</td><td>"+(item.depth_available?"Available":"Unavailable")+"</td><td>"+esc(item.source)+"</td></tr>").join("")||"<tr><td colspan=7>No quotes yet</td></tr>";
    document.querySelector("#signals").innerHTML=signals.map(item=>{
      const strategy=item.components.volume_liquidity_strategy||{},indicators=strategy.indicators||{};
      const pool=levels=>(levels||[]).slice(0,3).map(level=>fmt(level.price)+" ("+level.touches+"x)").join(", ")||"—";
      return "<tr><td>"+esc(item.symbol)+"</td><td>"+fmt(strategy.score)+"</td><td>"+esc(strategy.action||"hold")+"</td><td>"+fmt(indicators.poc)+"</td><td>"+fmt(indicators.val)+" / "+fmt(indicators.vah)+"</td><td>"+pool(indicators.liquidity_sell_side)+"</td><td>"+pool(indicators.liquidity_buy_side)+"</td><td>"+fmt(indicators.volume_ratio)+"x</td></tr>";
    }).join("")||"<tr><td colspan=8>No candle history or signals yet</td></tr>";
    document.querySelector("#positions").innerHTML=positions.map(item=>"<p>"+esc(item.symbol)+": "+fmt(item.quantity)+" @ "+fmt(item.average_price)+" (mark "+fmt(item.mark_price)+")</p>").join("")||"No positions";
    document.querySelector("#health").textContent=Object.entries(overview.feed_errors).map(([key,value])=>esc(key)+": "+esc(value)).join("\n")||"Feeds reporting normally";
    document.querySelector("#timeframes").textContent=JSON.stringify(timeframes,null,2);
    document.querySelector("#automation").textContent="Status: "+(automation.enabled?"AUTO PAPER ON":"OFF")+"\n"+automation.events.slice(0,12).map(item=>esc(item.time)+" · "+esc(item.type)+" · "+esc(item.symbol)+" · "+esc(item.detail)).join("\n");
    document.querySelector("#orders").textContent=orders.slice(0,10).map(item=>esc(item.symbol)+" "+esc(item.side)+" "+fmt(item.quantity)+" · "+esc(item.status)+" · "+fmt(item.fill_price)+" · "+esc(item.reason)).join("\n")||"No orders";
  }catch(error){document.querySelector("#health").textContent=error.message}
}
async function showBacktest(url){
  const output=document.querySelector("#backtest-result");
  output.textContent="Loading historical candles and running simulation…";
  try{
    const response=await fetch(url);
    const result=await response.json();
    if(!response.ok)throw Error(result.detail||"Backtest failed");
    output.textContent=JSON.stringify(result,null,2);
  }catch(error){output.textContent=error.message}
}
document.querySelector("#run-bybit").addEventListener("click",()=>{
  const symbol=encodeURIComponent(document.querySelector("#backtest-symbol").value.trim().toUpperCase());
  const interval=encodeURIComponent(document.querySelector("#backtest-interval").value);
  showBacktest("/api/backtest/bybit/"+symbol+"?interval="+interval+"&limit=200");
});
document.querySelector("#run-public-fx").addEventListener("click",()=>{
  const symbol=encodeURIComponent(document.querySelector("#public-fx-symbol").value.trim().toUpperCase());
  const interval=encodeURIComponent(document.querySelector("#public-fx-interval").value);
  showBacktest("/api/backtest/fx/"+symbol+"?interval="+interval+"&limit=200");
});
document.querySelector("#run-mt5").addEventListener("click",()=>{
  const symbol=encodeURIComponent(document.querySelector("#mt5-symbol").value.trim().toUpperCase());
  const timeframe=encodeURIComponent(document.querySelector("#mt5-timeframe").value);
  showBacktest("/api/backtest/mt5/"+symbol+"?timeframe="+timeframe+"&limit=200");
});
document.querySelector("#run-backtest").addEventListener("click",async()=>{
  const output=document.querySelector("#backtest-result");
  try{
    const candles=JSON.parse(document.querySelector("#backtest-input").value);
    const response=await fetch("/api/backtest",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({candles:candles})});
    const result=await response.json();
    if(!response.ok)throw Error(result.detail||"Backtest failed");
    output.textContent=JSON.stringify(result,null,2);
  }catch(error){output.textContent=error.message}
});
document.querySelector("#order").addEventListener("submit",async event=>{
  event.preventDefault();
  const data=new FormData(event.target);
  const body={asset_class:data.get("asset_class"),symbol:data.get("symbol").toUpperCase(),side:data.get("side"),quantity:Number(data.get("quantity")),mode:"paper",order_type:"market"};
  const response=await fetch("/api/paper/order",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  document.querySelector("#result").textContent=JSON.stringify(await response.json(),null,2);
  refresh();
});
refresh();
setInterval(refresh,5000);
