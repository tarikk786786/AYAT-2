import {Projection} from './projection.mjs';
const $=id=>document.getElementById(id),proj=new Projection();let token='',timer=null,filter='All',busy=false,connectionEpoch=0;
const groups={All:[],Now:['gateway.session','voice.state','health.changed','route.changed'],Past:['artifact.verified','effect.receipt','memory.changed'],Upcoming:['goal.changed','automation.state'],Trending:['source.observed'],Updates:['incident.changed','release.changed'],Required:['connector.changed','capability.changed','route.changed'],Automation:['automation.state','effect.changed'],System:['device.changed','pair.changed','health.changed','settings.changed']};
const report=m=>$('error').textContent=m;
async function api(path,opt={}){
 const r=await fetch(path,{...opt,headers:{Authorization:'Bearer '+token,...(opt.body?{'Content-Type':'application/json'}:{})}});
 const body=await r.json();if(!r.ok)throw Error(body.error||'request failed');return body;
}
function render(){
 $('status').textContent=proj.status.replaceAll('_',' ');
 $('cursor').textContent=proj.stream?'Cursor '+proj.cursor+' · '+proj.events.length+' fixture events':'No snapshot';
 for(const id of ['seed','stop','resume','disconnect'])$(id).disabled=!token;
 const list=proj.events.filter(e=>filter==='All'||groups[filter].includes(e.type)).slice().reverse();
 $('feed').replaceChildren(...list.map(e=>{const b=document.createElement('button');b.className='event';b.textContent=e.type+' · '+(e.payload.state??'CHANGE');const s=document.createElement('small');s.textContent='Sequence '+e.seq+' · '+new Date(e.at).toLocaleTimeString();b.append(s);b.onclick=()=>$('detail').textContent=JSON.stringify(e,null,2);return b}));
 if(!list.length)$('feed').textContent='No matching events.';
}
function filters(){ $('filters').replaceChildren(...Object.keys(groups).map(k=>{const b=document.createElement('button');b.textContent=k;b.setAttribute('aria-pressed',String(filter===k));b.onclick=()=>{filter=k;filters();render()};return b}))}
async function refresh(){
 if(!token||busy)return;busy=true;const epoch=connectionEpoch;
 try{const delta=await api('/api/events?stream='+encodeURIComponent(proj.stream)+'&cursor='+proj.cursor);if(epoch!==connectionEpoch)return;if(!proj.delta(delta)){const snap=await api('/api/snapshot');if(epoch!==connectionEpoch)return;proj.snapshot(snap)}report('');render()}catch(e){if(epoch===connectionEpoch){proj.disconnect();report(e.message);render()}}finally{busy=false}
}
async function command(op){try{await api('/api/command',{method:'POST',body:JSON.stringify({id:crypto.randomUUID(),op,args:{}})});await refresh()}catch(e){report(e.message)}}
$('connect').onclick=async()=>{clearInterval(timer);const epoch=++connectionEpoch;token=$('token').value.trim();$('token').value='';try{const snap=await api('/api/snapshot');if(epoch!==connectionEpoch)return;proj.snapshot(snap);report('');render();timer=setInterval(refresh,1000)}catch(e){if(epoch===connectionEpoch){token='';proj.disconnect();report(e.message);render()}}};
$('disconnect').onclick=()=>{connectionEpoch++;token='';clearInterval(timer);proj.disconnect();render();report('Disconnected. Displayed events are stale.')};
$('seed').onclick=async()=>{try{await api('/api/seed',{method:'POST',body:'{}'});await refresh()}catch(e){report(e.message)}};
$('stop').onclick=()=>command('stop');$('resume').onclick=()=>command('resume');filters();render();
