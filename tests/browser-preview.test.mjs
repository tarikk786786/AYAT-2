import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createServer} from 'node:http';
import {createHash} from 'node:crypto';
import {browserConfig,screenshotClip,decodeScreenshot,captureBrowser} from '../virtual/local-browser.mjs';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
const jpg=readFileSync(new URL('../fixtures/browser/frame-test.jpg',import.meta.url)),b64=jpg.toString('base64');
const metrics={cssVisualViewport:{pageX:30,pageY:120,clientWidth:1280,clientHeight:720}};
function frame(x){const b=Buffer.from(JSON.stringify(x));const h=b.length<126?Buffer.from([0x81,b.length]):Buffer.from([0x81,126,b.length>>8,b.length&255]);return Buffer.concat([h,b])}
export async function wsFixture(t,{hang=false,bad=false}={}){
 const seen=[],sockets=new Set();const server=createServer();
 server.on('upgrade',(req,socket)=>{
  assert.equal(req.url,'/devtools/page/OWNER_TAB');const key=req.headers['sec-websocket-key'];const accept=createHash('sha1').update(key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
  sockets.add(socket);socket.on('error',()=>{});socket.on('close',()=>sockets.delete(socket));
  socket.write('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: '+accept+'\r\n\r\n');
  let pending=Buffer.alloc(0);socket.on('data',chunk=>{pending=Buffer.concat([pending,chunk]);
   while(pending.length>=2){const opcode=pending[0]&15;let n=pending[1]&127,at=2;if(n===126){if(pending.length<4)return;n=pending.readUInt16BE(2);at=4}if(n===127){socket.destroy();return}const mask=!!(pending[1]&128);if(pending.length<at+(mask?4:0)+n)return;const start=at+(mask?4:0),b=Buffer.from(pending.subarray(start,start+n));if(mask)for(let i=0;i<n;i++)b[i]^=pending[at+i%4];pending=pending.subarray(start+n);
    if(opcode===8){socket.end(Buffer.from([0x88,0]));return}if(opcode!==1)continue;
    const x=JSON.parse(b.toString());seen.push(x);if(hang)continue;
    if(x.method==='Page.getLayoutMetrics')socket.write(frame({id:x.id,result:metrics}));
    else if(x.method==='Page.captureScreenshot')socket.write(frame({id:x.id,result:{data:bad?'not-a-jpeg':b64}}));
    else socket.write(frame({id:x.id,error:{code:-32601,message:'forbidden'}}))
   }
  })
 });await listen(server);t.after(()=>new Promise(r=>{for(const s of sockets)s.destroy();server.close(r)}));
 return {seen,config:browserConfig(server.address().port,'OWNER_TAB',{timeoutMs:1500}),server};
}
const wait=async fn=>{for(let i=0;i<200;i++){if(fn())return;await new Promise(r=>setTimeout(r,10))}throw Error('wait timeout')};
test('CDP configuration restricts explicit numeric loopback target and viewport bounds',()=>{for(const a of [[80,'tab'],[8080,'../browser'],['8080','tab'],[8080,'https://x']])assert.throws(()=>browserConfig(...a),{code:400});assert.deepEqual(screenshotClip(metrics),{x:30,y:120,width:960,height:540,scale:1});assert.throws(()=>screenshotClip({cssVisualViewport:{pageX:-1}}),{code:502})});
test('JPEG screenshot decoding validates base64 size signature and dimensions',()=>{const x=decodeScreenshot(b64);assert.equal(x.width,64);assert.equal(x.height,32);assert.deepEqual(x.bytes,jpg);for(const s of ['invalid','AAAA','a'.repeat(700004)])assert.throws(()=>decodeScreenshot(s),{code:502})});
test('real WebSocket CDP transport only asks viewport and bounded screenshot, no JS or navigation',async t=>{const f=await wsFixture(t),x=await captureBrowser(f.config);assert.deepEqual(x.bytes,jpg);assert.deepEqual(f.seen.map(m=>m.method),['Page.getLayoutMetrics','Page.captureScreenshot']);assert.equal(f.seen[1].params.captureBeyondViewport,false);assert.equal(f.seen[1].params.quality,60)});
test('real CDP WebSocket malformed screenshot and timeout fail closed',async t=>{const bad=await wsFixture(t,{bad:true});await assert.rejects(captureBrowser(bad.config),{code:502});const h=await wsFixture(t,{hang:true});await assert.rejects(captureBrowser(browserConfig(h.config.port,'OWNER_TAB',{timeoutMs:75})),{code:504})});
test('real WebSocket cancellation stops pending screenshot',async t=>{const f=await wsFixture(t,{hang:true}),a=new AbortController(),p=captureBrowser(f.config,a.signal),reject=assert.rejects(p,{code:409});await wait(()=>f.seen.length>0);a.abort();await reject});
function lab(t,config){let now=Date.now();const e=new VirtualEngine(':memory:',':memory:',()=>now,null,null,undefined,null,undefined,config);t.after(()=>e.close());const o=e.issue(),v=e.issue('viewer');return {e,o,v,advance:n=>now+=n}}
async function api(t,f){const s=virtualServer(f.e),url=await listen(s);t.after(()=>new Promise(r=>{s.closeAllConnections();s.close(r)}));return (epoch,token=f.o,consent='read-only-frame',signal)=>fetch(url+'/api/browser/frame',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-AYAT-Preview-Consent':consent},body:JSON.stringify({epoch}),signal})}
test('browser HTTP denies default, viewer, missing consent, stale lease and private mode before CDP',async t=>{const w=await wsFixture(t),f=lab(t,w.config),post=await api(t,f);assert.equal((await post(0)).status,409);const lease=f.e.command(f.o,'take','take');assert.equal((await post(lease.epoch,f.v)).status,403);assert.equal((await post(lease.epoch,f.o,'no')).status,403);assert.equal((await post(lease.epoch-1)).status,409);const p=f.e.command(f.o,'priv','privacy',{enabled:true});assert.equal((await post(p.epoch)).status,409);assert.equal(w.seen.length,0)});
test('authorized browser frame through actual HTTP and WS, no pixels in SQLite journal; rate and expiry fences',async t=>{const w=await wsFixture(t),f=lab(t,w.config),post=await api(t,f),lease=f.e.command(f.o,'t','take');const r=await post(lease.epoch);assert.equal(r.status,200);assert.equal(r.headers.get('Cache-Control'),'no-store');assert.equal(r.headers.get('Content-Type'),'image/jpeg');assert.deepEqual(Buffer.from(await r.arrayBuffer()),jpg);assert.ok(!JSON.stringify(f.e.overview(f.o)).includes(b64));assert.equal(f.e.overview(f.v).liveBrowser.enabled,false);assert.equal((await post(lease.epoch)).status,409);f.advance(31000);assert.equal((await post(lease.epoch)).status,409);assert.equal(f.e.overview(f.o).liveBrowser.eligible,false)});
test('privacy change during browser request cancels frame before it reaches owner',async t=>{const w=await wsFixture(t,{hang:true}),f=lab(t,w.config),lease=f.e.command(f.o,'t','take'),post=await api(t,f),p=post(lease.epoch);await wait(()=>w.seen.length>0);f.e.command(f.o,'p','privacy',{enabled:true});assert.equal((await p).status,409);assert.equal(f.e.frameJob,null)});
test('browser lease expiry during pending response fences it and new session never restores lease',async t=>{const w=await wsFixture(t,{hang:true}),f=lab(t,w.config),lease=f.e.command(f.o,'t','take'),post=await api(t,f),ac=new AbortController(),p=post(lease.epoch,f.o,'read-only-frame',ac.signal),rejected=assert.rejects(p);await wait(()=>w.seen.length>0);f.advance(31000);ac.abort();await rejected;await wait(()=>!f.e.frameJob);assert.equal(f.e.overview(f.o).liveBrowser.eligible,false);const dir=mkdtempSync(join(tmpdir(),'ayat-browser-restart-'));t.after(()=>rmSync(dir,{recursive:true,force:true}));let e=new VirtualEngine(join(dir,'j'),join(dir,'p'),()=>Date.now(),null,null,undefined,null,undefined,w.config);try{e.command(e.issue(),'take','take');e.close();e=null;e=new VirtualEngine(join(dir,'j'),join(dir,'p'));assert.equal(e.overview(e.issue()).liveBrowser.enabled,false)}finally{e?.close()}});
test('CDP WebSocket redirect is not followed to a different endpoint',async t=>{
 let redirects=0;const target=createServer();target.on('upgrade',(_q,s)=>{redirects++;s.destroy()});await listen(target);t.after(()=>new Promise(r=>target.close(r)));
 const redir=createServer();redir.on('upgrade',(_q,s)=>{s.end('HTTP/1.1 302 Found\r\nLocation: ws://127.0.0.1:'+target.address().port+'/devtools/page/other\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')});await listen(redir);t.after(()=>new Promise(r=>redir.close(r)));
 await assert.rejects(captureBrowser(browserConfig(redir.address().port,'OWNER_TAB',{timeoutMs:1000})),{code:502});assert.equal(redirects,0)
});
test('browser response arriving after lease expiry is denied even if the screenshot bytes are valid',async t=>{
 let socket,release;
 class Socket{listeners={};constructor(){socket=this;queueMicrotask(()=>this.emit('open',{}))}addEventListener(k,f){(this.listeners[k]??=[]).push(f)}emit(k,e){for(const f of this.listeners[k]??[])f(e)}send(raw){const x=JSON.parse(raw);if(x.id===1)queueMicrotask(()=>this.emit('message',{data:JSON.stringify({id:1,result:metrics})}));else release=()=>this.emit('message',{data:JSON.stringify({id:2,result:{data:b64}})})}close(){}}
 let now=Date.now();const e=new VirtualEngine(':memory:',':memory:',()=>now,null,null,undefined,null,undefined,browserConfig(8080,'OWNER_TAB'),()=>new Socket());t.after(()=>e.close());const owner=e.issue(),lease=e.command(owner,'take','take');
 const p=e.browserFrame(owner,lease.epoch),rejected=assert.rejects(p,{code:409});await wait(()=>typeof release==='function');now+=31000;release();await rejected;assert.ok(!e.snapshot(owner).events.some(x=>x.payload.kind==='LOCAL_BROWSER_PREVIEW'));assert.ok(socket)
});
