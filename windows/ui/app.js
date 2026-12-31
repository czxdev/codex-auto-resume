"use strict";
const $ = s => document.querySelector(s);
const esc = v => String(v ?? "—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pending = new Map();
let seq=0, busy=false, page="home", threads=[], version, dict={}, query="", prefs={lang:"zh-Hans",theme:"system"};
const t = k => dict[prefs.lang]?.[k] || k;
window.receiveRelay = (id,result) => {
  const job=pending.get(id);
  if(!job)return;
  pending.delete(id);
  result.error ? job.reject(Error(result.error)) : job.resolve(result.value);
};
function call(op, data={}){
  return new Promise((resolve,reject)=>{
    const id=++seq;
    pending.set(id,{resolve,reject});
    window.relayNative("__WINDOW_KEY__",id,{op,lang:prefs.lang,...data}).catch(e=>{pending.delete(id);reject(e)});
  });
}
function notice(msg="",error=false){
  $("#notice").textContent=msg;
  $("#notice").className=error?"fail":"";
}
let guardData, host="", guardQuery="";
const pages={
 home:["概览","M3 3h7v8H3z M14 3h7v5h-7z M3 15h7v6H3z M14 12h7v9h-7z"],
 guard:["自动续跑","M12 2 3 6v6q0 6 9 10 9-4 9-10V6z M8 12l3 3 5-6"],
 sessions:["会话","M5 4h14q2 0 2 2v10q0 2-2 2H9l-6 4V6q0-2 2-2 M8 9h8 M8 13h5"],
 settings:["设置","M3 6h4m5 0h9M3 18h9m5 0h4 M12 6a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M17 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0"]
};
const button=(op,key,primary=false,i="")=>`<button type="button" data-op="${op}" data-i="${i}" class="${primary?"primary":""}">${t(key)}</button>`;
const when=n=>n?new Date(n>1e11?n:n*1000).toLocaleString(prefs.lang,{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"}):"—";
function sessions(recent=false){
 const list=recent?threads.slice(0,6):threads.filter(s=>[s.title,s.id,s.cwd].join(" ").toLowerCase().includes(query.toLowerCase()));
 return list.map(s=>`<button class="item" data-op="inspect" data-i="${esc(s.id)}"><span class="symbol">↗</span><span><strong class="cut">${esc(s.title||s.id)}</strong><small class="cut">${esc(s.cwd)}</small></span><small>${when(s.updated_at)}</small></button>`).join("")||`<p>${t("暂无会话")}</p>`;
}
function home(){
 return `<article class="hero row"><div><h2>${t("自动续跑")}</h2><p>${t("额度不足时暂停任务，额度恢复后继续。")}</p></div>${button("guard","选择会话",true)}</article>
 <article><div class="row head"><h2>${t("最近会话")}</h2>${button("sessions","查看全部")}</div>${sessions(true)}</article>`;
}
const select=(key,label,items,chosen)=>`<label>${t(label)}<select name="${key}">${items.map(([v,l])=>`<option value="${esc(v)}" ${v===chosen?"selected":""}>${esc(l)}</option>`).join("")}</select></label>`;
const submit=k=>`<button class="primary">${t(k)}</button>`;
function preferences(){
 return `<article><form id="prefs">${select("lang","界面语言",[["zh-Hans","简体中文"],["zh-Hant","繁體中文"],["en","English"],["ja","日本語"]],prefs.lang)}
 ${select("theme","外观",[["system",t("跟随系统")],["light",t("亮色")],["dark",t("暗色")]],prefs.theme)}
 ${select("numbers","数字格式",[["full",t("完整数值")],["compact",t("简写")]],prefs.numbers)}
 ${submit("保存设置")}</form></article>
 <article><h2>Codex Auto Resume · __PLATFORM__ · ${esc(version)}</h2></article>`;
}
function guardPhase(phase){
 const labels={watching:t("监控中"),waiting:t("等待中"),interrupting:t("正在暂停"),stopping:t("正在停止监控"),
  stopped:t("已停止监控"),finished:t("已结束"),offline:t("监控已离线"),attention:t("需要处理"),uncertain:t("待确认")};
 return labels[phase]||t("需要处理");
}
function guardList(){
 const rows=guardData.threads.map((s,i)=>{
  if((host&&s.hostId!==host)||![s.name,s.cwd,s.id].join(" ").toLowerCase().includes(guardQuery.toLowerCase()))return "";
  const running=guardData.monitors.some(m=>m.monitoring&&m.threadId===s.id&&m.hostId===s.hostId);
  return `<div class="row item"><div><b>${esc(s.name)}</b><small>${esc(s.hostId==="local"?t("本机"):s.hostName)} · ${esc(s.cwd)} · ${esc(s.id)}</small></div>${running?t("监控中"):button("guard-start","开始监控",true,i)}</div>`;
 }).join("");
 return rows||t("暂无可显示的聊天");
}
let dragging=null;
function queuePanel(){
 const {mode,order,started}=guardData.queue, queued=mode==="queue";
 const rows=order.map(([h,id],i)=>{
  const s=guardData.threads.find(s=>s.hostId===h&&s.id===id);
  const m=guardData.monitors.find(m=>m.hostId===h&&m.threadId===id);
  const movable=!started||i>0;
  const hostName=h==="local"?t("本机"):s?.hostName||h;
  return `<div class="row item" data-movable="${movable}" data-position="${i}">
   <div><b>${movable?"⠿ ":""}${i+1}. ${esc(s?.name||id)}</b><small>${esc(hostName)}${s?.name?" · "+esc(id):""} · ${esc(guardPhase(m?.displayPhase))}${m?.reason?" · "+esc(m.reason):""}</small></div>
   <div class="action">${i>Number(started)?button("queue-up","↑",false,i):""}${movable&&i+1<order.length?button("queue-down","↓",false,i):""}
   ${!m?.processAlive?button("queue-remove","移出队列",false,i):""}</div></div>`;
 }).join("");
 return `<div class="row"><h2>${t("续跑模式")}</h2><div class="action">${button("queue-parallel","并行",!queued)}${button("queue-serial","队列",queued)}</div></div>
 ${queued?`<p>${t("拖动会话排序。启动队列后，上一个任务结束才会继续下一个。正在运行的任务不受影响。")}</p>${rows}
 ${order.length&&!started?button("queue-start","启动队列",true):""}`:""}`;
}
async function changeQueue(action,index,target){
 guardData.queue=await call("guard-queue",{action,index,target,previous:guardData.queue,confirmed:true});
 $("#guard-queue").innerHTML=queuePanel();
}
function endDrag(commit){
 const d=dragging; dragging=null;
 if(!d)return;
 d.ghost?.remove();
 d.row.style.opacity="";
 document.querySelectorAll("#guard-queue .drop-target").forEach(el=>el.classList.remove("drop-target"));
 if(commit&&d.active&&d.to!==null&&d.to!==d.from)run(()=>changeQueue("move",d.from,d.to));
}
document.addEventListener("pointerdown",e=>{
 if(e.button!==0||page!=="guard"||busy||dragging)return;
 const row=e.target.closest("#guard-queue [data-position]");
 if(!row||row.dataset.movable!=="true"||e.target.closest(".action"))return;
 if(e.isTrusted)row.setPointerCapture(e.pointerId);
 dragging={pointerId:e.pointerId,from:Number(row.dataset.position),to:null,row,active:false,x:e.clientX,y:e.clientY,ghost:null,dx:0,dy:0};
});
window.addEventListener("pointermove",e=>{
 const d=dragging; if(!d||e.pointerId!==d.pointerId)return;
 if(!d.active){
  if(Math.hypot(e.clientX-d.x,e.clientY-d.y)<6)return;
  const r=d.row.getBoundingClientRect();
  d.dx=e.clientX-r.left; d.dy=e.clientY-r.top;
  d.ghost=d.row.cloneNode(true);
  d.ghost.querySelector(".action")?.remove();
  d.ghost.style.cssText=`position:fixed;z-index:99;pointer-events:none;opacity:.92;width:${r.width}px;margin:0;box-shadow:0 8px 24px rgba(0,0,0,.25)`;
  document.body.append(d.ghost);
  d.row.style.opacity=".35";
  d.active=true;
 }
 d.ghost.style.left=(e.clientX-d.dx)+"px";
 d.ghost.style.top=(e.clientY-d.dy)+"px";
 const target=document.elementFromPoint(e.clientX,e.clientY)?.closest("#guard-queue [data-position]");
 let to=target?Number(target.dataset.position):null;
 if(to===0&&guardData.queue.started&&d.from!==0)to=null;
 if(to!==d.to){
  document.querySelectorAll("#guard-queue .drop-target").forEach(el=>el.classList.remove("drop-target"));
  if(to!==null)document.querySelector(`#guard-queue [data-position="${to}"]`)?.classList.add("drop-target");
  d.to=to;
 }
});
window.addEventListener("pointerup",e=>{if(e.pointerId===dragging?.pointerId)endDrag(true)});
window.addEventListener("pointercancel",e=>{if(e.pointerId===dragging?.pointerId)endDrag(false)});
window.addEventListener("blur",()=>endDrag(false));
function guard(){
 if(!guardData)return "";
 const g=guardData.settings;
 const field=(k,title)=>`<label>${t(title)}<input type="number" name="${k}" required min="0" step="any" value="${g[k]}"></label>`;
 return `<div class="duo">${guardData.hosts.filter(h=>!host||h.id===host).map(h=>`<article><h2>${esc(h.id==="local"?t("本机"):h.name)}</h2>
 <small>${esc(h.reason||h.quotaReason||t(h.connected?"已连接":"未连接"))}</small>
 ${h.windows.map(w=>`<p>${w.windowDurationMins/60} h · ${t("剩余")} ${esc(w.remaining)}% · ${when(w.resetsAt)}</p>`).join("")}
 ${(h.forecast?.slots||[]).map(s=>`<small>${esc(t(s.label))} · ${when(s.start)}</small>`).join("")}</article>`).join("")}</div>
 ${guardData.warnings.map(w=>`<p class="warn">${esc(w)}</p>`).join("")}
 <article id="guard-queue">${queuePanel()}</article>
 ${guardData.monitors.map((m,i)=>host&&m.hostId!==host?"":`<article class="row"><div><b>${esc(m.hostId==="local"?t("本机"):m.hostId)} · ${esc(guardPhase(m.displayPhase))}</b><p>${esc(m.threadId)} · ${esc(m.reason)}</p></div>${m.monitoring?button("guard-stop","停止监控",false,i):""}</article>`).join("")}
 <article><form id="guard-settings"><div class="trio">${field("threshold","停止阈值（%）")}${field("resumeRemaining","恢复阈值（%）")}${field("interval","检查间隔（秒）")}</div>
 <label>${t("额度用尽后继续任务时使用的提示词")}<textarea name="continuation" required>${esc(g.continuation)}</textarea></label>${submit("保存设置")}</form></article>
 <p>${t("关闭窗口后仍会在后台监控。停止监控不会中断当前任务。周额度仅供参考。")}</p>
 <div class="duo">${select("host","主机",[["",t("所有主机")],...guardData.hosts.map(h=>[h.id,h.id==="local"?t("本机"):h.name])],host)}
 <label>${t("会话")}<input id="guard-query" value="${esc(guardQuery)}" placeholder="${t("搜索标题、目录、ID")}"></label></div>
 <article id="guard-list">${guardList()}</article>`;
}
function number(n){return prefs.numbers==="compact"&&Number.isFinite(n)?Intl.NumberFormat("en",{notation:"compact"}).format(n):esc(n)}
const dark=matchMedia("(prefers-color-scheme:dark)");
function appearance(){document.documentElement.dataset.theme=prefs.theme==="system"?(dark.matches?"dark":"light"):prefs.theme}
dark.addEventListener("change",appearance);
function render(){
 window.updateTray?.("__WINDOW_KEY__",[
  {label:t("打开 Codex Auto Resume"),op:"show"},
  {label:t("自动续跑"),op:"guard"},{label:t("外观"),op:"settings"},{label:t("退出 Codex Auto Resume"),op:"exit"}]);
 appearance(); document.documentElement.lang=prefs.lang;
 $("nav").innerHTML=Object.entries(pages).map(([id,[k,d]])=>`<button data-op="${id}" title="${t(k)}" class="${id===page?"active":""}"><svg viewBox="0 0 24 24"><path d="${d}"/></svg>${t(k)}</button>`).join("");
 $("footer").innerHTML=`<small>v${esc(version)}</small>`;
 $("header").innerHTML=`<h1>${t(pages[page][0])}</h1>${button("reload","刷新")}`;
 $("section").innerHTML=({home,guard,settings:preferences,sessions:()=>`<label>${t("会话")}<input id="query" placeholder="${t("搜索标题、目录、ID")}" value="${esc(query)}"></label><article id="results">${sessions()}</article>`})[page]();
}
function dialog(op,i,title,body,key){
 if($("dialog").open)$("dialog").close();
 const f=$("dialog form");
 f.dataset.op=op; f.dataset.i=i;
 f.innerHTML=`<h2>${esc(title)}</h2>${body}<div class="action">${op==="close"?"":button("cancel","取消")}${submit(key)}</div>`;
 $("dialog").showModal();
}
async function reload(){
 if(page==="guard")guardData=await call("guard");
 else threads=(await call("sessions")).threads;
 render();
}
async function run(fn){
 if(busy)return;
 busy=true;notice(t("处理中…"));document.querySelector("main").setAttribute("aria-busy","true");
 try{notice(await fn()||"")}catch(e){notice(e.message,true)}
 finally{busy=false;$("main").removeAttribute("aria-busy")}
}
window.trayAction=op=>{
 if(!$("dialog").open&&!busy)$(`nav [data-op="${op}"]`)?.click();
};
document.addEventListener("input",e=>{
 if(e.target.id==="query"){query=e.target.value;$("#results").innerHTML=sessions()}
 if(e.target.id==="guard-query"){guardQuery=e.target.value;$("#guard-list").innerHTML=guardList()}
 if(e.target.name==="host"){host=e.target.value;
  const form=$("#guard-settings"),values=new FormData(form);
  render();
  if(form.dataset.dirty){for(const [k,v] of values)$("#guard-settings").elements[k].value=v;$("#guard-settings").dataset.dirty="1"}}
});
document.addEventListener("click",e=>{
 const btn=e.target.closest("[data-op]:is(button)"); if(!btn)return;
 const {op,i}=btn.dataset;
 if(op==="copy"){
  const input=document.createElement("input");input.value=i;$("dialog").append(input);input.select();
  try{if(document.execCommand("copy"))btn.textContent=t("操作完成")}finally{input.remove()}
  return
 }
 if(op==="cancel")return $("dialog").close();
 run(async()=>{
  if(op.startsWith("queue-")){
   const action=op==="queue-serial"?"queue":op.slice(6);
   if(action===guardData.queue.mode)return;
   if(action==="up"||action==="down")return changeQueue("move",+i,+i+(action==="up"?-1:1));
   return changeQueue(action,+i)
  }
  if(op==="guard-start"||op==="guard-stop"){
   const s=(op==="guard-start"?guardData.threads:guardData.monitors)[i];
   const info=op==="guard-start"?await call("guard-check",{host:s.hostId,thread:s.id}):null;
   const manual=info?.interruptedIdentity;
   const chat=op==="guard-start"?s:guardData.threads.find(row=>row.hostId===s.hostId&&row.id===s.threadId);
   const id=s.id||s.threadId;
   dialog(op,i,btn.textContent,`${manual?`<input type="hidden" name="manual" value="${esc(manual)}"><p class="warn">${t("是否在额度充足时自动继续这项已中断的任务？")}</p>`:""}
   <p>${esc(s.hostId==="local"?t("本机"):chat?.hostName||s.hostId)} · ${esc(chat?.name||id)}</p>${chat?.name?`<small>${esc(id)}</small>`:""}
   <p>${t("关闭窗口后仍会在后台监控。停止监控不会中断当前任务。周额度仅供参考。")}</p>`,btn.textContent);return
  }
  if(Object.hasOwn(pages,op)){if(op==="guard")guardData=await call("guard");page=op;render();$("main").scrollTop=0;return}
  if(op==="reload")return reload();
  if(op==="inspect"){
   const s=threads.find(s=>s.id===i);
   let m;
   try{const r=await call("inspect",{thread:i});m=r.metrics||{reason:r.reason}}catch(e){m={reason:e.message}}
   const totals=m.totals||{};
   const fields=[["输入",totals.input_tokens],["输出",totals.output_tokens],["推理",totals.reasoning_output_tokens],["请求",totals.requests],["加密推理项",m.reasoning_encrypted_items],["推理项总数",m.reasoning_items],["压缩检查点",m.compactions?.length],["累计缓存命中率",totals.cache_ratio!=null?totals.cache_ratio+"%":null]];
   dialog("close",i,s.title||i,`<p>${esc(s.cwd)}<br>${esc(s.model)} · ${esc(s.reasoning_effort)}<br>${esc(i)}</p>
    <b>${t("累计 Token")} · ${number(s.tokens_used)}</b><small>${esc(m.reason||m.size_human)} · ${t("缓存 Token")} ${number(m.totals?.cached_input_tokens)}</small>
    <div class="action">${button("copy","复制 ID",false,esc(i))}${button("inspect","重新分析",false,esc(i))}
    </div>
    <div class="duo">${fields.map(([k,v])=>`<small>${t(k)} · ${number(v)}</small>`).join("")}</div>
    ${(m.turns||[]).map((r,n)=>`<details><summary>#${n+1} · ${t("请求")} ${number(r.requests)} · ${t("命中")} ${number(r.total_cache_ratio)}%</summary>
    <small>${t("首轮输入 Token")} ${number(r.first_input_tokens)} · ${t("首轮缓存命中率")} ${number(r.first_cache_ratio)}% · ${t("末轮缓存命中率")} ${number(r.last_cache_ratio)}%</small></details>`).join("")}`,"关闭");return
  }
 });
});
document.addEventListener("submit",e=>{
 e.preventDefault();
 const f=e.target, d=new FormData(f), i=f.dataset.i,op=f.id||f.dataset.op;
 run(async()=>{
  if(op==="guard-settings"){
   guardData.settings=await call(op,{settings:{threshold:Number(d.get("threshold")),resumeRemaining:Number(d.get("resumeRemaining")),interval:Number(d.get("interval")),continuation:d.get("continuation")}});
   render();return t("已保存")
  }
  if(op==="guard-start"||op==="guard-stop"){
   const s=(op==="guard-start"?guardData.threads:guardData.monitors)[i];
   $("dialog").close();await call(op,{host:s.hostId,thread:s.threadId||s.id,interruptedIdentity:d.get("manual"),confirmed:true});
   guardData=await call("guard");render();return t("操作完成")
  }
  if(op==="prefs"){prefs=await call("prefs",Object.fromEntries(d));render();return}
  $("dialog").close();
 });
});
setInterval(async()=>{
 if(busy||$("dialog").open||page!=="guard"||$("form:focus-within")||$("#guard-query:focus"))return;
 try{
  const data=await call("guard-progress");
  if(dragging===null&&page==="guard"&&!busy&&!$("dialog").open&&!$("form:focus-within")&&!$("#guard-query:focus")&&!$("#guard-settings").dataset.dirty&&(JSON.stringify(guardData.monitors)!==JSON.stringify(data.monitors)||JSON.stringify(guardData.queue)!==JSON.stringify(data.queue))){
   Object.assign(guardData,data);
   render()
  }
 }catch(e){notice(e.message,true)}
},5000);
document.addEventListener("input",e=>{if(e.target.form?.id==="guard-settings")e.target.form.dataset.dirty="1"});
run(async()=>{
 const boot=await call("boot");dict=boot.dict;version=boot.version;
 Object.assign(prefs,boot.prefs);render();await reload();
});
