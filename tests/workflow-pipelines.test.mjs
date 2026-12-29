import {test} from 'node:test';
import assert from 'node:assert/strict';
import {VirtualEngine,workflows} from '../virtual/engine.mjs';
// Run each catalog recipe end to end through scheduler, task and effect journal.
for(const w of workflows) test('P'+w.id.slice(1)+' scheduled pipeline: '+w.name,t=>{
 let now=1000;const l=new VirtualEngine(':memory:',':memory:',()=>now),o=l.issue(),viewer=l.issue('viewer');t.after(()=>l.close());
 const c=(id,op,args={})=>l.command(o,id,op,args);
 assert.throws(()=>c('early','scheduleWorkflow',{workflowId:w.id,objectId:'s',nextAt:1200}),{code:409});
 c('enable','workflowToggle',{workflowId:w.id,enabled:true,expectedVersion:0});
 c('schedule','scheduleWorkflow',{workflowId:w.id,objectId:'s',nextAt:1200});assert.equal(l.tick().length,0);now=1200;const tasks=l.tick();assert.equal(tasks.length,1);assert.equal(l.tick().length,0);
 const task=l.object('task',tasks[0].id);assert.equal(task.body.workflow,w.id);assert.equal(l.object('schedule','s').body.state,'VIRTUAL_COMPLETED');
 if(w.effect==='EXTERNAL_WRITE'){
  assert.equal(task.body.state,'AWAITING_APPROVAL');const e=l.readEffect(task.body.effectId);assert.throws(()=>c('unapproved','dispatch',{effectId:e.id}),{code:409});
  c('approve','approve',{effectId:e.id,hash:e.hash});assert.equal(c('dispatch','dispatch',{effectId:e.id}).state,'VERIFIED');
  assert.equal(l.object('task',task.id).body.state,'VIRTUAL_VERIFIED');assert.equal(l.provider.prepare('SELECT COUNT(*) n FROM receipts').get().n,1);
 }else{
  const expected=w.effect==='PROTECTED_CHANGE'?'STAGED_ONLY':w.effect==='STOP'?'NEEDS_EXPLICIT_STOP':w.gate==='M07'?'SOURCE_UNAVAILABLE':'VIRTUAL_COMPLETED';
  assert.equal(task.body.state,expected);assert.equal(l.provider.prepare('SELECT COUNT(*) n FROM receipts').get().n,0)
 }
 assert.ok(l.snapshot(o).events.some(e=>e.type==='task.changed'));assert.ok(l.overview(viewer).objects.some(x=>x.id===task.id));
 c('disable','workflowToggle',{workflowId:w.id,enabled:false,expectedVersion:1});assert.throws(()=>c('run-disabled','workflowRun',{workflowId:w.id,taskId:'disabled'}),{code:409});
});
