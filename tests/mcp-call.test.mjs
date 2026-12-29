import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,writeFileSync,rmSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import {mcpConfig,callArguments,callMcp} from '../virtual/local-mcp.mjs';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
const entry=fileURLToPath(new URL('./fixtures/mcp-readonly-server.mjs',import.meta.url));
const cfg=(protocol='2025-11-25',readOnlyTool='fixture.sum',script=entry)=>mcpConfig(process.execPath,script,protocol,{readOnlyTool,timeoutMs:3000});
function lab(t,c=cfg(),clock=()=>Date.now()){
 const e=new VirtualEngine(':memory:',':memory:',clock,null,null,undefined,null,undefined,null,undefined,c),o=e.issue(),v=e.issue('viewer');t.after(()=>e.close());return{e,o,v}
}
function alternate(t,transform){
 const dir=mkdtempSync(join(tmpdir(),'ayat-mcp-call-')),p=join(dir,'server.mjs');writeFileSync(p,transform(readFileSync(entry,'utf8')));t.after(()=>rmSync(dir,{recursive:true,force:true}));return p
}
async function http(t,f){
 const s=virtualServer(f.e),url=await listen(s);t.after(()=>new Promise(r=>{s.closeAllConnections();s.close(r)}));
 return (action,body,token=f.o,consent='one-time-readonly',signal)=>fetch(url+'/api/mcp/'+action,{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-AYAT-Mcp-Consent':consent},body:JSON.stringify(body),signal})
}
const args={a:7,b:8};
test('Rev18 explicit scalar MCP arguments reject unsafe keys nested values and oversize',()=>{
 for(const a of [[],null,{a:[]},{a:{}},{a:Infinity},{constructor:1},JSON.parse('{"__proto__":1}'),{a:'x'.repeat(1025)},Object.fromEntries(Array.from({length:17},(_,i)=>['a'+i,1]))])assert.throws(()=>callArguments(a),{code:400});
 assert.deepEqual({...callArguments(args)},args)
});
test('Rev18 real legacy and modern MCP subprocess executes only exact allowlisted calculator',async()=>{
 for(const protocol of ['2025-11-25','2026-07-28']){const x=await callMcp(cfg(protocol),undefined,'fixture.sum',args);assert.equal(x.text,'15');assert.equal(x.toolExecution,true);assert.equal(x.productionCertified,false)}
 assert.throws(()=>callMcp(cfg('2025-11-25',null),undefined,'fixture.sum',args),{code:403})
});
test('Rev18 MCP server schema rejects missing unknown out-of-range fractional and wrong typed args',async()=>{
 for(const a of [{a:1},{a:1,b:2,c:3},{a:10001,b:0},{a:1.2,b:2},{a:'1',b:2}])await assert.rejects(callMcp(cfg(),undefined,'fixture.sum',a),{code:400})
});
test('Rev18 MCP refuses tool metadata without explicit non-destructive and read-only hints',async t=>{
 const f=alternate(t,s=>s.replace('readOnlyHint:true','readOnlyHint:false'));
 await assert.rejects(callMcp(cfg('2025-11-25','fixture.sum',f),undefined,'fixture.sum',args),{code:403})
});
test('Rev18 MCP one-time confirmation binds owner ID exact hash and expiration; no replay',async t=>{
 let now=1000;const {e,o,v}=lab(t,cfg(),()=>now),second=e.issue();
 assert.throws(()=>e.stageMcp(v,'fixture.sum',args),{code:403});assert.throws(()=>e.stageMcp(o,'other',args),{code:403});
 let p=e.stageMcp(o,'fixture.sum',args);await assert.rejects(e.confirmMcp(second,p.id,p.hash),{code:409});await assert.rejects(e.confirmMcp(o,p.id,'wrong'),{code:409});
 now+=30000;await assert.rejects(e.confirmMcp(o,p.id,p.hash),{code:409});
 p=e.stageMcp(o,'fixture.sum',args);assert.equal((await e.confirmMcp(o,p.id,p.hash)).text,'15');await assert.rejects(e.confirmMcp(o,p.id,p.hash),{code:409})
});
test('Rev18 MCP approval is discarded on stop resume privacy revoke and explicit discard',async t=>{
 const {e,o}=lab(t);let p=e.stageMcp(o,'fixture.sum',args);e.command(o,'stop','stop');e.command(o,'resume','resume');await assert.rejects(e.confirmMcp(o,p.id,p.hash),{code:409});
 p=e.stageMcp(o,'fixture.sum',args);e.command(o,'take','take');e.command(o,'privacy','privacy',{enabled:true});await assert.rejects(e.confirmMcp(o,p.id,p.hash),{code:409});e.command(o,'privacy2','privacy',{enabled:false});
 p=e.stageMcp(o,'fixture.sum',args);e.discardMcp(o,p.id);await assert.rejects(e.confirmMcp(o,p.id,p.hash),{code:409});p=e.stageMcp(o,'fixture.sum',args);e.revoke(o);assert.equal(e.mcpStage,null)
});
test('Rev18 MCP HTTP requires owner consent review then exact confirmation and retains no arguments or result',async t=>{
 const f=lab(t),post=await http(t,f);assert.equal((await post('stage',{tool:'fixture.sum',args},f.v)).status,403);
 assert.equal((await post('stage',{tool:'fixture.sum',args},f.o,'none')).status,403);
 assert.equal((await post('confirm',{id:'fake',hash:'fake'})).status,409);
 const r=await post('stage',{tool:'fixture.sum',args});assert.equal(r.status,200);const p=await r.json();assert.equal((await post('confirm',{id:p.id,hash:p.hash,args})).status,400);
 const c=await post('confirm',{id:p.id,hash:p.hash});assert.equal(c.status,200);assert.equal((await c.json()).text,'15');
 assert.equal((await post('confirm',{id:p.id,hash:p.hash})).status,409);assert.equal(f.e.overview(f.v).localMcp.enabled,false);
 const journal=JSON.stringify(f.e.overview(f.o).events);assert.ok(!journal.includes('fixture.sum'));assert.ok(!journal.includes(p.hash));assert.ok(!journal.includes(p.id))
});
test('Rev18 MCP failure after dispatch is unknown and no replay or private response leakage',async t=>{
 const f=alternate(t,s=>s.replace("text:String(x.params.arguments.a+x.params.arguments.b)","text:'SECRET'.repeat(2000)"));
 const {e,o}=lab(t,cfg('2025-11-25','fixture.sum',f)),p=e.stageMcp(o,'fixture.sum',args);await assert.rejects(e.confirmMcp(o,p.id,p.hash),x=>x.code===502&&x.message.includes('unknown')&&!x.message.includes('SECRET'));await assert.rejects(e.confirmMcp(o,p.id,p.hash),{code:409})
});
test('Rev18 owner cancellation while local MCP call runs consumes approval and releases compute slot',async t=>{
 const f=alternate(t,s=>s.replace('respond({...(modern?{resultType:\'complete\'}:{}),content:',"await new Promise(r=>setTimeout(r,5000));respond({...(modern?{resultType:'complete'}:{}),content:"));
 const {e,o}=lab(t,cfg('2025-11-25','fixture.sum',f)),p=e.stageMcp(o,'fixture.sum',args),a=e.confirmMcp(o,p.id,p.hash),r=assert.rejects(a,{code:409});
 await new Promise(r=>setTimeout(r,100));e.command(o,'stop','stop');await r;assert.equal(e.mcpJob,null);e.command(o,'resume','resume');await assert.rejects(e.confirmMcp(o,p.id,p.hash),{code:409})
});
test('Rev18 competing exact confirmation requests execute only once',async t=>{
 const {e,o}=lab(t);const p=e.stageMcp(o,'fixture.sum',args);
 const results=await Promise.allSettled([e.confirmMcp(o,p.id,p.hash),e.confirmMcp(o,p.id,p.hash)]);
 assert.equal(results.filter(r=>r.status==='fulfilled').length,1);assert.equal(results.filter(r=>r.status==='rejected'&&r.reason.code===409).length,1)
});
test('Rev18 MCP tool schema rejects open additional properties before dispatch',async t=>{
 const f=alternate(t,s=>s.replace('additionalProperties:false','additionalProperties:true'));await assert.rejects(callMcp(cfg('2025-11-25','fixture.sum',f),undefined,'fixture.sum',args),{code:403})
});
test('Rev18 discovery-only configuration does not permit any staged call',t=>{
 const {e,o}=lab(t,cfg('2025-11-25',null));assert.throws(()=>e.stageMcp(o,'fixture.sum',args),{code:403})
});
