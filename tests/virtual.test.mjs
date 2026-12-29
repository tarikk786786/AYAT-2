import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {randomBytes} from 'node:crypto';
import {virtualBaseline,admitVirtualConfig,configDigest,requireVirtualOnly} from '../src/admission.mjs';
import {VirtualEngine,workflows} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
import {Projection} from '../virtual/projection.mjs';
function setup(t){let l=new VirtualEngine();t.after(()=>l.close());return {l,o:l.issue(),v:l.issue('viewer'),a:l.issue('agent')}}
const c=(f,id,op,args={})=>f.l.command(f.o,id,op,args);
function approve(f,eid){const p=f.l.command(f.a,'p'+eid,'propose',{effectId:eid,capability:'fixture.mail',target:'test@example.invalid',body:'virtual only',cost:0});c(f,'a'+eid,'approve',{effectId:eid,hash:p.hash});return p}
test('M00 baseline strict virtual config candidate accepts exact one and denies all live CLI entry paths',()=>{
 const r='/tmp/ayat-fixture',t=randomBytes(32).toString('hex'),cfg=virtualBaseline(r,t);
 assert.deepEqual(admitVirtualConfig(cfg,r,configDigest(cfg)),[]);for(const op of ['start','configure','dashboard','chat','openclaw','status','validate'])assert.throws(()=>requireVirtualOnly(op));
});
test('M01 eight historical config guard gaps denied and manifest drift rejected',()=>{
 const r='/tmp/ayat-fixture',baseline=virtualBaseline(r,randomBytes(32).toString('hex')),d=configDigest(baseline);
 const changes=[c=>delete c.tools.deny,c=>c.tools.profile='full',c=>delete c.plugins.allow,c=>c.gateway.auth.token='x'.repeat(32),c=>c.agents.defaults.model='example/model',c=>c.commands.config=true,c=>c.agents.defaults.model={primary:'fixture/free',fallbacks:['fixture/unknown']},c=>c.channels={unknown:{enabled:true,configWrites:true}}];
 for(const mutate of changes){let c=structuredClone(baseline);mutate(c);assert.ok(admitVirtualConfig(c,r,d).length);assert.ok(admitVirtualConfig(c,r,configDigest(c)).length)}
 assert.ok(admitVirtualConfig(baseline,r,'wrong').length)
});
test('M02/M03 deterministic multilingual sample message, no model or PCM claim',t=>{
 let f=setup(t);for(const [i,m] of ['Assalamu Alaikum','आज का news','آج weather','email'].entries()){const r=c(f,'c'+i,'chat',{objectId:'chat'+i,text:m});assert.match(r.answer,/virtual|Virtual/);assert.equal(r.state,'FIXTURE_REPLY')}
 f.l.seed(f.o);assert.equal(f.l.snapshot(f.o).events.find(x=>x.type==='voice.state').payload.capture,false)
});
test('M04 actual fixture memory correction, CAS, deletion, no viewer leak, tombstone version fencing',t=>{
 let f=setup(t);assert.equal(c(f,'n1','saveNote',{objectId:'n1',text:'secret fixture note'}).version,1);
 assert.throws(()=>c(f,'stale','saveNote',{objectId:'n1',text:'stale'}),{code:409});
 assert.equal(c(f,'n2','saveNote',{objectId:'n1',text:'corrected',expectedVersion:1}).version,2);
 assert.ok(!JSON.stringify(f.l.overview(f.v)).includes('corrected'));c(f,'del','deleteNote',{objectId:'n1',expectedVersion:2});
 assert.equal(f.l.object('note','n1'),null);assert.throws(()=>c(f,'recreate','saveNote',{objectId:'n1',text:'old'}),{code:409});
});
test('M05 local tool registry denies arbitrary op and actual recipients, validates malformed request',t=>{
 let f=setup(t);assert.throws(()=>c(f,'shell','shell',{cmd:'fixture'}),{code:400});assert.throws(()=>c(f,'x','propose',{effectId:'x',capability:'fixture.mail',target:'real@example.org',body:'x',cost:0}),{code:403});assert.throws(()=>f.l.command(f.o,'n','chat',null),{code:400});
});
test('M06 all 14 workflow definitions exercise disabled guard and explicit fixture runs',t=>{
 let f=setup(t);assert.equal(workflows.length,14);
 for(const w of workflows){assert.throws(()=>c(f,'block'+w.id,'workflowRun',{workflowId:w.id,taskId:'blocked'+w.id}),{code:409});c(f,'on'+w.id,'workflowToggle',{workflowId:w.id,enabled:true,expectedVersion:0});const r=c(f,'run'+w.id,'workflowRun',{workflowId:w.id,taskId:'task'+w.id});assert.ok(r.state);if(w.effect==='EXTERNAL_WRITE')assert.equal(r.state,'AWAITING_APPROVAL');if(w.effect==='PROTECTED_CHANGE')assert.equal(r.state,'STAGED_ONLY');if(w.effect==='STOP')assert.equal(r.state,'NEEDS_EXPLICIT_STOP');c(f,'off'+w.id,'workflowToggle',{workflowId:w.id,enabled:false,expectedVersion:1})}
 assert.equal(f.l.provider.prepare('SELECT COUNT(*) n FROM receipts').get().n,0)
});
test('M06 workflow approval and independent fixture receipt completes original task',t=>{
 let f=setup(t);c(f,'enable','workflowToggle',{workflowId:'W06',enabled:true,expectedVersion:0});c(f,'run','workflowRun',{workflowId:'W06',taskId:'task1'});
 const e=f.l.readEffect('effect-task1');c(f,'approve','approve',{effectId:e.id,hash:e.hash});assert.equal(c(f,'dispatch','dispatch',{effectId:e.id}).state,'VERIFIED');assert.equal(f.l.object('task','task1').body.state,'VIRTUAL_VERIFIED');
});
test('M06 actual separate SQLite journal and fixture provider: process-like restart after provider commit',t=>{
 let dir=mkdtempSync(join(tmpdir(),'ayat-rev13-'));let path=join(dir,'journal.db'),provider=join(dir,'provider.db'),l=new VirtualEngine(path,provider);t.after(()=>{try{l.close()}catch{}rmSync(dir,{recursive:true,force:true,maxRetries:5,retryDelay:50})});let f={l,o:l.issue(),a:l.issue('agent')};approve(f,'lost');assert.throws(()=>c(f,'dispatch','dispatch',{effectId:'lost',failpoint:'afterProvider'}),{code:503});assert.equal(l.readEffect('lost').state,'DISPATCHED');assert.equal(l.provider.prepare('SELECT COUNT(*) n FROM receipts').get().n,1);l.close();l=new VirtualEngine(path,provider);let owner=l.issue();assert.equal(l.readEffect('lost').state,'UNKNOWN');assert.throws(()=>l.command(owner,'resend','dispatch',{effectId:'lost'}),{code:409});assert.equal(l.command(owner,'reconcile','reconcile',{effectId:'lost'}).state,'VERIFIED');assert.equal(l.provider.prepare('SELECT COUNT(*) n FROM receipts').get().n,1)
});
test('M06 crash after journal prepare before fixture provider commit remains unknown without resend',t=>{
 let dir=mkdtempSync(join(tmpdir(),'ayat-rev13-'));let path=join(dir,'journal.db'),provider=join(dir,'provider.db'),l=new VirtualEngine(path,provider);t.after(()=>{try{l.close()}catch{}rmSync(dir,{recursive:true,force:true,maxRetries:5,retryDelay:50})});let f={l,o:l.issue(),a:l.issue('agent')};approve(f,'uncertain');assert.throws(()=>c(f,'dispatch','dispatch',{effectId:'uncertain',failpoint:'afterPrepare'}),{code:503});l.close();l=new VirtualEngine(path,provider);let o=l.issue();assert.equal(l.readEffect('uncertain').state,'UNKNOWN');assert.throws(()=>l.command(o,'rec','reconcile',{effectId:'uncertain'}),{code:409});assert.throws(()=>l.command(o,'send','dispatch',{effectId:'uncertain'}),{code:409});assert.equal(l.provider.prepare('SELECT COUNT(*) n FROM receipts').get().n,0)
});
test('M06 connections and artifacts fixture only; unsupported real connector denied',t=>{
 let f=setup(t);assert.equal(c(f,'gmail','connector',{name:'gmail',action:'simulate-connect'}).state,'VIRTUAL_PAIRED');assert.equal(f.l.object('connector','gmail').body.realState,'NOT_CONNECTED');assert.equal(c(f,'file','makeArtifact',{objectId:'doc',text:'local sample'}).state,'VIRTUAL_SAVED');assert.throws(()=>c(f,'bad','connector',{name:'real-private-api',action:'simulate-connect'}),{code:400})
});
test('M07 source coverage honest, M08/09 pairing only fixture, revocation and visibility',t=>{
 let f=setup(t);f.l.seed(f.o);assert.equal(f.l.snapshot(f.v).events.find(e=>e.type==='source.observed').payload.state,'UNKNOWN');
 for(const n of ['tv','phone','watch','camera','microphone']){c(f,'pair'+n,'device',{name:n,action:'simulate-pair'});assert.equal(f.l.object('device',n).body.realState,'NO_DEVICE_ACCESS');c(f,'unpair'+n,'device',{name:n,action:'disconnect'})}
 assert.throws(()=>f.l.command(f.v,'bad','device',{name:'camera',action:'simulate-pair'}),{code:403});f.l.revoke(f.v);assert.throws(()=>f.l.overview(f.v),{code:403})
});
test('M10 Doctor stages diagnosis only; M11/L01 release not certified',t=>{
 let f=setup(t);assert.equal(c(f,'doctor','doctor',{objectId:'incident'}).state,'STAGED_ONLY');for(const op of ['update.install','release.certify','lite.enable'])assert.throws(()=>c(f,op,op),{code:400})
});
test('HTTP: real local frontend assets, owner/viewer scope, malformed and origins, shared projection',async t=>{
 let f=setup(t),s=virtualServer(f.l),url=await listen(s);t.after(()=>new Promise(resolve=>s.close(resolve)));
 const opts=(token,body)=>({headers:{Authorization:'Bearer '+token,...(body?{'Content-Type':'application/json'}:{})},...(body?{method:'POST',body:JSON.stringify(body)}:{})});
 for(const a of ['/','/app.mjs','/app.css','/projection.mjs'])assert.equal((await fetch(url+a)).status,200);
 assert.equal((await fetch(url+'/api/overview')).status,403);assert.equal((await fetch(url+'/api/seed',opts(f.v,{}))).status,403);
 assert.equal((await fetch(url+'/api/command',opts(f.o,[]))).status,400);assert.equal((await fetch(url+'/api/events?stream=x',opts(f.o))).status,400);
 const wrong=opts(f.o,{});wrong.headers.origin='https://example.invalid';assert.equal((await fetch(url+'/api/seed',wrong)).status,403);
 let a=new Projection(),b=new Projection();a.snapshot(await(await fetch(url+'/api/overview',opts(f.o))).json());b.snapshot(await(await fetch(url+'/api/overview',opts(f.o))).json());
 const result=await fetch(url+'/api/command',opts(f.o,{id:'write',op:'saveNote',args:{objectId:'n',text:'test fixture note'}}));assert.equal(result.status,200);
 for(const x of [a,b])assert.ok(x.delta(await(await fetch(url+'/api/events?stream='+encodeURIComponent(x.stream)+'&cursor='+x.cursor,opts(f.o))).json()));assert.deepEqual(a.events,b.events);
 assert.ok(!JSON.stringify(await(await fetch(url+'/api/overview',opts(f.v))).json()).includes('test fixture note'))
});
test('M06 workflow task tracks unknown -> verified across actual independent fixture commit restart',t=>{
 let dir=mkdtempSync(join(tmpdir(),'ayat-task-restart-'));let path=join(dir,'j.db'),provider=join(dir,'p.db'),l=new VirtualEngine(path,provider),f={l,o:l.issue()};t.after(()=>{try{l.close()}catch{}rmSync(dir,{recursive:true,force:true,maxRetries:5,retryDelay:50})});
 c(f,'enable','workflowToggle',{workflowId:'W06',enabled:true,expectedVersion:0});c(f,'run','workflowRun',{workflowId:'W06',taskId:'task'});let e=l.readEffect('effect-task');c(f,'a','approve',{effectId:e.id,hash:e.hash});assert.throws(()=>c(f,'d','dispatch',{effectId:e.id,failpoint:'afterProvider'}),{code:503});assert.equal(l.object('task','task').body.state,'VIRTUAL_DISPATCHED');l.close();l=new VirtualEngine(path,provider);assert.equal(l.object('task','task').body.state,'UNKNOWN');const o=l.issue();l.command(o,'reconcile','reconcile',{effectId:e.id});assert.equal(l.object('task','task').body.state,'VIRTUAL_VERIFIED')
});
test('concurrent HTTP commands with same expected version cannot both commit',async t=>{
 let f=setup(t),s=virtualServer(f.l),url=await listen(s);t.after(()=>new Promise(resolve=>s.close(resolve)));let options=id=>({method:'POST',headers:{Authorization:'Bearer '+f.o,'Content-Type':'application/json'},body:JSON.stringify({id,op:'saveNote',args:{objectId:'race',text:id,expectedVersion:0}})});
 let r=await Promise.all([fetch(url+'/api/command',options('a')),fetch(url+'/api/command',options('b'))]);assert.deepEqual(r.map(x=>x.status).sort(),[200,409]);assert.equal(f.l.object('note','race').version,1)
});
test('stress: 300 ordered fixture events, paginated deltas converge with duplicate replay',t=>{
 let f=setup(t),p=new Projection();p.snapshot(f.l.snapshot(f.o));for(let i=0;i<300;i++)c(f,'note'+i,'saveNote',{objectId:'n'+i,text:'synthetic small note '+i});let count=0;while(p.cursor<300){const d=f.l.changes(f.o,p.stream,p.cursor);assert.ok(d.events.length<=100);assert.ok(p.delta(d));assert.ok(p.delta(d));count++}assert.equal(count,3);assert.equal(p.events.length,300);assert.equal(f.l.objects(f.o).length,300);assert.equal(f.l.objects(f.v).length,0)
});
test('virtual scheduler runs opted-in due tasks once, skips catch-up storms, stops and blocks disabled workflow',t=>{
 let now=10000,l=new VirtualEngine(':memory:',':memory:',()=>now);t.after(()=>l.close());let f={l,o:l.issue()};
 assert.throws(()=>c(f,'early','scheduleWorkflow',{workflowId:'W07',objectId:'s',nextAt:11000,intervalMs:1000}),{code:409});
 c(f,'enable','workflowToggle',{workflowId:'W07',enabled:true,expectedVersion:0});c(f,'schedule','scheduleWorkflow',{workflowId:'W07',objectId:'s',nextAt:11000,intervalMs:1000});
 assert.equal(l.tick().length,0);now=11000;assert.equal(l.tick().length,1);assert.equal(l.tick().length,0);now=21000;assert.equal(l.tick().length,1);assert.equal(l.object('schedule','s').body.nextAt,22000);
 c(f,'stop','stop');now=25000;assert.equal(l.tick().length,0);c(f,'resume','resume');c(f,'disable','workflowToggle',{workflowId:'W07',enabled:false,expectedVersion:1});assert.equal(l.tick().length,0);assert.equal(l.object('schedule','s').body.state,'BLOCKED_DISABLED_WORKFLOW');assert.equal(l.objects(f.o).filter(x=>x.type==='task').length,2)
});
