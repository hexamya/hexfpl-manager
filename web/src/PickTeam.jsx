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
export default function PickTeam({data,accessKey,Player,onSaved}){
 const [original]=useState(()=>initial(data.picks)),[draft,setDraft]=useState(()=>initial(data.picks));
 const [selected,setSelected]=useState(null),[result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[confirmed,setConfirmed]=useState(false),[uncertain,setUncertain]=useState(false),[chip,setChip]=useState(''),[cancel,setCancel]=useState(false);
 const active=(data.chips||[]).find(c=>c.status_for_entry==='active')?.name??null;
 const labels={'3xc':'Triple Captain',bboost:'Bench Boost',wildcard:'Wildcard',freehit:'Free Hit'};
 const byId=Object.fromEntries(data.picks.map(p=>[p.element,p]));
 const {order,captain,vice}=draft,xi=order.slice(0,11),bench=order.slice(11);
 const problem=validate(order,byId,captain,vice);
 const dirty=JSON.stringify(original)!==JSON.stringify(draft);
 function change(next){setDraft(next);setResult(null);setError('');setConfirmed(false);}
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
  setBusy(true);setError('');setResult(null);setConfirmed(false);
  try{
   const response=await fetch('/api/lineup/preview',{method:'POST',headers:{'Content-Type':'application/json','X-HexFPL-UI-Key':accessKey},body:JSON.stringify({original,draft,chip:chip||null,expected_active:active,cancel_chip:cancel}),cache:'no-store'});
   const body=await response.json();
   if(!response.ok)throw new Error(typeof body.detail==='string'?body.detail:'Preview validation failed.');
   if(body.status!=='preview_only')throw new Error('Unexpected preview response.');
   setResult(body);
  }catch(e){setError(e.message);}finally{setBusy(false);}
 }
 async function save(){
  if(!confirmed||!result?.ticket||busy||uncertain)return;
  const ticket=result.ticket, chosen=result.chip, cancelAction=result.cancel_chip===true, reviewedActive=result.active_chip??null;
  setBusy(true);setConfirmed(false);setResult(null);setError('');
  try{
   const response=await fetch(chosen?'/api/chip/save':'/api/lineup/save',{method:'POST',headers:{'Content-Type':'application/json','X-HexFPL-UI-Key':accessKey},body:JSON.stringify(chosen?{ticket,confirmed:true,expected_chip:chosen}:{ticket,confirmed:true,expected_active:reviewedActive,cancel_chip:cancelAction}),cache:'no-store'});
   const body=await response.json();
   if(!response.ok||body.status!==(chosen?'chip_verified':'saved_verified'))throw new Error(typeof body.detail==='string'?body.detail:'Save not verified.');
   onSaved(chosen?body.chip_label+' verified for GW '+body.gameweek+'.':body.cancelled_chip?labels[body.cancelled_chip]+' cancelled and verified.':'Team saved and verified for GW '+body.gameweek+'.');
  }catch(e){setError(e.message+' Refresh and check your live squad before any further save.');setUncertain(true);}
  finally{setBusy(false);}
 }
 function tile(id){
  return <button type="button" key={id} disabled={busy} aria-pressed={selected===id} className={'pick-tile'+(selected===id?' chosen':'')} onClick={()=>choose(id)}><Player p={{...byId[id],is_captain:id===captain,is_vice_captain:id===vice}}/></button>;
 }
 return <section className="panel pick-editor"><div className="section-head"><h2>Pick Team</h2><span>REVIEW BEFORE SAVING</span></div>
 <p className="muted">Select two players to swap. Review first; saving requires separate confirmation.</p>
 <div className="pitch">{ROLES.map(role=>xi.filter(id=>byId[id].role===role)).filter(g=>g.length).map((g,i)=><div className="formation-row" key={i}>{g.map(tile)}</div>)}</div>
 <h2 className="bench-heading">Bench</h2><div className="bench editor-bench">{bench.map((id,i)=><div className="bench-slot" key={id}><small>{i===0?'GK':'Priority '+i}</small>{tile(id)}{i>0&&<div className="priority"><button type="button" className="subtle" disabled={busy||i===1} onClick={()=>priority(i+11,-1)} aria-label="Earlier priority">↑</button><button type="button" className="subtle" disabled={busy||i===3} onClick={()=>priority(i+11,1)} aria-label="Later priority">↓</button></div>}</div>)}</div>
 <div className="captain-selects">{[['captain','Captain',captain],['vice','Vice-captain',vice]].map(([field,label,value])=><label key={field}>{label}<select disabled={busy} value={value??''} onChange={e=>changeCaptain(field,e.target.value)}><option value="">Choose a starter</option>{xi.map(id=><option value={id} key={id}>{byId[id].name}</option>)}</select></label>)}</div>
 {active?<div className="preview-result"><strong>Active: {labels[active]||active}</strong>{['3xc','bboost'].includes(active)?<><p className="muted">Your active chip is preserved unless you explicitly cancel it.</p><label><input type="checkbox" checked={cancel} disabled={busy} onChange={e=>{setCancel(e.target.checked);setResult(null);setConfirmed(false);setError('');}}/> Cancel {labels[active]} before the deadline</label></>:<p className="muted">This transfer chip cannot be cancelled. Editing requires the experimental active-transfer-chip mode and a confirmed unlimited state.</p>}</div>:<div className="captain-selects"><label>Chip<select disabled={busy} value={chip} onChange={e=>{setChip(e.target.value);setResult(null);setConfirmed(false);setError('');}}><option value="">No chip activation</option>{(data.chips||[]).filter(c=>['3xc','bboost'].includes(c.name)&&c.status_for_entry==='available').map(c=><option key={c.name+String(c.number)} value={c.name}>{c.name==='3xc'?'Triple Captain':'Bench Boost'}</option>)}</select></label></div>}
 {problem&&<p className="notice">{problem}</p>}{error&&<p className="notice">{error}</p>}
 <div className="pick-actions"><button className="subtle" disabled={busy||(!dirty&&!chip&&!cancel)} onClick={()=>{change(original);setSelected(null);setChip('');setCancel(false);}}>Reset draft</button><button disabled={busy||!!problem||uncertain} onClick={review}>{busy?'Checking…':'Review lineup'}</button></div>
 {result&&<div className="preview-result"><strong>Lineup validated · {result.formation}</strong><p>Captain: {result.captain} · Vice: {result.vice}</p><p>Bench: {result.bench.join(' / ')}</p>{result.active_chip&&<p className="notice">{result.cancel_chip?'Cancel ':'Preserve '}{labels[result.active_chip]} for GW {result.gameweek}.</p>}{result.chip_label&&<p className="notice">Activate {result.chip_label} for GW {result.gameweek}. This uses your chip.</p>}<p className="muted">Preview only — no changes saved yet.</p>{result.save_blocked&&<p className="muted">{result.save_blocked}</p>}{result.ticket&&<><label><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> I confirm this lineup {result.chip_label?'and activation of '+result.chip_label:result.active_chip?(result.cancel_chip?'and cancellation of ':'while preserving ')+labels[result.active_chip]:''} for GW {result.gameweek} on my real FPL account.</label><div className="pick-actions"><button disabled={!confirmed||busy||uncertain} onClick={save}>{result.chip_label?'Activate '+result.chip_label:result.cancel_chip?'Cancel '+labels[result.active_chip]+' & save':'Save Team'}</button></div></>}</div>}
 </section>;
}
