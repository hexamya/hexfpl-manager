import React,{useState,useEffect,useRef} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
import PickTeam from './PickTeam.jsx';
import TransferMarket from './TransferMarket.jsx';
import Deadline from './Deadline.jsx';

const money = n => n == null ? '—' : '£'+(n/10).toFixed(1)+'m';
const number = n => n == null ? '—' : Number(n).toLocaleString('en-GB');
const chipNames = {bboost:'Bench Boost','3xc':'Triple Captain',wildcard:'Wildcard',freehit:'Free Hit'};
const roles = ['GKP','DEF','MID','FWD'];

function Player({p}){
  return <div className="player">
    <div className="shirt"><svg viewBox="0 0 64 56" aria-hidden="true"><path d="M22 5L9 11 2 25l12 7 6-9v29h24V23l6 9 12-7-7-14L42 5c-3 8-17 8-20 0Z" fill="currentColor"/></svg><span>{p.club||'—'}</span></div>
    <div className="player-name">{p.name||'Unknown'} {p.is_captain?<b>C</b>:p.is_vice_captain?<b>VC</b>:null}</div>
    <small>{money(p.selling_price)}</small>
  </div>;
}
function Dashboard({data}){
  const {profile:p,transfers:t,picks,chips}=data;
  const starters=picks.filter(x=>x.position<=11),bench=picks.filter(x=>x.position>11);
  const groups=roles.map(role=>starters.filter(x=>x.role===role));
  const unknown=starters.filter(x=>!roles.includes(x.role));
  return <>
    <div className="hero"><div><div className="eyebrow">YOUR TEAM</div><h1>{p.name||'My team'}</h1><div className="muted">Current gameweek: {p.current_event??'—'}</div></div><span className="status">READ ONLY</span></div>
    <div className="metrics">{[['Overall points',number(p.summary_overall_points)],['Overall rank',number(p.summary_overall_rank)],['Bank',money(t.bank)],['Squad value',money(t.squad_value)],['Free transfers (est.)',number(t.remaining_free_estimate)]].map(([label,value])=><div className="metric" key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
    <div className="layout"><section className="panel"><div className="section-head"><h2>Starting XI</h2><span>Sell prices</span></div>
      <div className="pitch">{[...groups,unknown].filter(g=>g.length).map((g,i)=><div className="formation-row" key={i}>{g.map(p=><Player key={p.element} p={p}/>)}</div>)}</div>
      <div className="section-head"><h2>Bench</h2><span>{bench.length} players</span></div><div className="bench">{bench.map(p=><Player key={p.element} p={p}/>)}</div>
    </section><aside className="panel"><h2>Chips</h2>{chips===null?<p className="muted">Unavailable</p>:chips.map((chip,i)=><div className="chip" key={i}><div>{chipNames[chip.name]||chip.name}<small> · #{chip.number??'—'}</small></div><span className={chip.status_for_entry==='available'?'available':'muted'}>{chip.status_for_entry??'—'}</span></div>)}
    <h2>Transfer state</h2><dl><dt>Limit</dt><dd>{t.limit??'—'}</dd><dt>Made</dt><dd>{t.made??'—'}</dd><dt>Cost per extra</dt><dd>{t.cost_per_extra_transfer??'—'} pts</dd></dl>
    <h2>Squad prices</h2><div className="scroll"><table><thead><tr><th>Player</th><th>Buy</th><th>Sell</th><th>Now</th></tr></thead><tbody>{picks.map(p=><tr key={p.element}><td>{p.name||'—'}</td><td>{money(p.purchase_price)}</td><td>{money(p.selling_price)}</td><td>{money(p.current_price)}</td></tr>)}</tbody></table></div></aside></div>
  </>;
}
function History({data}){
 return <section className="panel"><h2>Gameweek history</h2><div className="scroll"><table><thead><tr>{['GW','Points','Total','Overall rank','Transfers','Hits'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{data.current.map((x,i)=><tr key={i}>{[x.event,x.points,x.total_points,x.overall_rank,x.event_transfers,x.event_transfers_cost].map((v,j)=><td key={j}>{number(v)}</td>)}</tr>)}</tbody></table></div></section>;
}
function Transfers({data}){
 return <section className="panel"><h2>Transfer history</h2><div className="scroll"><table><thead><tr>{['GW','Player out','Sold','Player in','Bought'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{data.map((x,i)=><tr key={i}><td>{x.event??'—'}</td><td>{x.player_out||'—'}</td><td>{money(x.element_out_cost)}</td><td>{x.player_in||'—'}</td><td>{money(x.element_in_cost)}</td></tr>)}</tbody></table></div></section>;
}
function App(){
  const [key,setKey]=useState(''),[draft,setDraft]=useState(''),[tab,setTab]=useState('dashboard'),[data,setData]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[reload,setReload]=useState(0),[saved,setSaved]=useState('');
  const [mode,setMode]=useState('loading'),[authError,setAuthError]=useState(''),[connection,setConnection]=useState(null);
  useEffect(()=>{
    let cancelled=false;
    async function start(){
      try {
        const response=await fetch('/api/config',{cache:'no-store'});
        if(!response.ok)throw new Error('Unable to load app configuration.');
        const cfg=await response.json();
        if(cancelled)return;
        if(!cfg.telegram){setMode('local');return;}
        setMode('telegram');
        const app=window.Telegram?.WebApp;
        app?.ready();app?.expand();
        if(!app?.initData)throw new Error('Open HexFPL Manager inside Telegram.');
        const reply=await fetch('/api/telegram/session',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:app.initData}),cache:'no-store'});
        const body=await reply.json();
        if(!reply.ok||!body.session)throw new Error(body.detail||'Telegram authentication failed.');
        if(!cancelled)setKey(body.session);
      }catch(e){if(!cancelled){setAuthError(e.message);setMode(m=>m==='loading'?'error':m);}}
    }
    start();
    return ()=>{cancelled=true;};
  },[]);
  async function lock(){
    if(mode==='telegram'){
      try{await fetch('/api/telegram/logout',{method:'POST',headers:{'X-HexFPL-UI-Key':key},cache:'no-store'});}catch{}
      setAuthError('Close and reopen the Mini App to sign in again.');
      window.Telegram?.WebApp?.close();
    }
    setKey('');setDraft('');setData(null);setError('');setSaved('');setConnection(null);
  }
  useEffect(()=>{
    if(!key)return;
    const controller=new AbortController();
    setBusy(true);setError('');setData(null);
    const options={headers:{'X-HexFPL-UI-Key':key},signal:controller.signal,cache:'no-store'};
    async function load(){
      try{
        if(mode==='telegram'){
          const status=await fetch('/api/connection',options);
          if(!status.ok)throw new Error('Close and reopen the Mini App from Telegram.');
          const state=await status.json();
          if(controller.signal.aborted)return;
          setConnection(state.state);
          if(state.state==='relink_required')return;
        }
        const r=await fetch('/api/'+(tab==='pickteam'?'dashboard':tab),options);
        const d=await r.json().catch(()=>({}));
        if(!r.ok){
          if(mode==='telegram'&&d.detail==='FPL_RELINK_REQUIRED'){
            if(!controller.signal.aborted)setConnection('relink_required');
            return;
          }
          throw new Error(typeof d.detail==='string'?d.detail:'Request failed');
        }
        if(!controller.signal.aborted)setData(d);
      }catch(e){if(!controller.signal.aborted)setError(e.message);}
      finally{if(!controller.signal.aborted)setBusy(false);}
    }
    load();
    return ()=>controller.abort();
  },[key,tab,reload,mode]);
  return <><header><div className="brand"><span className="hex">⬡</span><div>HexFPL <strong>Manager</strong><small>PERSONAL FANTASY COMPANION</small></div></div>{key&&<button className="subtle" onClick={lock}>{mode==='telegram'?'Close':'Lock'}</button>}</header>
  <main>{!key?(mode!=='local'?<section className="unlock panel"><div className="eyebrow">TELEGRAM MINI APP</div><h1>{authError?'Unable to connect':'Connecting…'}</h1><p className="muted">{authError||'Signing in automatically. No dashboard key required.'}</p></section>:<section className="unlock panel"><div className="eyebrow">PRIVATE WORKSPACE</div><h1>Unlock dashboard</h1><p className="muted">Use the temporary dashboard key shown in your running terminal. Do not enter your FPL password or vault passphrase here.</p><form onSubmit={e=>{e.preventDefault();setKey(draft.trim());setDraft('');}}><input type="password" value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Temporary dashboard key" autoComplete="off" required/><button>Unlock</button></form></section>):mode==='telegram'&&connection==='relink_required'?<section className="unlock panel"><div className="eyebrow">FPL CONNECTION</div><h1>Connect your FPL account</h1><p className="muted">Your Telegram identity is verified. An FPL session is missing or expired. Direct account linking is not available yet; the administrator must restore the approved connection before team management can resume.</p><p className="muted">Never enter your FPL password, verification code or token in this app.</p><div className="pick-actions"><button onClick={()=>{const tg=window.Telegram?.WebApp;if(tg?.openLink)tg.openLink('https://fantasy.premierleague.com/');else window.open('https://fantasy.premierleague.com/','_blank','noopener,noreferrer');}}>Open official FPL</button><button className="subtle" disabled={busy} onClick={()=>setReload(n=>n+1)}>Check connection</button></div><p className="muted">Signing in on the official site alone does not link this app.</p>{error&&<p className="notice">{error}</p>}</section>:<>
  <nav>{['dashboard','pickteam','market','history','transfers'].map(t=><button className={tab===t?'selected':'subtle'} key={t} onClick={()=>{if(tab!==t){setData(null);setTab(t);}}}>{t==='dashboard'?'Squad':t==='pickteam'?'Pick Team':t==='market'?'Transfers':t==='history'?'History':'Transfer History'}</button>)}<button className="subtle refresh" disabled={busy} onClick={()=>setReload(n=>n+1)}>Refresh</button></nav>
  {saved&&<div className="preview-result">{saved}</div>}{error&&<div className="notice">{error}</div>}{busy&&<p className="muted">Loading…</p>}
  {!busy&&data&&['dashboard','pickteam','market'].includes(tab)&&<Deadline event={data.lineup_event}/>}
  {!busy&&data&& (tab==='dashboard'?<Dashboard data={data}/>:tab==='pickteam'?<PickTeam data={data} accessKey={key} Player={Player} onSaved={message=>{setSaved(message);setReload(n=>n+1);}}/>:tab==='market'?<TransferMarket data={data} accessKey={key} onSaved={message=>{setSaved(message);setReload(n=>n+1);}}/>:tab==='history'?<History data={data}/>:<Transfers data={data}/>)}
  </>}</main><footer>HexFPL Manager · Experimental, unofficial FPL companion · Confirm before saving</footer></>;
}
createRoot(document.getElementById('root')).render(<App/>);
