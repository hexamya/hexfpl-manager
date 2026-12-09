import React,{useState,useEffect} from 'react';

export default function Deadline({event}){
 const [now,setNow]=useState(Date.now);
 useEffect(()=>{const timer=setInterval(()=>setNow(Date.now()),1000);return ()=>clearInterval(timer);},[]);
 if(!event||!event.deadline_time)return <div className="deadline-bar"><span>Next deadline unavailable</span></div>;
 const at=Date.parse(event.deadline_time);
 if(!Number.isFinite(at))return <div className="deadline-bar"><span>Next deadline unavailable</span></div>;
 const remaining=Math.max(0,Math.floor((at-now)/1000)),days=Math.floor(remaining/86400),hours=Math.floor(remaining%86400/3600),minutes=Math.floor(remaining%3600/60),seconds=remaining%60;
 const pad=n=>String(n).padStart(2,'0');
 return <div className="deadline-bar"><div><strong>GW {event.id} deadline</strong><small>{new Date(at).toLocaleString('en-GB',{timeZone:'UTC',dateStyle:'medium',timeStyle:'short'})} UTC</small></div><strong className={remaining<=60?'deadline-close':''}>{remaining===0?'Deadline passed — refresh':days+'d '+pad(hours)+':'+pad(minutes)+':'+pad(seconds)}</strong></div>;
}
