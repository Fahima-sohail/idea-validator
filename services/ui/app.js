let api = "";
let token = localStorage.getItem("idea-validator-token") || "";
let activeRun = null;
let lastIdea = null;
let lastProfile = null;

const $ = (id) => document.getElementById(id);
const message = (text, error = false) => { $("message").textContent = text || ""; $("message").className = error ? "error" : ""; };
const profileFromForm = () => {
  const f = new FormData($("profile"));
  return {user_id:"", skills:String(f.get("skills")||"").split(",").map(x=>x.trim()).filter(Boolean), hours_per_week:Number(f.get("hours_per_week")), weeks_available:Number(f.get("weeks_available")), team_size:Number(f.get("team_size")), compute:f.get("compute"), goal:f.get("goal"), interests:String(f.get("interests")||"").split(",").map(x=>x.trim()).filter(Boolean)};
};
async function call(path, options={}) {
  const headers = {"Content-Type":"application/json", ...(options.headers||{})};
  if (token) headers.Authorization = `Bearer ${token}`;
  const r = await fetch(`${api}${path}`, {...options, headers});
  const text = await r.text();
  let data; try { data = text ? JSON.parse(text) : {}; } catch { data = text; }
  if (!r.ok) throw new Error(typeof data === "string" ? data : JSON.stringify(data));
  return data;
}
function formObject(form) { return Object.fromEntries(new FormData(form).entries()); }
function setToken(data) { token=data.access_token; localStorage.setItem("idea-validator-token",token); message("Signed in."); }
function drawCard(title, data) { const el=document.createElement("article");el.className="card";const h=document.createElement("h3");h.textContent=title;const pre=document.createElement("pre");pre.textContent=JSON.stringify(data,null,2);el.append(h,pre);return el; }
function renderVerdict(data) {
  const host=$("verdict");host.replaceChildren(drawCard("Verdict card", data));
  const card=data.verdict_card || data.result || data;
  if (card.verdict === "INSUFFICIENT_EVIDENCE") { $("insufficient").hidden=false; $("missing").textContent=card.missing || card.reason || "The response did not identify the missing evidence."; }
  else $("insufficient").hidden=true;
  const proposed=card.what_would_make_go||[];
  $("whatif-apply").hidden=!proposed.length;
}
async function followRun(runId) {
  activeRun=runId;$("agent-status").textContent=`Run ${runId}: connected to progress stream`;
  try {
    const response=await fetch(`${api}/runs/${encodeURIComponent(runId)}/events`,{headers:{Authorization:`Bearer ${token}`}});
    if(!response.ok||!response.body) throw new Error(`SSE returned HTTP ${response.status}`);
    const reader=response.body.getReader(), decoder=new TextDecoder();let buffer="", eventType="message";
    while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let split;
      while((split=buffer.indexOf("\n\n"))>=0){const frame=buffer.slice(0,split);buffer=buffer.slice(split+2);const data=frame.split("\n").filter(x=>x.startsWith("data:")).map(x=>x.slice(5).trim()).join("\n");eventType=frame.split("\n").find(x=>x.startsWith("event:"))?.slice(6).trim()||"message";if(!data)continue;
        try{const payload=JSON.parse(data);if(eventType==="status"){$("agent-status").textContent=`Run ${runId}: ${payload.status}`;if(payload.verdict_card)renderVerdict(payload);return;}$("live").prepend(drawCard("Agent / tool event",payload));}catch{}
      }
    }
  } catch(err) { try{const x=await call(`/runs/${encodeURIComponent(runId)}`);$("agent-status").textContent=`Run ${runId}: ${x.status||err.message}`;}catch(fallback){$("agent-status").textContent=`Run ${runId}: ${fallback.message}`;} }
}
for (const id of ["register","login"]) $(id).addEventListener("submit",async e=>{e.preventDefault();try{setToken(await call(`/auth/${id}`,{method:"POST",body:JSON.stringify(formObject(e.target))}));}catch(err){message(err.message,true);}});
$("logout").onclick=()=>{token="";localStorage.removeItem("idea-validator-token");message("Logged out.");};
$("profile").addEventListener("submit",async e=>{e.preventDefault();try{lastProfile=profileFromForm();const p=await call("/profile",{method:"PUT",body:JSON.stringify(lastProfile)});message("Profile saved.");}catch(err){message(err.message,true);}});
$("discover").addEventListener("submit",async e=>{e.preventDefault();try{const wish=new FormData(e.target).get("niche_wish");const p=lastProfile||await call("/profile");const result=await call("/discover",{method:"POST",body:JSON.stringify({profile:p,niche_wish:wish,run_id:null})});activeRun=result.run_id;$("discover-results").replaceChildren(...(result.survivors||[]).map(x=>drawCard(`${x.name} — ${x.verdict||"awaiting validation"}`,x)));followRun(result.run_id);}catch(err){message(err.message,true);}});
$("validate").addEventListener("submit",async e=>{e.preventDefault();try{const f=formObject(e.target);lastIdea={id:`idea-${Date.now()}`,name:f.name,summary:f.summary,problem:f.problem,customer:f.customer,niche_tags:String(f.niche_tags||"").split(",").map(x=>x.trim()).filter(Boolean),stage:"unknown",text:[f.summary,f.problem].filter(Boolean).join("\n")};lastProfile=lastProfile||await call("/profile");const result=await call("/validate",{method:"POST",body:JSON.stringify({idea:lastIdea,profile:lastProfile})});renderVerdict(result);followRun(result.run_id);}catch(err){message(err.message,true);}});
$("whatif-apply").onclick=async()=>{try{const change=$("verdict").textContent.match(/"change":\s*"([^"]+)/)?.[1]||"Apply proposed change";const result=await call(`/ideas/${encodeURIComponent(lastIdea.id)}/whatif`,{method:"POST",body:JSON.stringify({change,idea:lastIdea,profile:lastProfile,previous_run_id:activeRun,changed_fields:["idea"]})});renderVerdict(result);}catch(err){message(err.message,true);}};
$("challenge").onclick=async()=>{try{const data=await call(`/ideas/${encodeURIComponent(lastIdea?.id||"current")}/challenge`,{method:"POST",body:JSON.stringify({claim:$("claim").value,evidence_ids:[$("evidence-id").value],quote:$("quote").value})});$("challenge-result").replaceChildren(drawCard("Claim check",data));}catch(err){message(err.message,true);}};
$("history").onclick=async()=>{try{const data=await call("/ideas");$("history-results").replaceChildren(...data.map(x=>drawCard(`Run ${x.run_id}`,x)));}catch(err){message(err.message,true);}};
$("compare").onclick=async()=>{try{const a=$("compare-a").value,b=$("compare-b").value;const data=await call(`/compare?left=${encodeURIComponent(a)}&right=${encodeURIComponent(b)}`);$("compare-result").replaceChildren(drawCard("Dimension comparison",data));}catch(err){message(err.message,true);}};
fetch("/runtime-config.json").then(r=>r.json()).then(c=>{api=c.apiBaseUrl||"";$("notice").textContent=`API: ${api||"same origin"}${token?" · session active":" · sign in to save profile or run workflows"}`;}).catch(e=>{$("notice").textContent=`Runtime API configuration unavailable: ${e.message}`;});
