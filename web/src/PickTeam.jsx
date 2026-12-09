import React,{useState} from 'react';
const ROLES=['GKP','DEF','MID','FWD'];
function initial(picks){
 const sorted=[...picks].sort((a,b)=>a.position-b.position);
 return {order:sorted.map(p=>p.element),captain:sorted.find(p=>p.is_captain)?.element??null,vice:sorted.find(p=>p.is_vice_captain)?.element??null};
}
function validate(order,byId,captain,vice){
 const xi=order.slice(0,11), count=role=>xi.filter(i=>byId[i]?.role===role).length;
 if(order.length!==15||new Set(order).size!==15||order.some(i=>!byId[i]||!ROLES.includes(byId[i].role)))return 'Squad data unavailable.';
 if(count('GKP')!==1||count('DEF')<3||count('MID')<2||count('FWD')<1)return 'Invalid formation.';
 if(byId[order[11]].role!=='GKP'||order.slice(12).some(i=>byId[i].role==='GKP'))return 'Keep the reserve goalkeeper in the goalkeeper bench slot.';
 if(captain===vice||!xi.includes(captain)||!xi.includes(vice))return 'Choose different starters for captain and vice-captain.';
 return '';
}
export default function PickTeam({data,accessKey,Player}){
 const [original]=useState(()=>initial(data.picks)),[draft,setDraft]=useState(()=>initial(data.picks));
 const [selected,setSelected]=useState(null),[result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const byId=Object.fromEntries(data.picks.map(p=>[p.element,p]));
 const {order,captain,vice}=draft,xi=order.slice(0,11),bench=order.slice(11);
 const problem=validate(order,byId,captain,vice);
 const dirty=JSON.stringify(original)!==JSON.stringify(draft);
 function change(next){setDraft(next);setResult(null);setError('');}
 function choose(id){
  if(busy)return;
  if(selected===null){setSelected(id);return;}
  if(selected===id){setSelected(null);return;}
  if((byId[selected].role==='GKP')!==(byId[id].role==='GKP')){setError('Goalkeepers can only swap with each other.');setSelected(null);return;}
  const next=[...order],a=next.indexOf(selected),b=next.indexOf(id);
  [next[a],next[b]]=[next[b],next[a]];
  const starters=next.slice(0,11);
  change({order:next,captain:starters.includes(captain)?captain:null,vice:starters.includes(vice)?vice:null});
  setSelected(null);
 }
 function changeCaptain(field,id){
  const n=id===''?null:Number(id),other=field==='captain'?'vice':'captain';
  change({...draft,[field]:n,[other]:draft[other]===n?draft[field]:draft[other]});
 }
 function priority(i,delta){
  const j=i+delta;if(j<12||j>14)return;
  const next=[...order];[next[i],next[j]]=[next[j],next[i]];
  change({...draft,order:next});setSelected(null);
 }
 async function review(){
  setBusy(true);setError('');setResult(null);
  try{
   const response=await fetch('/api/lineup/preview',{method:'POST',headers:{'Content-Type':'application/json','X-HexFPL-UI-Key':accessKey},body:JSON.stringify({original,draft}),cache:'no-store'});
   const body=await response.json();
   if(!response.ok)throw new Error(typeof body.detail==='string'?body.detail:'Preview validation failed.');
   if(body.status!=='preview_only')throw new Error('Unexpected preview response.');
   setResult(body);
  }catch(e){setError(e.message);}finally{setBusy(false);}
 }
 function tile(id){
  return <button type="button" key={id} disabled={busy} aria-pressed={selected===id} className={'pick-tile'+(selected===id?' chosen':'')} onClick={()=>choose(id)}><Player p={{...byId[id],is_captain:id===captain,is_vice_captain:id===vice}}/></button>;
 }
 return <section className="panel pick-editor"><div className="section-head"><h2>Pick Team</h2><span>DRAFT ONLY</span></div>
 <p className="muted">Select two players to swap. Nothing is saved to FPL in this preview version.</p>
 <div className="pitch">{ROLES.map(role=>xi.filter(id=>byId[id].role===role)).filter(g=>g.length).map((g,i)=><div className="formation-row" key={i}>{g.map(tile)}</div>)}</div>
 <h2 className="bench-heading">Bench</h2><div className="bench editor-bench">{bench.map((id,i)=><div className="bench-slot" key={id}><small>{i===0?'GK':'Priority '+i}</small>{tile(id)}{i>0&&<div className="priority"><button type="button" className="subtle" disabled={busy||i===1} onClick={()=>priority(i+11,-1)} aria-label="Earlier priority">↑</button><button type="button" className="subtle" disabled={busy||i===3} onClick={()=>priority(i+11,1)} aria-label="Later priority">↓</button></div>}</div>)}</div>
 <div className="captain-selects">{[['captain','Captain',captain],['vice','Vice-captain',vice]].map(([field,label,value])=><label key={field}>{label}<select disabled={busy} value={value??''} onChange={e=>changeCaptain(field,e.target.value)}><option value="">Choose a starter</option>{xi.map(id=><option value={id} key={id}>{byId[id].name}</option>)}</select></label>)}</div>
 {problem&&<p className="notice">{problem}</p>}{error&&<p className="notice">{error}</p>}
 <div className="pick-actions"><button className="subtle" disabled={busy||!dirty} onClick={()=>{change(original);setSelected(null);}}>Reset draft</button><button disabled={busy||!!problem} onClick={review}>{busy?'Checking…':'Review lineup'}</button></div>
 {result&&<div className="preview-result"><strong>Lineup validated · {result.formation}</strong><p>Captain: {result.captain} · Vice: {result.vice}</p><p>Bench: {result.bench.join(' / ')}</p><p className="muted">Preview only — no changes saved to FPL.</p></div>}
 </section>;
}
