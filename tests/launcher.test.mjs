import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import {listen} from '../virtual/full-http.mjs';
import {mkdtempSync,rmSync,unlinkSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
const script=fileURLToPath(new URL('../virtual/main.mjs',import.meta.url));
function launch(cwd,args=[]){
 return new Promise((resolve,reject)=>{
  let child=spawn(process.execPath,[script,...args],{cwd,stdio:['ignore','pipe','pipe']}),out='',ready=false;
  const timeout=setTimeout(()=>{child.kill();reject(Error('Virtual launcher readiness timeout'))},4000);
  child.stdout.on('data',b=>{out+=b.toString();let url=out.match(/http:\/\/127\.0\.0\.1:\d+/)?.[0],token=out.match(/Owner fixture token: ([a-f0-9]{64})/)?.[1],id=out.match(/Session ID: ([a-f0-9-]{36})/)?.[1];if(url&&token&&id&&!ready){ready=true;clearTimeout(timeout);resolve({child,url,token,id,cwd})}});
  child.stderr.resume();child.on('error',e=>{clearTimeout(timeout);reject(e)});child.on('exit',code=>{clearTimeout(timeout);if(!ready)reject(Error('Virtual launcher exited before readiness: '+code))});
 })
}
async function stop(x){if(x.child.exitCode!==null)return;await new Promise(resolve=>{x.child.once('exit',resolve);x.child.kill('SIGTERM')});if(process.platform==='win32'&&x.cwd&&x.id){try{unlinkSync(join(x.cwd,'.ayat-virtual',x.id,'session.lock'))}catch{}}}
test('actual subprocess launcher: clean stop, same virtual session reopen, reject concurrent owner',async t=>{
 const cwd=mkdtempSync(join(tmpdir(),'ayat-launch-'));let a,b;t.after(async()=>{if(a)await stop(a);if(b)await stop(b);rmSync(cwd,{recursive:true,force:true})});
 a=await launch(cwd);const headers={Authorization:'Bearer '+a.token,'Content-Type':'application/json'};
 assert.equal((await fetch(a.url+'/api/command',{method:'POST',headers,body:JSON.stringify({id:'note',op:'saveNote',args:{objectId:'n',text:'restart proof'}})})).status,200);
 const copy=spawn(process.execPath,[script,'--resume',a.id],{cwd,stdio:'ignore'});const exit=await new Promise(resolve=>copy.once('exit',resolve));assert.notEqual(exit,0);
 let id=a.id,old=a.token;await stop(a);a=null;b=await launch(cwd,['--resume',id]);assert.notEqual(b.token,old);
 assert.equal((await fetch(b.url+'/api/overview',{headers:{Authorization:'Bearer '+old}})).status,403);
 const x=await(await fetch(b.url+'/api/overview',{headers:{Authorization:'Bearer '+b.token}})).json();assert.equal(x.objects.find(o=>o.id==='n').body.text,'restart proof');
});
test('R16 actual SIGKILL after independent fixture provider commit: restart, privacy fence, reconcile without duplicate',async t=>{
 const cwd=mkdtempSync(join(tmpdir(),'ayat-abrupt-'));let a,b;
 t.after(async()=>{if(a)await stop(a);if(b)await stop(b);rmSync(cwd,{recursive:true,force:true})});
 a=await launch(cwd);const post=async(x,id,op,args={})=>{const r=await fetch(x.url+'/api/command',{method:'POST',headers:{Authorization:'Bearer '+x.token,'Content-Type':'application/json'},body:JSON.stringify({id,op,args})});return {status:r.status,body:await r.json()}};
 const proposal=await post(a,'p','propose',{effectId:'e',capability:'fixture.mail',target:'test@example.invalid',body:'sample',cost:0});assert.equal(proposal.status,200);
 assert.equal((await post(a,'a','approve',{effectId:'e',hash:proposal.body.hash})).status,200);
 assert.equal((await post(a,'take','take')).status,200);assert.equal((await post(a,'privacy','privacy',{enabled:true})).status,200);
 assert.equal((await post(a,'d','dispatch',{effectId:'e',failpoint:'afterProvider'})).status,503);
 const id=a.id;await new Promise(resolve=>{a.child.once('exit',resolve);a.child.kill('SIGKILL')});assert.equal(a.child.signalCode,'SIGKILL');a=null;
 // Only remove the exact isolated test lock after observing its owner process exit.
 unlinkSync(join(cwd,'.ayat-virtual',id,'session.lock'));b=await launch(cwd,['--resume',id]);
 assert.equal((await post(b,'take2','take')).body.state,'PRIVATE');
 assert.equal((await post(b,'resent','dispatch',{effectId:'e'})).status,409);
 const r=await post(b,'reconcile','reconcile',{effectId:'e'});assert.equal(r.body.state,'VERIFIED');assert.equal(r.body.receipt.providerRef,'virtual:e');
 assert.equal((await post(b,'resent2','dispatch',{effectId:'e'})).status,409);
 const overview=await(await fetch(b.url+'/api/overview',{headers:{Authorization:'Bearer '+b.token}})).json();
 assert.equal(overview.effects.filter(e=>e.id==='e').length,1);assert.equal(overview.events.filter(e=>e.type==='effect.receipt'&&e.payload.effectId==='e').length,1);
});
test('actual local workspace process: arithmetic search reminder persistence and stop sample fence',async t=>{
 const cwd=mkdtempSync(join(tmpdir(),'ayat-local-launch-'));let a,b;
 t.after(async()=>{if(a)await stop(a);if(b)await stop(b);rmSync(cwd,{recursive:true,force:true})});
 const post=async(x,id,op,args={})=>{let r=await fetch(x.url+'/api/command',{method:'POST',headers:{Authorization:'Bearer '+x.token,'Content-Type':'application/json'},body:JSON.stringify({id,op,args})});return {status:r.status,body:await r.json()}};
 a=await launch(cwd);
 assert.equal((await post(a,'n','saveNote',{objectId:'n',text:'synthetic release note'})).status,200);
 assert.equal((await post(a,'c','localCommand',{text:'/calc 3*7'})).body.answer,'21');
 assert.equal((await post(a,'s','localCommand',{text:'/find release'})).body.matches,1);
 assert.equal((await post(a,'r','localCommand',{text:'/remind 10 release test',objectId:'r'})).body.state,'LOCAL_SCHEDULED');
 const id=a.id;await stop(a);a=null;b=await launch(cwd,['--resume',id]);
 const headers={Authorization:'Bearer '+b.token},overview=await(await fetch(b.url+'/api/overview',{headers})).json();
 assert.equal(overview.objects.find(o=>o.id==='r').body.state,'LOCAL_SCHEDULED');
 const unchanged=await(await fetch(b.url+'/api/overview?stream='+encodeURIComponent(overview.stream)+'&cursor='+overview.highWater,{headers})).json();assert.equal(unchanged.unchanged,true);
 assert.equal((await post(b,'x','cancelReminder',{objectId:'r',expectedVersion:1})).body.state,'LOCAL_CANCELLED');
 assert.equal((await fetch(b.url+'/api/voice/sample',{headers})).status,200);await post(b,'stop','stop');
 assert.equal((await fetch(b.url+'/api/voice/sample',{headers})).status,409);
});
test('actual subprocess local inference opt-in route and recovery restart retain no model authorization',async t=>{
 const cwd=mkdtempSync(join(tmpdir(),'ayat-model-launch-'));let a,b;let calls=0;
 const endpoint=createServer(async(q,r)=>{calls++;let text='';for await(const c of q)text+=c;const x=JSON.parse(text);assert.equal(x.messages[1].content,'test local adapter');r.writeHead(200,{'Content-Type':'application/json'});r.end(JSON.stringify({model:'ayat-local',choices:[{finish_reason:'stop',message:{role:'assistant',content:'loopback fixture result'}}]}))});
 await listen(endpoint);t.after(async()=>{if(a)await stop(a);if(b)await stop(b);await new Promise(r=>{endpoint.closeAllConnections();endpoint.close(r)});rmSync(cwd,{recursive:true,force:true})});
 a=await launch(cwd,['--owner-local-inference',String(endpoint.address().port),'ayat-local']);
 const post=(x,id,text)=>fetch(x.url+'/api/inference',{method:'POST',headers:{Authorization:'Bearer '+x.token,'Content-Type':'application/json'},body:JSON.stringify({id,text})});
 const first=await post(a,'ask','test local adapter');assert.equal(first.status,200);assert.equal((await first.json()).answer,'loopback fixture result');assert.equal(calls,1);const id=a.id;await stop(a);a=null;b=await launch(cwd,['--resume',id]);assert.equal((await post(b,'ask2','test local adapter')).status,409);assert.equal(calls,1);
});

test('actual local workspace process enables speech only by launch flag, wrong decoder fails closed and restart disables it',async t=>{
 const cwd=mkdtempSync(join(tmpdir(),'ayat-stt-launch-'));const file=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));let a,b;
 t.after(async()=>{if(a)await stop(a);if(b)await stop(b);rmSync(cwd,{recursive:true,force:true})});
 // Deliberately use the Node binary as a wrong executable, not a real speech recognizer.
 a=await launch(cwd,['--owner-local-stt',process.execPath,file]);
 const post=x=>fetch(x.url+'/api/voice/transcribe',{method:'POST',headers:{Authorization:'Bearer '+x.token,'Content-Type':'audio/wav','X-AYAT-Voice-Consent':'file-stt','X-AYAT-Language':'en-IN','X-AYAT-Request-ID':'test'},body:readFileSync(file)});
 assert.equal((await post(a)).status,502);let state=await(await fetch(a.url+'/api/overview',{headers:{Authorization:'Bearer '+a.token}})).json();assert.equal(state.fileSpeech.state,'LOCAL_STT_BLOCKED');assert.equal(state.fileSpeech.enabled,true);
 const id=a.id;await stop(a);a=null;b=await launch(cwd,['--resume',id]);assert.equal((await post(b)).status,409);state=await(await fetch(b.url+'/api/overview',{headers:{Authorization:'Bearer '+b.token}})).json();assert.equal(state.fileSpeech.enabled,false);assert.equal(state.femaleSpeech.enabled,false);
});

test('actual Rev17 process launches owner MCP discovery and browser option and restart disables both adapters',async t=>{
 const cwd=mkdtempSync(join(tmpdir(),'ayat-rev17-launch-'));let a,b;const entry=fileURLToPath(new URL('./fixtures/mcp-discovery-server.mjs',import.meta.url));
 t.after(async()=>{if(a)await stop(a);if(b)await stop(b);rmSync(cwd,{recursive:true,force:true})});
 a=await launch(cwd,['--owner-mcp',process.execPath,entry,'2026-07-28','--owner-browser-preview','9222','OWNER_TAB']);
 const overview=async x=>await(await fetch(x.url+'/api/overview',{headers:{Authorization:'Bearer '+x.token}})).json(),discover=x=>fetch(x.url+'/api/mcp/discover',{method:'POST',headers:{Authorization:'Bearer '+x.token,'Content-Type':'application/json','X-AYAT-MCP-Consent':'discovery-only'},body:JSON.stringify({id:'mcp'})});
 let o=await overview(a);assert.equal(o.liveBrowser.enabled,true);assert.equal(o.liveBrowser.eligible,false);assert.equal(o.localMcp.enabled,true);
 const r=await discover(a);assert.equal(r.status,200);assert.deepEqual((await r.json()).names,['fixture.first','fixture.second']);const id=a.id;await stop(a);a=null;b=await launch(cwd,['--resume',id]);o=await overview(b);assert.equal(o.liveBrowser.enabled,false);assert.equal(o.localMcp.enabled,false);assert.equal((await discover(b)).status,409)
});

test('Rev18 actual launch enables one reviewed MCP call, restart removes approval and opt-in',async t=>{
 const cwd=mkdtempSync(join(tmpdir(),'ayat-rev18-launch-'));let a,b;const entry=fileURLToPath(new URL('./fixtures/mcp-readonly-server.mjs',import.meta.url));
 t.after(async()=>{if(a)await stop(a);if(b)await stop(b);rmSync(cwd,{recursive:true,force:true})});
 a=await launch(cwd,['--owner-mcp',process.execPath,entry,'2026-07-28','--owner-mcp-readonly-tool','fixture.sum']);
 const post=(x,action,body)=>fetch(x.url+'/api/mcp/'+action,{method:'POST',headers:{Authorization:'Bearer '+x.token,'Content-Type':'application/json','X-AYAT-Mcp-Consent':'one-time-readonly'},body:JSON.stringify(body)});
 let p=await(await post(a,'stage',{tool:'fixture.sum',args:{a:2,b:3}})).json();
 const r=await post(a,'confirm',{id:p.id,hash:p.hash});assert.equal(r.status,200);assert.equal((await r.json()).text,'5');
 p=await(await post(a,'stage',{tool:'fixture.sum',args:{a:7,b:8}})).json();
 const id=a.id;await stop(a);a=null;b=await launch(cwd,['--resume',id]);
 assert.equal((await post(b,'confirm',{id:p.id,hash:p.hash})).status,409);assert.equal((await post(b,'stage',{tool:'fixture.sum',args:{a:2,b:3}})).status,403);
});
test('Rev23 actual desktop subprocess preserves notes across normal relaunch and rotates owner token',async t=>{
 const cwd=mkdtempSync(join(tmpdir(),'ayat-app-launch-'));let a,b;t.after(async()=>{if(a)await stop(a);if(b)await stop(b);try{rmSync(cwd,{recursive:true,force:true,maxRetries:8,retryDelay:100})}catch(e){if(process.platform!=='win32'||e.code!=='EPERM')throw e}});
 a=await launch(cwd,['--desktop']);
 const r=await fetch(a.url+'/api/command',{method:'POST',headers:{Authorization:'Bearer '+a.token,'Content-Type':'application/json'},body:JSON.stringify({id:'note',op:'saveNote',args:{objectId:'desktop-note',text:'desktop persistence fixture'}})});assert.equal(r.status,200);
 const old=a.token,id=a.id;await stop(a);a=null;b=await launch(cwd,['--desktop']);assert.equal(b.id,id);assert.notEqual(b.token,old);const o=await(await fetch(b.url+'/api/overview',{headers:{Authorization:'Bearer '+b.token}})).json();assert.equal(o.objects.find(x=>x.id==='desktop-note').body.text,'desktop persistence fixture');assert.equal(o.inference.enabled,false)
});
