"use strict";
const $=id=>document.getElementById(id);
let token="",offset=0,total=0,selected=new Set(),connected=false,busy=false,connecting=false,prepared=false;
const pageSize=15;
const el=(tag,text,cls)=>{const x=document.createElement(tag);if(text!==undefined)x.textContent=text;if(cls)x.className=cls;return x};
function notice(s,bad=false){$("notice").textContent=s;$("notice").classList.toggle("error",bad)}
async function api(path,body,raw=false){
 const res=await fetch("/api/"+path,{method:body===undefined?"GET":"POST",headers:{"Authorization":"Bearer "+token,...(body===undefined?{}:{"Content-Type":"application/json"})},...(body===undefined?{}:{body:JSON.stringify(body)})});
 if(!res.ok){let msg="Request failed ("+res.status+")";try{msg=(await res.json()).error.message}catch{}if(res.status===401)disconnect();const err=Error(msg);err.status=res.status;throw err}
 return raw?res:res.json();
}
const safe=fn=>async e=>{e?.preventDefault();try{await fn(e)}catch(err){notice(err.message,true)}};
function readable(x){return x.replaceAll("_"," ")}
function bars(id,counts){const box=$(id);box.replaceChildren();const entries=Object.entries(counts);if(!entries.length){box.textContent="No indexed tasks.";return}const max=Math.max(...entries.map(x=>x[1]));for(const [key,n] of entries){const r=el("div",undefined,"barrow");r.append(el("span",readable(key)));const track=el("div",undefined,"bartrack");const fill=el("span");fill.style.width=(100*n/max)+"%";track.append(fill);r.append(track,el("b",n));box.append(r)}}
function metric(box,name,value){const r=el("div",undefined,"mini");r.append(el("span",name),el("strong",String(value)));box.append(r)}
async function overview(){const r=await api("overview");$("total").textContent=r.tasks;$("families").textContent=r.families;$("domainsCount").textContent=Object.keys(r.domains).length;$("rejectedCount").textContent=r.rejected_bundles??0;const q=await api("quarantine");$("quarantineList").textContent=q.total?JSON.stringify(q,null,2):"No rejected bundles.";bars("domains",r.domains);bars("difficulty",r.difficulty);let old=$("domainFilter").value;$("domainFilter").replaceChildren(new Option("All domains",""));Object.keys(r.domains).sort().forEach(d=>$("domainFilter").add(new Option(readable(d),d)));$("domainFilter").value=old}
function selection(){
 $("selected").textContent=selected.size+" selected (max 30)";
 for(const id of ["export","benchmark","publishButton"])$(id).disabled=!connected||busy||!selected.size;
 for(const id of ["generateButton","operateButton"])$(id).disabled=!connected||busy;
 $("trainButton").disabled=!connected||busy||!prepared;
 $("refresh").disabled=!connected;$("refreshJobs").disabled=!connected;$("domainFilter").disabled=!connected;
 $("connect").disabled=busy||connecting;
 if(!connected){$("prev").disabled=true;$("next").disabled=true}
}
function disconnect(){
 connected=false;token="";prepared=false;selected.clear();offset=0;total=0;
 $("connection").textContent="Disconnected";$("taskRows").replaceChildren();$("jobRows").replaceChildren();
 $("taskDetail").textContent="Choose a task.";$("jobDetail").textContent="Choose a job.";$("taskId").value="";
 for(const id of ["total","families","domainsCount","rejectedCount"])$(id).textContent="—";
 for(const id of ["domains","difficulty","curriculum","generalization","ablation","quality","performance","failures","quarantineList","versionList"])$(id).textContent="Connect to load data.";
 $("pageInfo").textContent="No data loaded";selection();
}
async function tasks(){const d=$("domainFilter").value;const r=await api("tasks?offset="+offset+"&limit="+pageSize+(d?"&domain="+encodeURIComponent(d):""));total=r.total;if(total&&offset>=total){offset=Math.floor((total-1)/pageSize)*pageSize;return tasks()}$("pageInfo").textContent=total?offset+1+"–"+Math.min(offset+pageSize,total)+" of "+total:"No matching tasks";$("prev").disabled=offset===0;$("next").disabled=offset+pageSize>=total;const body=$("taskRows");body.replaceChildren();for(const t of r.items){const row=el("tr"),cb=el("input");cb.type="checkbox";cb.setAttribute("aria-label","Select "+t.task_id);cb.checked=selected.has(t.task_id);cb.addEventListener("change",()=>{if(cb.checked&&selected.size>=30){cb.checked=false;notice("Select at most 30 tasks.",true);return}cb.checked?selected.add(t.task_id):selected.delete(t.task_id);selection()});const first=el("td");first.append(cb);const name=el("td");name.append(el("strong",t.family),el("small",t.task_id));const action=el("td"),btn=el("button","Inspect","secondary");btn.addEventListener("click",safe(async()=>{const data=await api("tasks/"+t.task_id);$("taskDetail").textContent=JSON.stringify(data,null,2);$("detail").open=true;$("taskId").value=t.task_id}));action.append(btn);row.append(first,name,el("td",readable(t.domain)),el("td",t.difficulty),el("td",readable(t.output)),action);body.append(row)}if(!r.items.length){const row=el("tr"),c=el("td","No tasks in this selection.");c.colSpan=6;row.append(c);body.append(row)}selection()}
function chart(box,curves){if(!curves?.length)return;const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg");svg.setAttribute("viewBox","0 0 360 140");svg.setAttribute("class","chart");svg.setAttribute("aria-label","Validation cross entropy by epoch");const values=curves.flatMap(c=>c.history.map(x=>x.validation.cross_entropy)),max=Math.max(.01,...values),colors=["#2469b0","#18877b","#a96f29"];function node(name,attrs){const x=document.createElementNS(ns,name);for(const [k,v] of Object.entries(attrs))x.setAttribute(k,v);return x}svg.append(node("path",{d:"M 32 12 V 110 H 348",class:"axis"}));for(let i=0;i<3;i++){let y=12+i*49;let t=node("text",{x:2,y:y+4});t.textContent=(max*(1-i/2)).toFixed(2);svg.append(t)}curves.forEach((c,i)=>{const points=c.history.map((x,j)=>[32+316*j/Math.max(1,c.history.length-1),110-98*x.validation.cross_entropy/max]);svg.append(node("path",{d:points.map((p,j)=>(j?"L":"M")+p.join(" ")).join(" "),stroke:colors[i%3]}))});box.append(svg);const legend=el("div",undefined,"legend");curves.forEach((c,i)=>{const a=el("span",readable(c.schedule));a.style.setProperty("--legend",colors[i%3]);legend.append(a)});box.append(legend,el("p","Validation cross-entropy across epochs (one seed).","small"))}
async function report(name,id,fn){const box=$(id);try{const r=await api("reports/"+name);box.replaceChildren();fn(box,r)}catch(e){box.textContent=e.status===404?"No report available in this workspace.":e.message}}
async function reports(){await Promise.all([
 report("curriculum","curriculum",(b,r)=>{for(const [name,v] of Object.entries(r.summary))metric(b,readable(name),(v.mean_heldout_accuracy*100).toFixed(1)+"%");chart(b,r.curves);b.append(el("p","Instruction-routing proxy; not LLM task success.","small"))}),
 report("generalization","generalization",(b,r)=>{for(const [g,v] of Object.entries(r.groups)){const a=Object.values(v.agents);metric(b,readable(g),a.map(x=>x.fully_correct+"/"+x.attempted).join(" · "))}b.append(el("p","Public rules · SQL preview · DevOps rules. Fixed policy controls.","small"))}),
 report("ablation","ablation",(b,r)=>{metric(b,"Corrupt tasks admitted without gate",r.validation_gate.without_gate_bad_admitted);metric(b,"Corrupt tasks admitted with gate",r.validation_gate.with_gate_bad_admitted);metric(b,"Memorization passes with public-only checks",r.hidden_cases.public_only_wrong_pass);metric(b,"Memorization passes with full checks",r.hidden_cases.full_wrong_pass);metric(b,"Novel mutated tasks",r.mutation.with_mutation_new_exact_content)}),
 report("release-summary","quality",(b,r)=>{for(const [k,v] of Object.entries(r.dashboard_quality||{}))metric(b,readable(k),v)}),
 report("release-summary","failures",(b,r)=>{for(const [k,v] of Object.entries(r.dashboard_failures||{}))metric(b,readable(k),v);b.append(el("p","Observed release control failures; not model red-teaming.","small"))}),
 report("performance","performance",(b,r)=>{for(const [k,v] of Object.entries(r.dashboard||{}))metric(b,readable(k),v);b.append(el("p","No live model calls or provider cost estimates.","small"))})
 ])}
async function versions(){const v=await api("datasets");$("versionList").textContent=v.versions.length?"Active "+v.active_version+" · Versions "+v.versions.join(", ")+" · "+v.object_count+" objects":"No published local dataset versions."}
async function jobs(){const r=await api("jobs");const body=$("jobRows");body.replaceChildren();for(const j of r.items){const tr=el("tr"),s=el("td");s.append(el("span",j.status,"tag "+j.status));const last=el("td"),btn=el("button","View","secondary");btn.addEventListener("click",safe(async()=>{$("jobDetail").textContent=JSON.stringify(await api("jobs/"+j.id),null,2)}));last.append(btn);tr.append(el("td",j.action),s,el("td",j.id),last);body.append(tr)}if(!r.items.length){const tr=el("tr"),td=el("td","No queued or completed jobs.");td.colSpan=4;tr.append(td);body.append(tr)}return r.items}
async function queue(path,body){
 if(!connected||busy)throw Error("Connect first and wait for the active job.");
 busy=true;selection();
 try{
  const r=await api(path,body);notice("Job queued: "+r.job_id);await jobs();
  for(let i=0;i<120;i++){
   await new Promise(resolve=>setTimeout(resolve,i<10?1000:2000));
   const j=await api("jobs/"+r.job_id);
   if(j.status==="completed"||j.status==="failed"){
    $("jobDetail").textContent=JSON.stringify(j,null,2);
    notice(j.status==="completed"?"Job completed.":(j.error||"Job failed."),j.status==="failed");
    await Promise.all([jobs(),overview(),versions()]);await tasks();return;
   }
  }
  notice("Job is still running. Inspect it in Job history.");
 }finally{busy=false;selection()}
}
$("connect").addEventListener("click",safe(async()=>{
 if(connecting||busy)return;
 const entered=$("token").value.trim();disconnect();token=entered;connecting=true;selection();
 try{
  const r=await api("readiness");connected=true;prepared=Boolean(r.prepared_ready??r.prepared_configured);
  $("connection").textContent="Connected · local only";$("token").value="";
  const c=await api("catalog");$("family").replaceChildren(...c.families.map(f=>new Option(f,f)));
  notice("Connected. Task and report views use actual backend data.");
  await Promise.all([overview().then(tasks),reports(),jobs(),versions()]);
 }catch(err){disconnect();throw err}
 finally{connecting=false;selection()}
}));
$("refresh").addEventListener("click",safe(async()=>{await overview();await tasks();await reports();await jobs();await versions()}));
$("prev").addEventListener("click",safe(async()=>{offset=Math.max(0,offset-pageSize);await tasks()}));$("next").addEventListener("click",safe(async()=>{offset+=pageSize;await tasks()}));$("domainFilter").addEventListener("change",safe(async()=>{offset=0;await tasks()}));
$("generate").addEventListener("submit",safe(()=>queue("tasks/generate",{family:$("family").value,seed:Number($("seed").value)})));
$("operate").addEventListener("submit",safe(()=>{const a=$("action").value,t={task_id:$("taskId").value.trim()};return queue(a==="evaluate"?"evaluate":a==="validate"?"tasks/validate":"tasks/mutate",(a==="evaluate"||a==="validate")?t:{...t,operator:a,seed:Number($("seed").value)})}));
$("benchmark").addEventListener("click",safe(()=>queue("benchmarks",{task_ids:[...selected]})));
$("train").addEventListener("submit",safe(()=>queue("training/curriculum",{epochs:Number($("epochs").value)})));
$("publish").addEventListener("submit",safe(()=>queue("datasets/publish",{task_ids:[...selected],version:$("version").value})));
$("refreshJobs").addEventListener("click",safe(jobs));
$("export").addEventListener("click",safe(async()=>{const r=await api("export",{task_ids:[...selected],format:$("format").value},true),blob=await r.blob(),url=URL.createObjectURL(blob),a=el("a");a.href=url;a.download=r.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1]||"synthforge-public.jsonl";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);notice("Public-only export downloaded.")}));selection();
