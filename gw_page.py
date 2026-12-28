"""Self-contained Studio client, no third-party assets."""
PAGE = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GrainWitness Studio</title>
<style nonce="__NONCE__">
*{box-sizing:border-box}body{margin:0;background:#f3f5f4;color:#172f32;font:15px/1.5 system-ui,sans-serif}
header{background:#102f32;color:white}nav,main{width:min(1190px,94%);margin:auto}
nav,.row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}nav{height:70px;font-size:19px;font-weight:650;letter-spacing:-.5px}
nav span{color:#9ed8ca;font-weight:400}small{font:600 12px system-ui;letter-spacing:1.2px;text-transform:uppercase}
nav small{margin-left:auto;color:#8ce7cd}main{padding:26px 0}h1,h2,h3,p{margin:0}
h1{letter-spacing:-1px;font-size:29px}h2{font-size:22px;letter-spacing:-.6px}h3{margin:15px 0 6px;font-size:15px}p{color:#53686c;margin:4px 0 14px}
.grid{display:grid;grid-template-columns:1fr 1.06fr;gap:20px;align-items:start}
section{background:white;border:1px solid #d9e2e0;border-radius:16px;padding:22px;min-width:0}
label,summary{font-size:14px;font-weight:650}summary,button,select{cursor:pointer}
textarea,input,select{display:block;width:100%;border:1px solid #cad6d4;border-radius:8px;padding:10px;background:#fafcfb;color:inherit;font:inherit;margin:5px 0 12px}
textarea{resize:vertical;font:14px/1.55 monospace;color:#164d55}details{margin-bottom:15px;color:#136759}
.row label{flex:1;min-width:82px}.trust{display:block;font-weight:450;margin:5px 0 14px}
input[type=checkbox]{display:inline;width:17px;height:17px;margin:0 6px 0 0;vertical-align:middle;accent-color:#096956}
button{background:#086753;color:white;border:0;font:600 15px system-ui;border-radius:9px;padding:13px 18px}
button:disabled{background:#dbe4e2;color:#526966;cursor:default}#run{width:100%}
#result{border-top:5px solid #507a83;overflow-wrap:anywhere}#result.fail{border-color:#ca5129}#result.pass{border-color:#09805c}#result.unknown{border-color:#b58511}#result.error{border-color:#ad3161}
.fail h2{color:#ac411b}.pass h2{color:#086753}.unknown h2{color:#83610c}.error h2{color:#ad3161}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}.scroll{overflow:auto;max-height:225px;border:1px solid #dee7e5;border-radius:9px}
table{border-collapse:collapse;width:100%;font:14px monospace}td,th{text-align:left;padding:9px 14px;white-space:pre;border-bottom:1px solid #e7eeec}
th{background:#edf4f2;font:600 13px system-ui}.pair td{font-size:21px;font-weight:bold}
.fail .pair>div:last-child td{background:#fff2eb;color:#a33512}
a{display:inline-block;border:1px solid #bfd4cf;color:#126657;text-decoration:none;border-radius:8px;padding:9px 13px;font-weight:600;margin:20px 8px 0 0}
a:hover{background:#edf4f2}#result small{color:#587074;display:block;margin-bottom:9px}
@media(max-width:800px){.grid{grid-template-columns:1fr}section{padding:16px}nav small{display:none}h1{font-size:25px}}
</style>
<header><nav><svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true"><path fill="#83e8c4" d="M1 2h13v13H1zm17 0h13v13H18zM1 19h13v12H1z"/><circle cx="24" cy="25" r="6" fill="#ffb27f"/></svg>GrainWitness <span>Studio</span><small>● Local session</small></nav></header>
<main><h1>Compare two SQL queries</h1><p>Find the smallest synthetic database that makes their answers disagree.</p>
<div class="grid"><section><form id="editor" autocomplete="off">
<label>Example<select id="sample"><option>Order revenue · duplicate shipments</option><option>Order revenue · equivalent rewrite</option><option>Order revenue · missing shipments</option></select></label>
<details><summary>Edit synthetic tables &amp; rules</summary><label>Contract JSON<textarea id="schema" rows="10" spellcheck="false"></textarea></label></details>
<label>Reference SQL<textarea id="reference" rows="2" spellcheck="false"></textarea></label>
<label>Candidate SQL<textarea id="candidate" rows="3" spellcheck="false"></textarea></label>
<div class="row"><label>Engine<select id="backend"><option value="sqlite">SQLite</option><option value="duckdb">DuckDB</option></select></label>
<label>Seed<input id="seed" type="number" value="17" min="0" max="2147483647" required></label>
<label>Row limit<input id="max_rows" type="number" value="4" min="0" max="8" required></label>
<label>Budget<input id="budget" type="number" value="10000" min="1" max="10000" required></label></div>
<label class="trust"><input required type="checkbox" id="trusted">I reviewed and trust all SQL, including rules. Synthetic data only. This is not a sandbox. Never host publicly.</label>
<button id="run" disabled>Run comparison →</button></form></section>
<section id="result" aria-live="polite" tabindex="-1"></section></div></main>
<script nonce="__NONCE__">
'use strict';
const $=id=>document.getElementById(id), result=$('result'), token=location.hash.slice(1);
history.replaceState(null,'','/');
const example={
  "tables": {
    "orders": {
      "columns": {"id": "INTEGER", "cents": "INTEGER"},
      "primary": "id",
      "domains": {"id": [1, 2], "cents": [1200, 3500]}
    },
    "shipments": {
      "columns": {"id": "INTEGER", "order_id": "INTEGER"},
      "primary": "id",
      "foreign": {"order_id": "orders"},
      "domains": {"id": [10, 11], "order_id": [1, 2]}
    }
  },
  "rules": {
    "positive_order_amounts": "SELECT NOT EXISTS (SELECT 1 FROM orders WHERE cents <= 0)",
    "at_least_one_order": "SELECT EXISTS (SELECT 1 FROM orders)"
  },
  "reference": "SELECT SUM(cents) FROM orders",
  "candidate": "SELECT SUM(cents) FROM orders LEFT JOIN shipments ON shipments.order_id = orders.id"
};
let revision=0, busy=false;
function add(tag,text,parent=result){
 const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;
}
function status(kind,title,detail){
 for(const link of result.querySelectorAll("a"))URL.revokeObjectURL(link.href);
 result.replaceChildren();result.className=kind;
 add('small','Search results');add('h2',title);add('p',detail);
}
function reset(){
 revision++;$('trusted').checked=false;$('run').disabled=true;
 status('','Ready to compare','Review the tables, rules and SQL. Each attempt tries one possible fixture. Invalid fixtures also consume budget.');
 add('h3','What to look for');add('p','Can a single order have two shipments? A join may count the same amount twice. Try the equivalent rewrite as a control.');
 if(!token)status('error','Session link required','Reopen the private URL printed in your terminal.');
}
function sample(){
 const n=$('sample').selectedIndex;
 $('schema').value=JSON.stringify({tables:example.tables,rules:example.rules},null,2);
 $('reference').value=example.reference;
 $('candidate').value=[example.candidate,'SELECT SUM(o.cents) FROM orders o',example.candidate.replace('LEFT JOIN','JOIN')][n];
 reset();
}
function table(parent,name,columns,rows){
 add('h3',name,parent);
 if(!rows.length){add('p','No rows',parent);return}
 const box=add('div','',parent);box.className='scroll';
 const t=add('table','',box), head=add('tr','',t);
 for(const col of columns)add('th',col,head);
 for(const row of rows){const tr=add('tr','',t);for(const v of row)add('td',v===null?'NULL':v,tr)}
}
function download(name,data){
 const a=add('a','↓ '+name);a.download=name;
 a.href=URL.createObjectURL(new Blob([data],{type:'text/plain'}));
}
function show({report:r,download:raw}){
 const e=r.evidence;
 const [title,detail]={
 fail:['Counterexample','Smallest disagreement within these domains.'],
 pass:['Bounded match','All valid fixtures matched within these bounds. This does not prove equivalence.'],
 unknown:['Unknown',r.reason==='inconclusive'?'Budget exhausted. Try a larger budget or smaller domain.':r.reason]
 }[r.outcome];
 status(r.outcome,title,detail);
 if(e)add('small',r.backend+'  ·  '+e.valid+' valid / '+e.attempted+' tried  ·  seed '+r.seed);
 if(r.outcome==='fail'){
 const pair=add('div','');pair.className='pair';
 ['expected','actual'].forEach((k,i)=>table(add('div','',pair),i?'Candidate':'Reference',Array.from({length:Number(e.widths[i])},(_,j)=>'Column '+(j+1)),e[k]));
 add('h3','Smallest fixture · '+e.rows+' rows');
 for(const [name,t] of Object.entries(e.case.tables))table(result,name,Object.keys(t.columns),e.fixture.filter(([n])=>n===name).map(([,row])=>row));
 }
 download('evidence.json',raw);if(e?.sql)download('repro.sql',e.sql);
}
$('sample').onchange=sample;
$('editor').oninput=ev=>{
 if(ev.target!==$('trusted'))reset();
 $('run').disabled=busy||!token||!$('trusted').checked;
};
$('editor').onsubmit=async ev=>{
 ev.preventDefault();if(busy||!token||!$('trusted').checked)return;
 busy=true;$('run').disabled=true;const current=revision;
 const data={trusted:true};
 for(const key of ['schema','reference','candidate','backend','budget','seed','max_rows'])
 data[key]=$(key).type==='number'?$(key).valueAsNumber:$(key).value;
 status('','Searching…','The worker has ten seconds.');
 try{
 const response=await fetch('/check',{method:'POST',headers:{'Content-Type':'application/json','X-Studio':token},body:JSON.stringify(data)});
 const body=await response.json();if(current!==revision)return;
 if(!response.ok)status('error','Input error',body.error);else show(body);
 }catch{if(current===revision)status('error','Connection error','Check the local process and reopen its private link.')}
 finally{busy=false;$('run').disabled=!$('trusted').checked;if(current===revision)result.focus()}
};
sample();
</script></html>"""
