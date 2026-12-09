import React,{useState} from 'react';

const money=n=>n==null?'—':(n<0?'-':'')+'£'+(Math.abs(n)/10).toFixed(1)+'m';
export default function TransferMarket({data,accessKey,onSaved}){
 const [out,setOut]=useState(null),[moves,setMoves]=useState([]),[search,setSearch]=useState(''),[club,setClub]=useState(''),[max,setMax]=useState(''),[sort,setSort]=useState('points'),[result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[confirmed,setConfirmed]=useState(false),[uncertain,setUncertain]=useState(false),[chip,setChip]=useState('');
 const owned=new Map(data.picks.map(p=>[p.element,p]));
 const market=new Map(data.players.map(p=>[p.element,p]));
 const selected=owned.get(out);
 const bank=data.transfers.bank;
 const quote=moves.every(m=>Number.isInteger(owned.get(m.out_id)?.selling_price)&&Number.isInteger(m.expected_price));
 const sold=quote?moves.reduce((s,m)=>s+owned.get(m.out_id).selling_price,0):null;
 const bought=quote?moves.reduce((s,m)=>s+m.expected_price,0):null;
 const after=bank==null||!quote?null:bank+sold-bought;
 const free=data.transfers.remaining_free_estimate;
 const active=(data.chips||[]).find(c=>c.status_for_entry==='active')?.name??null;
 const labels={wildcard:'Wildcard',freehit:'Free Hit','3xc':'Triple Captain',bboost:'Bench Boost'};
 const activeTransfer=['wildcard','freehit'].includes(active)&&data.transfers.status==='unlimited'&&(data.chips||[]).some(c=>c.name===active&&c.status_for_entry==='active'&&c.chip_type==='transfer'&&c.is_pending===false);
 const ordinary=Array.isArray(data.chips)&&data.chips.length>0&&data.chips.every(c=>['available','played','unavailable'].includes(c.status_for_entry));
 const hit=activeTransfer?0:ordinary&&free!=null&&data.transfers.cost_per_extra_transfer!=null?Math.max(0,moves.length-free)*data.transfers.cost_per_extra_transfer:null;
 const clubs=[...new Set(data.players.map(p=>p.club).filter(Boolean))].sort();
 const candidates=data.players.filter(p=>!owned.has(p.element)&&!moves.some(m=>m.in_id===p.element)&&(!selected||p.role===selected.role)&&(!club||p.club===club)&&(!search||(p.name||'').toLowerCase().includes(search.toLowerCase()))&&(!max||p.current_price!=null&&p.current_price<=Number(max)*10)).sort((a,b)=>sort==='price'?(a.current_price??Infinity)-(b.current_price??Infinity):sort==='form'?(Number(b.form)||0)-(Number(a.form)||0):(b.total_points??-1)-(a.total_points??-1));
 function change(next){setMoves(next);setResult(null);setError('');setConfirmed(false);}
 function add(p){
  if(!selected||busy||!Number.isInteger(p.current_price)||p.current_price<=0)return;
  change([...moves,{out_id:out,in_id:p.element,expected_price:p.current_price}]);setOut(null);
 }
 async function review(){
  setBusy(true);setResult(null);setError('');setConfirmed(false);
  try{
   const response=await fetch('/api/market/preview',{method:'POST',headers:{'Content-Type':'application/json','X-HexFPL-UI-Key':accessKey},body:JSON.stringify({baseline:data.baseline,moves,chip:chip||null,expected_active:active}),cache:'no-store'});
   const body=await response.json();
   if(!response.ok||body.status!=='preview_only')throw new Error(typeof body.detail==='string'?body.detail:'Transfer preview failed.');
   setResult(body);
  }catch(e){setError(e.message);}finally{setBusy(false);}
 }
 async function save(){
  if(!confirmed||!result?.ticket||busy||uncertain)return;
  const ticket=result.ticket, expectedHit=result.additional_hit_estimate, chosen=result.chip, reviewedActive=result.active_transfer_chip??null;
  setBusy(true);setConfirmed(false);setResult(null);setError('');
  try{
   const response=await fetch(chosen?'/api/chip/save':'/api/market/save',{method:'POST',headers:{'Content-Type':'application/json','X-HexFPL-UI-Key':accessKey},body:JSON.stringify(chosen?{ticket,confirmed:true,expected_chip:chosen}:{ticket,confirmed:true,expected_hit:expectedHit,expected_active:reviewedActive}),cache:'no-store'});
   const body=await response.json();
   if(!response.ok||body.status!==(chosen?'chip_verified':'transfers_verified'))throw new Error(typeof body.detail==='string'?body.detail:'Transfer outcome not verified.');
   onSaved(chosen?body.chip_label+' and transfers verified for GW '+body.gameweek+'.':body.count+' transfer(s) verified for GW '+body.gameweek+'. Bank: '+money(body.bank_after)+'. Estimated additional hit: '+body.additional_hit_estimate+' pts.');
  }catch(e){setError(e.message+' Check the official team before another attempt.');setUncertain(true);}
  finally{setBusy(false);}
 }
 return <><div className="hero"><div><div className="eyebrow">TRANSFER CENTRE</div><h1>Build your next squad</h1><span className="muted">GW {data.lineup_event?.id??'—'} · Review before saving</span></div></div>
 <div className="metrics transfer-metrics">{[['Bank',money(bank)],['After draft',money(after)],['Transfers',moves.length],['Free (est.)',activeTransfer?'Unlimited':free??'—'],['Extra hit (est.)',chip?'Chip review':hit==null?'—':hit+' pts']].map(([k,v])=><div key={k} className="metric"><span>{k}</span><strong>{v}</strong></div>)}</div>
 <div className="layout market-layout"><section className="panel"><h2>1. Select player to sell</h2><div className="squad-market">{data.picks.map(p=>{const m=moves.find(x=>x.out_id===p.element);return <button type="button" key={p.element} disabled={busy||!!m} className={'subtle market-owned '+(out===p.element?'selected':'')} onClick={()=>{setOut(p.element);setError('');}}><span>{p.name} <small>{p.role} · {p.club}</small></span><strong>{m?'Planned':money(p.selling_price)}</strong></button>;})}</div>
 <h2 className="bench-heading">2. Draft transfers</h2>{moves.length===0?<p className="muted">Choose a player on the left, then a replacement.</p>:moves.map(m=><div className="chip" key={m.out_id}><div>{owned.get(m.out_id)?.name} → {market.get(m.in_id)?.name}<small> · {money(m.expected_price)}</small></div><button className="subtle" disabled={busy} onClick={()=>change(moves.filter(x=>x.out_id!==m.out_id))}>Remove</button></div>)}
 {active?<div className="preview-result"><strong>Active: {labels[active]||active}</strong><p className="muted">{activeTransfer?'Unlimited transfers · no new chip activation':'Active chip state requires official FPL unless supported.'}</p></div>:<div className="captain-selects"><label>Transfer chip<select value={chip} disabled={busy} onChange={e=>{setChip(e.target.value);setResult(null);setConfirmed(false);setError('');}}><option value="">No chip activation</option>{(data.chips||[]).filter(c=>['wildcard','freehit'].includes(c.name)&&c.status_for_entry==='available').map(c=><option key={c.name+String(c.number)} value={c.name}>{c.name==='wildcard'?'Wildcard':'Free Hit'}</option>)}</select></label></div>}
 {after!=null&&after<0&&<p className="notice">Draft exceeds available budget.</p>}{error&&<p className="notice">{error}</p>}
 <div className="pick-actions"><button className="subtle" disabled={busy||!moves.length} onClick={()=>{change([]);setOut(null);}}>Reset</button><button disabled={busy||uncertain||!moves.length||after==null||after<0} onClick={review}>{busy?'Checking…':'Review transfers'}</button></div>
 {result&&<div className="preview-result"><strong>Transfer plan validated</strong><p>Bank after: {money(result.bank_after)} · Extra hit estimate: {result.additional_hit_estimate??'Unknown'}</p><p>Existing hit (est.): {result.prior_hit_estimate??'—'} · Total GW hit (est.): {result.total_hit_estimate??'—'}</p><p>GW {result.gameweek??'—'} · {result.deadline_open?'Deadline open':'Deadline unavailable or close'}</p>{result.active_transfer_chip?<p>Preserve {labels[result.active_transfer_chip]} · unlimited transfers.</p>:!result.ordinary_chip_state&&<p>Chip state prevents ordinary hit estimate.</p>}{result.chip_label&&<p className="notice">Activate {result.chip_label} with these transfers. This uses your chip; cancellation is not supported here.</p>}<p className="muted">No transfers submitted yet.</p>{result.save_blocked&&<p className="muted">{result.save_blocked}</p>}{result.ticket&&<><div>{result.moves.map(m=><p key={m.out_id}>{m.out_name} ({money(m.selling_price)}) → {m.in_name} ({money(m.purchase_price)})</p>)}</div><label><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> I confirm these real transfers {result.chip_label?'and activation of '+result.chip_label:result.active_transfer_chip?'while preserving '+labels[result.active_transfer_chip]:''} for GW {result.gameweek}, with {result.additional_hit_estimate} estimated extra points cost. Transfers cannot be undone. The upstream service does not guarantee an atomic maximum points cost.</label><div className="pick-actions"><button disabled={!confirmed||busy||uncertain} onClick={save}>{result.chip_label?'Activate '+result.chip_label+' & confirm':result.additional_hit_estimate>0?'Confirm Transfers (−'+result.additional_hit_estimate+' pts)':'Confirm Transfers'}</button></div></>}</div>}
 </section><section className="panel"><h2>Player market {selected?' · '+selected.role:''}</h2><p className="muted">{selected?'Replacing '+selected.name:'Select an outgoing player to add a replacement.'}</p>
 <div className="market-filters"><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search player"/><select value={club} onChange={e=>setClub(e.target.value)}><option value="">All clubs</option>{clubs.map(c=><option key={c}>{c}</option>)}</select><input type="number" min="0" step="0.1" value={max} onChange={e=>setMax(e.target.value)} placeholder="Max £m"/><select value={sort} onChange={e=>setSort(e.target.value)}><option value="points">Total points</option><option value="price">Price ascending</option><option value="form">Form</option></select></div>
 <p className="muted">{candidates.length} results · first 100 shown</p><div className="scroll market-table"><table><thead><tr><th>Player</th><th>£m</th><th>Pts</th><th>Form</th><th></th></tr></thead><tbody>{candidates.slice(0,100).map(p=><tr key={p.element}><td>{p.name||'—'}<small className="muted market-detail">{p.club} · {p.role} · {p.availability??'?'}</small></td><td>{money(p.current_price)}</td><td>{p.total_points??'—'}</td><td>{p.form??'—'}</td><td><button disabled={busy||!selected||!Number.isInteger(p.current_price)||p.current_price<=0||['u','n'].includes(p.availability)} onClick={()=>add(p)}>Add</button></td></tr>)}</tbody></table></div></section></div></>;
}
