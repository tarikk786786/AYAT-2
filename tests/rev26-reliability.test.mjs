import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServer,request} from 'node:http';
import {readFileSync} from 'node:fs';
import {writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
import {voiceConfig} from '../virtual/local-voice.mjs';
import {synthesisConfig} from '../virtual/local-synthesis.mjs';
import {inferenceConfig} from '../virtual/local-inference.mjs';
import {mcpConfig} from '../virtual/local-mcp.mjs';

const path=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));
const wav=readFileSync(path);
const entry=fileURLToPath(new URL('./fixtures/mcp-readonly-server.mjs',import.meta.url));
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const wait=async predicate=>{for(let i=0;i<300;i++){if(predicate())return;await delay(10)}throw Error('condition timeout')};
function response(res,body){res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(body))}
async function lab(t,{holdRouter=false}={}){
 let decoderCalls=0,modelCalls=0,routerRequests=0,pendingRouter,probeId=0;
 const upstream=createServer(async(req,res)=>{
  if(req.url==='/v1/models'){
   routerRequests++;
   if(holdRouter){pendingRouter=res;return}
   return response(res,{data:[{id:'fixture-model'}]});
  }
  modelCalls++;for await(const _ of req){}
  response(res,{model:'fixture-model',choices:[{finish_reason:'stop',message:{role:'assistant',content:'fixture text'}}]});
 });
 await listen(upstream);
 const port=upstream.address().port;
 const e=new VirtualEngine(':memory:',':memory:',Date.now,inferenceConfig(port,'fixture-model',{timeoutMs:1000}),voiceConfig(process.execPath,path),async(_,a)=>{decoderCalls++;await writeFile(a.at(-1)+'.txt','fixture speech')},synthesisConfig(process.execPath,{timeoutMs:1000}),async()=>{throw Object.assign(Error('unexpected synthesis fixture'),{code:502})},null,undefined,mcpConfig(process.execPath,entry,'2025-11-25',{readOnlyTool:'fixture.sum',timeoutMs:1000}));
 const owner=e.issue(),viewer=e.issue('viewer'),server=virtualServer(e),url=await listen(server);
 const close=s=>new Promise(r=>{s.closeAllConnections();s.close(r)});
 t.after(async()=>{await close(server);await close(upstream);e.close()});
 const auth={Authorization:'Bearer '+owner};
 const post=(p,body,headers={})=>fetch(url+p,{method:'POST',headers:{...auth,'Content-Type':'application/json',...headers},body:JSON.stringify(body)});
 const upload=()=>fetch(url+'/api/voice/transcribe',{method:'POST',headers:{...auth,'Content-Type':'audio/wav','X-AYAT-Voice-Consent':'file-stt','X-AYAT-Language':'hi-IN','X-AYAT-Request-ID':'probe-'+(++probeId)},body:Buffer.alloc(100)});
 function slow(id,token=owner){
  const u=new URL(url);let req;
  const result=new Promise((resolve,reject)=>{
   req=request({hostname:u.hostname,port:u.port,path:'/api/voice/transcribe',method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'audio/wav','X-AYAT-Voice-Consent':'file-stt','X-AYAT-Language':'hi-IN','X-AYAT-Request-ID':id,'Content-Length':wav.length}},res=>{res.resume();res.on('end',()=>resolve(res.statusCode))});
   req.on('error',reject);req.write(wav.subarray(0,100));
  });
  result.catch(()=>{});t.after(()=>req.destroy());return {result,finish:()=>req.end(wav.subarray(100))};
 }
 async function reserved(){
  for(let i=0;i<100;i++){const r=await upload();await r.arrayBuffer();if(r.status===409)return}
  throw Error('upload not reserved');
 }
 return {e,owner,viewer,port,server,url,post,slow,reserved,get pendingRouter(){return pendingRouter},releaseRouter:()=>response(pendingRouter,{data:[{id:'fixture-model'}]}),get decoderCalls(){return decoderCalls},get modelCalls(){return modelCalls},get routerRequests(){return routerRequests}};
}

test('Rev26 router discovery excludes every competing local compute stage',async t=>{
 const f=await lab(t,{holdRouter:true});
 const staged=f.e.stageMcp(f.owner,'fixture.sum',{a:1,b:2});
 const discovery=f.e.routerModels(f.owner,f.port,'test-only-key');discovery.catch(()=>{});
 try{
  await wait(()=>f.pendingRouter);
  const tasks=[()=>f.e.recognizeFile(f.owner,'stt','hi-IN',wav),()=>f.e.speakFile(f.owner,'tts','hello','hi-IN'),()=>f.e.voiceInventory(f.owner),()=>f.e.inspectMcp(f.owner,'mcp'),()=>f.e.confirmMcp(f.owner,staged.id,staged.hash),()=>f.e.ask(f.owner,'ask','hello')];
  const results=[];for(const task of tasks)results.push((await Promise.allSettled([task()]))[0]);
  assert.ok(results.every(x=>x.status==='rejected'&&x.reason.code===409),JSON.stringify(results.map(x=>[x.status,x.reason?.code])));
  assert.equal(f.decoderCalls,0);assert.equal(f.modelCalls,0);
 }finally{if(f.pendingRouter)f.releaseRouter();await discovery}
 assert.equal(f.e.routerJob,null);
 assert.equal((await f.e.ask(f.owner,'after','hello')).answer,'fixture text');
});

test('Rev26 a partial HTTP speech upload reserves the unified compute slot before decoding',async t=>{
 const f=await lab(t),old=f.slow('upload');
 try{
  await f.reserved();
  const r=await f.post('/api/inference',{id:'blocked',text:'hello'});
  assert.equal(r.status,409);await r.arrayBuffer();
  const results=await Promise.allSettled([f.e.voiceInventory(f.owner),f.e.inspectMcp(f.owner,'blocked-mcp'),f.e.routerModels(f.owner,f.port,'test-only-key')]);
  assert.ok(results.every(x=>x.status==='rejected'&&x.reason.code===409));
  assert.equal(f.modelCalls,0);assert.equal(f.routerRequests,0);
 }finally{old.finish();await old.result}
 assert.equal(f.decoderCalls,1);
 assert.equal((await f.e.ask(f.owner,'after','hello')).answer,'fixture text');
});

test('Rev26 Stop and resume release a pending upload without letting old cleanup release a newer upload',async t=>{
 const f=await lab(t),old=f.slow('old');
 await f.reserved();
 f.e.command(f.owner,'stop','stop');f.e.command(f.owner,'resume','resume');
 // A fresh model request is allowed before the stale upload finishes.
 assert.equal((await f.e.ask(f.owner,'after-resume','hello')).answer,'fixture text');
 const next=f.slow('next');await wait(()=>f.e.voiceUpload?.id==='next');
 old.finish();assert.equal(await old.result,409);
 assert.equal((await f.post('/api/inference',{id:'still-busy',text:'hello'})).status,409);
 next.finish();assert.equal(await next.result,200);assert.equal(f.decoderCalls,1);
});

test('Rev26 revoking a partial upload owner frees the compute slot and denies the old body',async t=>{
 const f=await lab(t),old=f.slow('old-revoke');await f.reserved();f.e.revoke(f.owner);
 const next=f.e.issue();
 assert.equal((await f.e.ask(next,'new-owner','hello')).answer,'fixture text');
 old.finish();assert.equal(await old.result,409);assert.equal(f.decoderCalls,0);
});

test('Rev27 incomplete text HTTP request cannot start inference across Stop and Resume',async t=>{
 const f=await lab(t),body=JSON.stringify({id:'old-text',text:'stale request'});
 const arrival=new Promise(r=>f.server.once('request',r));const u=new URL(f.url);let req;
 const pending=new Promise((resolve,reject)=>{
  req=request({hostname:u.hostname,port:u.port,path:'/api/inference',method:'POST',headers:{Authorization:'Bearer '+f.owner,'Content-Type':'application/json','Content-Length':Buffer.byteLength(body)}},r=>{r.resume();r.on('end',()=>resolve(r.statusCode))});
  req.on('error',reject);req.write(body.slice(0,10));
 });pending.catch(()=>{});t.after(()=>req.destroy());await arrival;
 f.e.command(f.owner,'stop-before-body','stop');f.e.command(f.owner,'resume-before-body','resume');
 req.end(body.slice(10));assert.equal(await pending,409);assert.equal(f.modelCalls,0);
 assert.equal((await f.post('/api/inference',{id:'new-text',text:'fresh request'})).status,200);assert.equal(f.modelCalls,1);
});
