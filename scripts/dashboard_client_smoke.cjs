// Node-only DOM adapter smoke, not a real browser or visual rendering.
const fs=require("fs"),vm=require("vm"),assert=require("assert");
const token=process.env.SYNTHFORGE_API_TOKEN,base=process.env.SYNTHFORGE_URL||"http://127.0.0.1:8765";
const html=fs.readFileSync("src/synthforge/web/index.html","utf8");
class Node {
 constructor(tag="div",value=""){this.tagName=tag;this._text=String(value);this.children=[];this.listeners={};this.value="";this.checked=false;this.disabled=false;this.classList={toggle(){}};this.style={setProperty(){}}}
 set textContent(v){this._text=String(v);this.children=[]}
 get textContent(){return this._text+this.children.map(c=>c.textContent).join("")}
 append(...children){this.children.push(...children)}
 replaceChildren(...children){this.children=[];this._text="";this.append(...children)}
 add(child){this.children.push(child)}
 setAttribute(k,v){this[k]=v}
 addEventListener(k,fn){this.listeners[k]=fn}
 click(){this.clicked=true}
 async dispatch(k){if(this.listeners[k])await this.listeners[k]({preventDefault(){}})}
}
const nodes={};for(const m of html.matchAll(/id="([^"]+)"/g))nodes[m[1]]=new Node();
const document={getElementById:id=>{assert(nodes[id],id);return nodes[id]},createElement:t=>new Node(t),createElementNS:(ns,t)=>new Node(t)};
class Option extends Node{constructor(label,value){super("option",label);this.value=value}}
const environment={document,Option,fetch:(url,options)=>fetch(base+url,options),URL,console,setTimeout,clearTimeout};
vm.runInNewContext(fs.readFileSync("src/synthforge/web/dashboard.js","utf8"),environment);
(async()=>{
 nodes.token.value=token;await nodes.connect.dispatch("click");
 assert(nodes.connection.textContent.startsWith("Connected"),nodes.notice.textContent);
 assert(Number(nodes.total.textContent)>0);assert(nodes.taskRows.children.length>0);
 assert(nodes.curriculum.textContent.includes("random"));assert(nodes.generalization.textContent.includes("unseen family"));
 const first=nodes.taskRows.children[0],inspect=first.children[5].children[0];await inspect.dispatch("click");
 assert(JSON.parse(nodes.taskDetail.textContent).task_id);assert(nodes.taskId.value);
 const cb=first.children[0].children[0];cb.checked=true;await cb.dispatch("change");
 assert(nodes.selected.textContent.startsWith("1 selected"));
 nodes.format.value="jsonl";await nodes.export.dispatch("click");assert(nodes.notice.textContent.includes("downloaded"),nodes.notice.textContent);
 nodes.family.value="document.invoice_extract";nodes.seed.value="94295";await nodes.generate.dispatch("submit");
 assert(nodes.notice.textContent==="Job completed.",nodes.notice.textContent);
 const result={kind:"node_dom_adapter_real_http",connection:true,loaded_real_tasks:true,loaded_real_reports:true,public_inspect:true,selection:true,export_fetch:true,generation_job:true,visual_browser:false};
 console.log(JSON.stringify(result,null,2));
})().catch(err=>{console.error(err);process.exitCode=1});
