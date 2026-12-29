import {test} from 'node:test';
import assert from 'node:assert/strict';
import {request} from 'node:http';
import {once} from 'node:events';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function lab(t,options={}){
 const e=new VirtualEngine(),owner=e.issue(),viewer=e.issue('viewer'),agent=e.issue('agent'),server=virtualServer(e,options),url=await listen(server);
 t.after(async()=>{server.closeAllConnections();await new Promise(r=>server.close(r));e.close()});
 const post=(path,body,token=owner,headers={})=>fetch(url+path,{method:'POST',headers:{Authorization:'Bearer '+token,...(body===undefined?{}:{'Content-Type':'application/json'}),...headers},...(body===undefined?{}:{body:JSON.stringify(body)})});
 return {e,owner,viewer,agent,server,url,post}
}
async function slow(t,f,path,body,token=f.owner){
 const payload=Buffer.from(JSON.stringify(body)),u=new URL(f.url);let req;
 const started=once(f.server,'request');
 const result=new Promise(resolve=>{
  req=request({hostname:u.hostname,port:u.port,path,method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','Content-Length':payload.length}},res=>{res.resume();res.on('end',()=>resolve(res.statusCode));res.on('error',()=>resolve('closed'))});
  req.on('error',()=>resolve('closed'));req.write(payload.subarray(0,1));
 });
 t.after(()=>req.destroy());await started;
 return {result,finish:()=>req.end(payload.subarray(1)),close:()=>req.destroy()}
}
const note={id:'delayed',op:'saveNote',args:{objectId:'delayed-note',text:'must not cross stop'}};
test('Rev29 incomplete unauthorized JSON is rejected before body completion',async t=>{
 const f=await lab(t),s=await slow(t,f,'/api/command',note,f.viewer);
 const status=await Promise.race([s.result,wait(400).then(()=> 'waited for body')]);s.close();
 assert.equal(status,403);assert.equal(f.e.objects(f.owner).length,0)
});
test('Rev29 stale general command cannot cross Stop and Resume',async t=>{
 const f=await lab(t),s=await slow(t,f,'/api/command',note);
 f.e.command(f.owner,'stop-epoch','stop');f.e.command(f.owner,'resume-epoch','resume');s.finish();
 assert.equal(await s.result,409);assert.equal(f.e.object('note','delayed-note'),null)
});
test('Rev29 slow seed cannot cross Stop and Resume',async t=>{
 const f=await lab(t),s=await slow(t,f,'/api/seed',{});
 f.e.command(f.owner,'stop-seed','stop');f.e.command(f.owner,'resume-seed','resume');s.finish();
 assert.equal(await s.result,409);assert.equal(f.e.objects(f.owner).length,0)
});
test('Rev29 saturated JSON body readers still allow dedicated owner emergency stop',async t=>{
 const f=await lab(t,{jsonReaderLimit:2,bodyTimeoutMs:1000});
 const a=await slow(t,f,'/api/command',{...note,id:'a'}),b=await slow(t,f,'/api/command',{...note,id:'b'});
 const blocked=await f.post('/api/command',{...note,id:'c'});assert.equal(blocked.status,429);
 const viewer=await f.post('/api/control/stop',undefined,f.viewer,{'X-AYAT-Request-ID':'viewer-stop'});assert.equal(viewer.status,403);
 const stop=await f.post('/api/control/stop',undefined,f.owner,{'X-AYAT-Request-ID':'emergency'});assert.equal(stop.status,200);assert.equal(f.e.meta('stop'),'1');
 a.finish();b.finish();assert.deepEqual(await Promise.all([a.result,b.result]),[409,409]);assert.equal(f.e.objects(f.owner).length,0);
 const resume=await f.post('/api/command',{id:'resume',op:'resume'});assert.equal(resume.status,200)
});
test('Rev29 absolute body deadline releases a reader without waiting for inactivity',async t=>{
 const f=await lab(t,{jsonReaderLimit:1,bodyTimeoutMs:150}),s=await slow(t,f,'/api/command',note);
 const status=await Promise.race([s.result,wait(1000).then(()=> 'stuck')]);s.close();assert.ok([408,'closed'].includes(status),String(status));await wait(30);
 assert.equal((await f.post('/api/command',{...note,id:'fresh'})).status,200)
});
test('Rev29 old emergency stop receipt cannot report stopped after Resume',async t=>{
 const f=await lab(t),h={'X-AYAT-Request-ID':'once'};
 assert.equal((await f.post('/api/control/stop',undefined,f.owner,h)).status,200);
 f.e.command(f.owner,'resume-once','resume');
 assert.equal((await f.post('/api/control/stop',undefined,f.owner,h)).status,409);
 assert.equal(f.e.meta('stop'),'0');
 assert.equal((await f.post('/api/control/stop',{},f.owner,h)).status,400);
 assert.equal((await f.post('/api/control/stop',undefined,f.owner,{'X-AYAT-Request-ID':'again'})).status,200)
});
test('Rev29 body completion rechecks revoked owner authorization',async t=>{
 const f=await lab(t),s=await slow(t,f,'/api/command',note);
 f.e.revoke(f.owner);s.finish();assert.equal(await s.result,403);
 assert.equal(f.e.object('note','delayed-note'),null)
});
