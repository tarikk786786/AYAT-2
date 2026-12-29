import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFileSync,mkdtempSync,rmSync,mkdirSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
import {routerConfig,discoverRouter,routerInfer} from '../virtual/online-router.mjs';
import {bootstrapGrant,desktopSession,openDesktop} from '../virtual/desktop-launch.mjs';
const key='test-router-key-not-real',alias='provider/free-model:free';
const reply=(r,x,status=200)=>{r.writeHead(status,{'Content-Type':'application/json'});r.end(JSON.stringify(x))};
async function lab(t,{handler,clock=Date.now,bootstrap=false,browserRunner}={}){
 let requests=[],remote=null;const model=createServer(async(q,r)=>{
  let b='';for await(const c of q)b+=c;
  requests.push({path:q.url,method:q.method,authorization:q.headers.authorization,body:b?JSON.parse(b):null});
  if(handler)return handler(q,r,requests.at(-1));
  if(q.headers.authorization!=='Bearer '+key)return reply(r,{secret:key},401);
  if(q.url==='/v1/models')return reply(r,{object:'list',data:[{id:alias},{id:'combo/free'},{id:alias},{id:'bad id'}]});
  if(q.url==='/v1/chat/completions'){remote=r;return reply(r,{model:'provider/actual',choices:[{finish_reason:'stop',message:{role:'assistant',content:'Namaste Tarik, fixture response'}}]})}
  reply(r,{},404)
 });await listen(model);const e=new VirtualEngine(':memory:',':memory:',clock,null,null,undefined,null,undefined,null,browserRunner),o=e.issue(),v=e.issue('viewer'),grant=bootstrap?bootstrapGrant(o,{clock}):null,s=virtualServer(e,{bootstrap:grant}),url=await listen(s);
 t.after(async()=>{await new Promise(r=>{s.closeAllConnections();s.close(r)});await new Promise(r=>{model.closeAllConnections();model.close(r)});e.close()});
 const post=(path,body={},token=o,headers={})=>fetch(url+path,{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-AYAT-Router-Consent':'owner-loopback','X-AYAT-Setup-Consent':'trusted-local',...headers},body:JSON.stringify(body)});
 return {e,o,v,url,post,grant,requests,port:model.address().port,overview:async token=>await(await fetch(url+'/api/overview',{headers:{Authorization:'Bearer '+(token??o)}})).json(),models:()=>post('/api/router/models',{port:model.address().port,key})}
}
async function connect(f){const r=await f.models();assert.equal(r.status,200);const a=await r.json();assert.ok(a.models.includes(alias));return f.post('/api/router/connect',{id:a.id,model:alias,approved:true})}
test('Rev23 online route is explicitly discovered and selected; plain text only follows exact loopback transport',async t=>{
 const f=await lab(t);assert.equal((await f.post('/api/inference',{id:'before',text:'hello'})).status,409);
 const d=await f.models();assert.equal(d.status,200);const x=await d.json();assert.deepEqual(x.models,['combo/free',alias]);assert.equal(f.requests.length,1);assert.equal(f.requests[0].method,'GET');assert.equal(f.requests[0].body,null);assert.equal((await f.overview()).inference.enabled,false);
 assert.equal((await f.post('/api/router/connect',{id:x.id,model:alias,approved:false})).status,403);
 assert.equal((await f.post('/api/router/connect',{id:x.id,model:'other',approved:true})).status,409);
 assert.equal((await f.post('/api/router/connect',{id:x.id,model:alias,approved:true})).status,200);
 const r=await f.post('/api/inference',{id:'talk',text:'آج क्या करना है?'});assert.equal(r.status,200);const out=await r.json();assert.equal(out.source,'OWNER_CONFIGURED_ONLINE_ROUTER');assert.equal(out.reportedModel,'provider/actual');assert.equal(out.modelAlias,alias);assert.equal(out.modelIdentityVerified,false);
 const body=f.requests.at(-1).body;assert.equal(body.model,alias);assert.equal(body.messages[1].content,'آج क्या करना है?');assert.equal(body.tools,undefined);assert.equal(body.stream,false);assert.equal(f.requests.at(-1).authorization,'Bearer '+key);
 const overview=await f.overview();assert.equal(overview.inference.mode,'online-router');assert.ok(!JSON.stringify(overview).includes(key));assert.ok(!JSON.stringify(overview).includes('آج क्या करना है?'));assert.ok(!JSON.stringify(overview).includes('fixture response'));assert.equal((await f.overview(f.v)).inference.enabled,false)
});
test('Rev23 router setup requires owner explicit consent valid loopback port and key; no unauthorized request',async t=>{
 const f=await lab(t);for(const [body,token,headers,status] of [[{port:f.port,key},f.v,{},403],[{port:f.port,key},f.o,{'X-AYAT-Router-Consent':'no'},403],[{port:'http://other',key},f.o,{},400],[{port:f.port,key:'bad\nkey'},f.o,{},400],[{port:f.port,key,host:'example.com'},f.o,{},400]])assert.equal((await f.post('/api/router/models',body,token,headers)).status,status);
 assert.equal(f.requests.length,0)
});
test('Rev23 wrong router key is rejected without leaking provider body or activating inference',async t=>{
 const f=await lab(t);const r=await f.post('/api/router/models',{port:f.port,key:'wrong-key'});assert.equal(r.status,403);assert.ok(!(await r.text()).includes(key));assert.equal((await f.overview()).inference.enabled,false)
});
test('Rev23 router catalog is principal-bound, expiring and one-time; stale approval cannot connect',async t=>{
 let now=100;const f=await lab(t,{clock:()=>now}),x=await(await f.models()).json();
 assert.equal((await f.post('/api/router/connect',{id:x.id,model:alias,approved:true},f.e.issue())).status,409);
 now+=120001;assert.equal((await f.post('/api/router/connect',{id:x.id,model:alias,approved:true})).status,409);
 assert.equal((await connect(f)).status,200);assert.equal((await f.post('/api/router/connect',{id:x.id,model:alias,approved:true})).status,409)
});
test('Rev23 disconnect and global Stop remove configured router and never silently fall back',async t=>{
 const f=await lab(t);assert.equal((await connect(f)).status,200);let fence=(await f.overview()).audioFence;
 assert.equal((await f.post('/api/router/disconnect')).status,200);assert.equal((await f.overview()).inference.enabled,false);assert.notEqual((await f.overview()).audioFence,fence);
 assert.equal((await f.post('/api/inference',{id:'no-fallback',text:'hello'})).status,409);
 assert.equal((await connect(f)).status,200);f.e.command(f.o,'stop','stop');f.e.command(f.o,'resume','resume');assert.equal((await f.overview()).inference.enabled,false);assert.equal(f.requests.filter(r=>r.method==='POST').length,0)
});
test('Rev23 pending online reply is cancelled by disconnect, no stale response or automatic retry',async t=>{
 let pending;const f=await lab(t,{handler(q,r){if(q.url==='/v1/models')return reply(r,{data:[{id:alias}]});pending=r}});
 assert.equal((await connect(f)).status,200);const p=f.post('/api/inference',{id:'voice',text:'hello'});
 for(let i=0;i<100&&!pending;i++)await new Promise(r=>setTimeout(r,5));assert.ok(pending);
 assert.equal((await f.post('/api/router/disconnect')).status,200);reply(pending,{model:alias,choices:[{finish_reason:'stop',message:{role:'assistant',content:'late'}}]});assert.equal((await p).status,409);assert.equal(f.requests.filter(r=>r.method==='POST').length,1)
});
test('Rev23 router redirects and model tool responses are blocked, no credentials or retry to another host',async t=>{
 let n=0;const f=await lab(t,{handler(q,r){n++;if(q.url==='/v1/models'){r.writeHead(302,{Location:'http://127.0.0.1:1/other'});r.end();return}reply(r,{model:alias,choices:[{finish_reason:'tool_calls',message:{role:'assistant',content:'do something',tool_calls:[{}]}}]})}});
 const c=routerConfig(f.port,key);await assert.rejects(discoverRouter(c),{code:502});assert.equal(n,1);await assert.rejects(routerInfer({...c,model:alias},'hello'),{code:502});assert.equal(n,2)
});
test('Rev23 owner desktop launch code is one-time, exact and time limited; no URL token reuse',async t=>{
 let now=0;const f=await lab(t,{clock:()=>now,bootstrap:true});
 const post=(code,consent='one-time')=>f.post('/api/session/bootstrap',{code},'',{'X-AYAT-Desktop-Launch':consent});
 assert.equal((await post(f.grant.code,'wrong')).status,403);assert.equal((await post('a'.repeat(64))).status,403);
 const r=await post(f.grant.code);assert.equal(r.status,200);assert.equal((await r.json()).ownerToken,f.o);assert.equal((await post(f.grant.code)).status,403);
 const grant=bootstrapGrant(f.o,{clock:()=>now});now=120000;assert.equal(grant.consume(grant.code),null)
});
test('Rev23 desktop workspace marker reuses its private session; browser app open uses argument array and isolated profile',()=>{
 const dir=mkdtempSync(join(tmpdir(),'ayat-desktop-'));try{const id=desktopSession(dir);assert.equal(desktopSession(dir),id);assert.equal(readFileSync(join(dir,'desktop-session.txt'),'utf8').trim(),id);let call,unref=0;
 const url='http://127.0.0.1:2345/#launch=one';assert.equal(openDesktop(url,dir,{platform:'win32',env:{ProgramFiles:'C:/Program Files'},exists:()=>true,launch:(p,a,o)=>{call={p,a,o};return {on(){},unref(){unref++}}}}),true);assert.ok(call.a.includes('--app='+url));assert.ok(call.a.some(a=>a.includes('desktop-browser-profile')));assert.equal(call.o.shell,false);assert.equal(unref,1);assert.equal(openDesktop(url,dir,{platform:'linux'}),false);
 }finally{rmSync(dir,{recursive:true,force:true})}
});
test('Rev23 browser UI setup discovers selected local page and requires explicit lease for real frame route',async t=>{
 const bytes=readFileSync(new URL('../fixtures/browser/frame-test.jpg',import.meta.url));const f=await lab(t,{handler(q,r){assert.equal(q.url,'/json/list');reply(r,[{type:'page',id:'TAB_A',title:'Owner page',url:'private-url'},{type:'worker',id:'OTHER',title:'not a page'}])},browserRunner:undefined});
 const d=await f.post('/api/browser/tabs',{port:f.port});assert.equal(d.status,200);const tabs=await d.json();assert.deepEqual(tabs.tabs,[{id:'TAB_A',title:'Owner page'}]);assert.ok(!JSON.stringify(tabs).includes('private-url'));
 assert.equal((await f.post('/api/browser/configure',{port:f.port,target:'TAB_A'},f.v)).status,403);
 assert.equal((await f.post('/api/browser/configure',{port:f.port,target:'TAB_A'})).status,200);let o=await f.overview();assert.equal(o.liveBrowser.enabled,true);assert.equal(o.liveBrowser.eligible,false);
 f.e.command(f.o,'lease','take');o=await f.overview();assert.equal(o.liveBrowser.eligible,true);assert.equal((await f.post('/api/browser/disconnect')).status,200);assert.equal((await f.overview()).liveBrowser.enabled,false)
});
test('Rev23 dynamic MCP setup uses existing trusted stdio fixture, no subprocess until discovery',async t=>{
 const f=await lab(t),entry=fileURLToPath(new URL('./fixtures/mcp-discovery-server.mjs',import.meta.url)),body={binary:process.execPath,entry,protocol:'2026-07-28',tool:'',trusted:true};
 assert.equal((await f.post('/api/mcp/configure',{...body,trusted:false})).status,403);assert.equal((await f.post('/api/mcp/configure',body,f.v)).status,403);assert.equal((await f.post('/api/mcp/configure',body)).status,200);
 let o=await f.overview();assert.equal(o.localMcp.enabled,true);assert.ok(!JSON.stringify(o).includes(entry));const r=await f.post('/api/mcp/discover',{id:'mcp-setup'},f.o,{'X-AYAT-Mcp-Consent':'discovery-only'});assert.equal(r.status,200);assert.deepEqual((await r.json()).names,['fixture.first','fixture.second']);
 assert.equal((await f.post('/api/mcp/disconnect')).status,200);assert.equal((await f.overview()).localMcp.enabled,false)
});
