import {test} from 'node:test';
import assert from 'node:assert/strict';
import {request} from 'node:http';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
import {Projection} from '../virtual/projection.mjs';

function setup(t,clock=()=>Date.now()){
 const l=new VirtualEngine(':memory:',':memory:',clock),o=l.issue(),a=l.issue('agent'),v=l.issue('viewer');
 t.after(()=>l.close());return {l,o,a,v,c:(id,op,args={})=>l.command(o,id,op,args)};
}
const propose=(f,id)=>f.c('p'+id,'propose',{effectId:id,capability:'fixture.mail',target:'test@example.invalid',body:'fixture only',cost:0});
const approve=(f,id)=>f.c('a'+id,'approve',{effectId:id,hash:propose(f,id).hash});
async function http(t){const f=setup(t),s=virtualServer(f.l),url=await listen(s);t.after(()=>new Promise(r=>s.close(r)));return {...f,url}}
function raw(url,path,headers,parts=[]){
 return new Promise((resolve,reject)=>{
  const req=request(new URL(path,url),{method:parts.length?'POST':'GET',headers},res=>{const chunks=[];res.on('data',c=>chunks.push(c));res.on('end',()=>resolve({status:res.statusCode,body:Buffer.concat(chunks).toString()}))});
  req.on('error',reject);req.flushHeaders();if(parts.length){req.write(parts[0]);setTimeout(()=>req.end(parts[1]),25)}else req.end();
 });
}
test('R01 global automation pause blocks due and manual workflow runs until explicit resume',t=>{
 let now=1000;const f=setup(t,()=>now);
 f.c('on','workflowToggle',{workflowId:'W07',enabled:true,expectedVersion:0});
 f.c('schedule','scheduleWorkflow',{workflowId:'W07',objectId:'s',nextAt:2000});
 f.c('pause','setting',{key:'automation.global_pause',value:true,expectedVersion:0});
 now=2000;assert.equal(f.l.tick().length,0);
 assert.throws(()=>f.c('manual','workflowRun',{workflowId:'W07',taskId:'t'}),{code:409});
 assert.equal(f.l.overview(f.o).automationPaused,true);
 f.c('unpause','setting',{key:'automation.global_pause',value:false,expectedVersion:1});
 assert.equal(f.l.tick().length,1);assert.equal(f.l.tick().length,0);
});
test('R02 malformed effect IDs and missing object targets are rejected as validation errors',t=>{
 const f=setup(t);
 assert.throws(()=>propose(f,'un dispatchable'),{code:400});
 for(const op of ['approve','reconcile','deleteNote','cancelSchedule'])assert.throws(()=>f.c('bad-'+op,op,{}),{code:400});
 assert.throws(()=>f.c('invalid command ID','chat',{objectId:'n',text:'test'}),{code:400});
 assert.equal(f.l.snapshot(f.o).highWater,0);
});
test('R03 external workflow cannot create an effect ID impossible to dispatch',t=>{
 const f=setup(t);f.c('on','workflowToggle',{workflowId:'W06',enabled:true,expectedVersion:0});
 assert.throws(()=>f.c('long','workflowRun',{workflowId:'W06',taskId:'x'.repeat(100)}),{code:400});
 assert.equal(f.l.db.prepare('SELECT COUNT(*) AS n FROM effects').get().n,0);
 assert.equal(f.l.objects(f.o).filter(x=>x.type==='task').length,0);
});
test('R04 disabled workflow cannot dispatch previously approved linked effect',t=>{
 const f=setup(t);f.c('on','workflowToggle',{workflowId:'W06',enabled:true,expectedVersion:0});
 f.c('run','workflowRun',{workflowId:'W06',taskId:'t'});let e=f.l.readEffect('effect-t');f.c('a','approve',{effectId:e.id,hash:e.hash});
 f.c('off','workflowToggle',{workflowId:'W06',enabled:false,expectedVersion:1});
 assert.throws(()=>f.c('d','dispatch',{effectId:e.id}),{code:409});
 assert.equal(f.l.provider.prepare('SELECT COUNT(*) AS n FROM receipts').get().n,0);
});
test('R05 ambiguous fixture dispatch with confirmed independent receipt reconciles without restart',t=>{
 const f=setup(t);approve(f,'e');assert.throws(()=>f.c('d','dispatch',{effectId:'e',failpoint:'afterProvider'}),{code:503});
 assert.equal(f.c('r','reconcile',{effectId:'e'}).state,'VERIFIED');assert.equal(f.l.provider.prepare('SELECT COUNT(*) AS n FROM receipts').get().n,1);
 assert.throws(()=>f.c('d2','dispatch',{effectId:'e'}),{code:409});
});
test('R06 ambiguous pre-provider dispatch stays unknown without restart or blind retry',t=>{
 const f=setup(t);approve(f,'e');assert.throws(()=>f.c('d','dispatch',{effectId:'e',failpoint:'afterPrepare'}),{code:503});
 assert.equal(f.c('r','reconcile',{effectId:'e'}).state,'UNKNOWN');assert.equal(f.l.readEffect('e').state,'UNKNOWN');
 assert.throws(()=>f.c('d2','dispatch',{effectId:'e'}),{code:409});assert.equal(f.l.provider.prepare('SELECT COUNT(*) AS n FROM receipts').get().n,0);
});
test('R07 private browser lease remains blocked across clean reopen, new owner can explicitly release',t=>{
 const dir=mkdtempSync(join(tmpdir(),'ayat-private-reopen-'));let l; t.after(()=>{l?.close();rmSync(dir,{recursive:true,force:true})});
 const j=join(dir,'j.db'),p=join(dir,'p.db');l=new VirtualEngine(j,p);let o=l.issue();
 l.command(o,'take','take');l.command(o,'private','privacy',{enabled:true});l.close();l=new VirtualEngine(j,p);o=l.issue();const viewer=l.issue('viewer');
 assert.throws(()=>l.publicFrame(viewer,l.browser.epoch),{code:403});
 assert.equal(l.command(o,'take2','take').state,'PRIVATE');const rel=l.command(o,'release','release');assert.equal(rel.state,'AGENT');
 assert.equal(l.publicFrame(viewer,rel.epoch).frame,'NO_PIXELS_CAPTURED');
});
test('R08 delta rejects changed payload with same sequence and event ID, duplicate ID on new sequence, and wrong envelope label',t=>{
 const f=setup(t);f.l.seed(f.o);const p=new Projection();p.snapshot(f.l.snapshot(f.o));
 const before=structuredClone(p.events),base={version:1,stream:p.stream,fixture:true,events:[]};
 const replay=structuredClone(p.events[0]);replay.payload.state='FORGED';
 assert.equal(p.delta({...base,events:[replay]}),false);assert.deepEqual(p.events,before);
 assert.equal(p.delta({...base,events:[{...p.events[0],seq:p.cursor+1}]}),false);
 assert.equal(p.delta({...base,fixture:false}),false);
});
test('R09 actual HTTP rejects wrong port in Host, absolute-form request target, and JSON lookalike media type',async t=>{
 const f=await http(t),headers={Authorization:'Bearer '+f.o};
 assert.equal((await raw(f.url,'/api/overview',{...headers,Host:'127.0.0.1:1'})).status,403);
 assert.equal((await new Promise((resolve,reject)=>{const req=request(f.url,{path:'http://external.example.invalid/api/overview',headers},r=>{r.resume();r.on('end',()=>resolve(r.statusCode))});req.on('error',reject);req.end()})),400);
 const r=await fetch(f.url+'/api/command',{method:'POST',headers:{...headers,'Content-Type':'application/json-malicious'},body:JSON.stringify({id:'r',op:'resume'})});
 assert.equal(r.status,415);
});
test('R10 actual HTTP preserves non-ASCII content split across transport chunks',async t=>{
 const f=await http(t),message='हिंदी اردو 🌙';
 const payload=Buffer.from(JSON.stringify({id:'note',op:'saveNote',args:{objectId:'n',text:message}}));
 const cut=payload.indexOf(Buffer.from('ह'))+1;
 const r=await raw(f.url,'/api/command',{Authorization:'Bearer '+f.o,'Content-Type':'application/json','Content-Length':payload.length},[payload.subarray(0,cut),payload.subarray(cut)]);
 assert.equal(r.status,200);assert.equal(f.l.object('note','n').body.text,message);
});
test('R14 disabled workflow invalidates old proposal even after re-enable, pause fences linked dispatch',t=>{
 const f=setup(t);f.c('on','workflowToggle',{workflowId:'W06',enabled:true,expectedVersion:0});f.c('run','workflowRun',{workflowId:'W06',taskId:'t'});
 let e=f.l.readEffect('effect-t');f.c('a','approve',{effectId:e.id,hash:e.hash});assert.equal(f.l.object('task','t').body.state,'APPROVED');
 f.c('pause','setting',{key:'automation.global_pause',value:true,expectedVersion:0});assert.throws(()=>f.c('paused-d','dispatch',{effectId:e.id}),{code:409});
 f.c('unpause','setting',{key:'automation.global_pause',value:false,expectedVersion:1});f.c('off','workflowToggle',{workflowId:'W06',enabled:false,expectedVersion:1});
 assert.equal(f.l.readEffect(e.id).state,'CANCELLED');assert.equal(f.l.object('task','t').body.state,'CANCELLED');
 f.c('on2','workflowToggle',{workflowId:'W06',enabled:true,expectedVersion:2});assert.throws(()=>f.c('resurrect','dispatch',{effectId:e.id}),{code:409});assert.equal(f.l.provider.prepare('SELECT COUNT(*) AS n FROM receipts').get().n,0);
});
test('R15 malformed UTF-8, oversized fixed and chunked JSON, viewer writes fail closed without mutations',async t=>{
 const f=await http(t),headers={Authorization:'Bearer '+f.o,'Content-Type':'application/json'};
 const invalid=Buffer.concat([Buffer.from('{"id":"bad","op":"chat","args":{"objectId":"n","text":"'),Buffer.from([0xc0,0x80]),Buffer.from('"}}')]);
 assert.equal((await raw(f.url,'/api/command',headers,[invalid.subarray(0,10),invalid.subarray(10)])).status,400);
 const large=Buffer.alloc(17000,0x20);
 assert.equal((await raw(f.url,'/api/command',{...headers,'Content-Length':large.length},[large.subarray(0,100),large.subarray(100)])).status,413);
 assert.equal((await raw(f.url,'/api/command',headers,[large.subarray(0,15000),large.subarray(15000)])).status,413);
 const r=await fetch(f.url+'/api/command',{method:'POST',headers:{...headers,Authorization:'Bearer '+f.v},body:JSON.stringify({id:'bad',op:'resume'})});assert.equal(r.status,403);
 assert.equal(f.l.snapshot(f.o).highWater,0);
});
