"use strict";
const $ = id => document.getElementById(id);
const data = JSON.parse($("data").textContent);
const {points, issues, stats, labels, profile} = data;
const {channels, period_s: period} = profile;
const first = points[0], last = points[points.length - 1];
const byLine = new Map(points.map(p => [p.line, p]));
const byStamp = new Map(points.map(p => [p.timestamp, p]));
const invalid = new Map(issues.filter(e => e.channel).map(e => [e.line + ":" + e.channel, e]));
const fmt = n => n == null ? "—" : String(Number(n.toPrecision(5)));
const unit = c => c.unit ? " (" + c.unit + ")" : "";
let selected = channels[0], focusPoint = null, page = 0;
const pageSize = 8;

function element(tag, text) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  return node;
}
function svg(tag, attributes, parent = $("chart")) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  parent.append(node);
  return node;
}
function shortTime(p) {
  const parts = p.timestamp.split(" ");
  return first.timestamp.slice(0, 10) === last.timestamp.slice(0, 10)
    ? parts[1].split("+")[0] : parts[0].slice(5) + " " + parts[1].slice(0, 5);
}
$("period").textContent = first.timestamp + "  —  " + shortTime(last) +
  "　 ·　每 " + period + " 秒采样　 ·　" + channels.length + " 个通道";
$("print").onclick = () => window.print();
for (const line of new Set(issues.map(e => Math.min(104,Math.round(104*e.line/(data.rows+1)))))) {
  svg("rect",{x:line,y:4,width:2,height:20,fill:"#cf5929",rx:1},$("rug"));
}
svg("path",{d:"M0 24H106",stroke:"#dfcdb9"},$("rug"));

function choose(channel, point = null) {
  selected = channel;
  focusPoint = point;
  [...$("channels").children].forEach((btn,i) => btn.setAttribute("aria-pressed",channels[i] === channel));
  $("title").textContent = channel.label + unit(channel);
  $("bounds").textContent = channel.low == null && channel.high == null ? "未设阈值" :
    "范围 " + (channel.low ?? "−∞") + " 至 " + (channel.high ?? "+∞");
  $("summary").replaceChildren();
  const s = stats[channel.key];
  for (const [label,number] of [["均值",s.average],["最小",s.minimum],["最大",s.maximum]]) {
    const wrap = element("div",label);
    wrap.append(element("b",fmt(number)));
    $("summary").append(wrap);
  }
  $("reset").hidden = !point;
  draw();
}
channels.forEach((c,index) => {
  const valid = stats[c.key].valid, pct = 100*valid/points.length;
  const btn = element("button"), top = element("div");
  top.className = "row";
  top.append(element("b", c.label),element("b",pct.toFixed(1)+"%"));
  const track = element("span"), fill = element("i");
  track.className = "track";
  fill.style.width = pct+"%";
  track.append(fill);
  btn.append(top,element("small",c.key+unit(c)+"　·　"+valid+" / "+points.length),track);
  btn.onclick = () => { choose(c); renderTable(); };
  $("channels").append(btn);
  $("channel").add(new Option(c.label+" · "+c.key,String(index)));
});
$("reset").onclick = () => { choose(selected); renderTable(); };

function draw() {
  const chart = $("chart");
  const w = chart.clientWidth, h = chart.clientHeight;
  if (!w || !h) return;
  const left = w < 480 ? 47 : 58, right = w - 14, bottom = h - 34, top = 19;
  const x = p => last.seconds ? left+(right-left)*p.seconds/last.seconds : (left+right)/2;
  const value = p => p.values[selected.key];
  const bad = p => invalid.get(p.line+":"+selected.key);
  const raw = p => {
    const e = bad(p);
    if (e && (e.code==="high" || e.code==="low")) {
      const n = Number(e.raw);
      return Number.isFinite(n) ? n : null;
    }
    return value(p);
  };
  const series = points.map(raw).filter(n => n != null);
  // Normalize before subtracting the extremes to avoid overflow on large readings.
  const scale = series.reduce((n,v)=>Math.max(n,Math.abs(v)),0) || 1;
  const normalized = series.map(v=>v/scale);
  const lo = series.length ? Math.min(...normalized) : 0;
  const hi = series.length ? Math.max(...normalized) : 1;
  const pad = (hi-lo)*0.12 || 0.1;
  const y = n => top + (hi+pad-n/scale)/(hi-lo+2*pad)*(bottom-top);
  chart.replaceChildren();
  $("tip").hidden = true;
  const defs = svg("defs",{});
  const grad = svg("linearGradient",{id:"fade",x1:0,y1:0,x2:0,y2:1},defs);
  for (const [offset,opacity] of [[0,.21],[1,.01]]) {
    svg("stop",{offset,"stop-color":"#199b84","stop-opacity":opacity},grad);
  }
  const hatch = svg("pattern",{id:"hatch",width:6,height:6,patternUnits:"userSpaceOnUse",patternTransform:"rotate(30)"},defs);
  svg("rect",{width:6,height:6,fill:"#fff6e5"},hatch);
  svg("path",{d:"M0 0V6",stroke:"#ebcc96","stroke-width":2},hatch);
  function tick(tx,ty,label,anchor) {
    svg("text",{x:tx,y:ty,"text-anchor":anchor,fill:"#607672","font-size":11}).textContent=label;
  }
  for(let i=0;i<=4;i++) {
    const yy=top+(bottom-top)*i/4;
    svg("path",{d:"M"+left+" "+yy+"H"+right,stroke:"#e1e9e5","stroke-dasharray":"4 4"});
    const n = (hi+pad-(hi-lo+2*pad)*i/4)*scale;
    if(series.length && Number.isFinite(n)) tick(left-9,yy+4,Number(n.toPrecision(4)),"end");
  }
  const steps = Math.min(points.length-1,Math.max(1,Math.floor((right-left)/125)));
  let priorTick = -Infinity;
  for(let i=0;i<=steps;i++) {
    const p = points[Math.round((points.length-1)*i/(steps||1))];
    if (i!==steps && (x(p)-priorTick<100 || right-x(p)<105)) continue;
    tick(x(p),bottom+22,shortTime(p),!steps?"middle":i===0?"start":i===steps?"end":"middle");
    priorTick=x(p);
  }
  let segment=[];
  function finish() {
    if(segment.length===1) {
      const p=segment[0];
      svg("circle",{cx:x(p),cy:y(value(p)),r:3,fill:"#007662"});
    } else if(segment.length>1) {
      const d="M"+segment.map(p=>x(p).toFixed(2)+" "+y(value(p)).toFixed(2)).join("L");
      svg("path",{d:d+"V"+bottom+"H"+x(segment[0])+"Z",fill:"url(#fade)"});
      svg("path",{d,fill:"none",stroke:"#007662","stroke-width":2.2,"stroke-linejoin":"round"});
    }
    segment=[];
  }
  points.forEach((p,i)=>{
    if(p.missed) {
      finish();
      const start=x(points[i-1]);
      svg("rect",{x:start,y:top,width:Math.max(2,x(p)-start),height:bottom-top,fill:"url(#hatch)"});
    }
    if(value(p)==null) finish();
    else segment.push(p);
  });
  finish();
  // Limit overdraw for dense bad readings: one mark per pair of screen pixels.
  const seen = new Set();
  for(const p of points) {
    if (!bad(p)) continue;
    const cy=raw(p)==null?bottom:y(raw(p));
    const key=Math.round(x(p)/2)+":"+Math.round(cy/2);
    if(seen.has(key)) continue;
    seen.add(key);
    svg("circle",{cx:x(p),cy,r:4.2,fill:"#d65a23",stroke:"white","stroke-width":1.4});
  }
  if(!series.length) tick((left+right)/2,h/2,"此通道没有可绘制的数字","middle");
  const cursor=svg("path",{stroke:"#305950","stroke-dasharray":"3 3"});
  const mark=svg("circle",{r:5,stroke:"white","stroke-width":2});
  function show(p) {
    const tip=$("tip");
    tip.hidden=!p;
    mark.style.display=cursor.style.display=p?"":"none";
    if(!p) return;
    cursor.setAttribute("d","M"+x(p)+" "+top+"V"+bottom);
    mark.setAttribute("cx",x(p));
    mark.setAttribute("cy",raw(p)==null?bottom:y(raw(p)));
    mark.setAttribute("fill",bad(p)?"#d65a23":"#007662");
    const e=bad(p);
    tip.textContent="第 "+p.line+" 行 · "+p.timestamp+"\n"+
      (e?labels[e.code]+"  "+e.raw:fmt(value(p))+" "+selected.unit)+
      (p.missed?" · 漏 "+p.missed+" 次":"");
    tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,x(p)+(x(p)>w/2?-tip.offsetWidth-10:10)))+"px";
  }
  function nearest(evt) {
    const target=evt.clientX-chart.getBoundingClientRect().left;
    let i=0,j=points.length-1;
    while(i<j) {
      const mid=Math.floor((i+j)/2);
      if(x(points[mid])<target) i=mid+1; else j=mid;
    }
    return i && target-x(points[i-1])<x(points[i])-target ? points[i-1] : points[i];
  }
  chart.onpointermove=e=>show(nearest(e));
  chart.onpointerleave=()=>show(focusPoint);
  chart.onclick=e=>{focusPoint=nearest(e);show(focusPoint);$("reset").hidden=false;renderTable();};
  show(focusPoint);
}

for(const key of Object.keys(labels)) {
  if(issues.some(e=>e.code===key)) $("code").add(new Option(labels[key],key));
}
function renderTable(printing=false) {
  const c=$("channel").value, k=$("code").value;
  const filtered=issues.filter(e=>(!k || k===e.code) &&
    (!c || (c==="*" ? !e.channel : e.channel===channels[Number(c)].key)));
  const count=filtered.length;
  $("total").textContent=count+" 条";
  $("page").textContent=count ? "第 "+(page+1)+" / "+Math.ceil(count/pageSize)+" 页" : "0 条";
  $("prev").disabled=page===0;
  $("next").disabled=(page+1)*pageSize>=count;
  $("list").replaceChildren();
  if (!count) {
    const tr=element("tr"), td=element("td",issues.length?"没有匹配的异常，请调整筛选。":"所有采样均通过当前规则。");
    td.colSpan=7;
    tr.append(td);
    $("list").append(tr);
  }
  for(const e of printing?filtered:filtered.slice(page*pageSize,(page+1)*pageSize)) {
    const tr=element("tr"), type=element("td"), badge=element("span",labels[e.code]);
    badge.className="tag"+(e.channel?"":" time");
    type.append(badge);
    const ch=channels.find(x=>x.key===e.channel);
    tr.append(element("td",e.line),element("td",e.timestamp || "—"),
      element("td",ch?ch.label:"时间轴"),type,element("td",e.raw || "—"),element("td",e.detail));
    const action=element("td");
    const p=byLine.get(e.line) || byStamp.get(e.timestamp);
    if(p) {
      const go=element("button",e.code==="duplicate"?"首条":"定位");
      go.onclick=()=>{choose(ch||selected,p);renderTable();$("frame").scrollIntoView({block:"center"});};
      action.append(go);
      if (focusPoint===p) tr.className="focused";
    } else action.textContent="—";
    tr.append(action);
    $("list").append(tr);
  }
}
$("channel").onchange=$("code").onchange=()=>{page=0;renderTable();};
$("prev").onclick=()=>{page--;renderTable();};
$("next").onclick=()=>{page++;renderTable();};
window.addEventListener("beforeprint",()=>{renderTable(true);draw();});
window.addEventListener("afterprint",()=>{renderTable();draw();});
choose(selected);
renderTable();
new ResizeObserver(draw).observe($("frame"));
