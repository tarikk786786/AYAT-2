import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {LocalCapture,encodePCM} from '../virtual/mic-capture.mjs';
import {readWav} from '../virtual/voice-pipeline.mjs';
const wave=(n,rate=48000)=>Float32Array.from({length:n},(_,i)=>.25*Math.sin(i*2*Math.PI*440/rate));
function fixture(opts={}){
 let stopped=0,closed=0,module='',calls=0,clip=null,deadline,status=[];
 const track={stop:()=>stopped++},stream={getTracks:()=>[track],getAudioTracks:()=>[track]};
 const node={port:{close(){},onmessage:null},connect(){},disconnect(){}};
 const context={sampleRate:48000,async resume(){},audioWorklet:{async addModule(x){module=x}},createMediaStreamSource:()=>({connect(){},disconnect(){}}),destination:{},close(){closed++}};
 const capture=new LocalCapture({getStream:async()=>{calls++;return stream},createContext:()=>context,makeNode:()=>node,notify:x=>status.push(x.state),onClip:x=>clip=x,schedule:f=>{deadline=f;return 1},unschedule:()=>{},...opts});
 return {capture,node,track,stream,status,get calls(){return calls},get stopped(){return stopped},get closed(){return closed},get module(){return module},get clip(){return clip},expire:()=>deadline(),send:x=>node.port.onmessage?.({data:x})}
}
test('browser PCM encoding resamples 48 kHz and 8 kHz to real 16k mono WAV',()=>{for(const rate of [8000,16000,44100,48000,96000]){const out=readWav(Buffer.from(encodePCM([wave(rate,rate)],rate)));assert.equal(out.pcm.length,16000);assert.equal(out.durationMs,1000);assert.ok(out.pcm.some(n=>Math.abs(n)>5000))}});
test('recording WAV encoder blocks silence, invalid numbers, undersized and over-duration clips',()=>{for(const [chunks,r] of [[[new Float32Array(16000)],16000],[[Float32Array.of(NaN)],16000],[[wave(100)],48000],[[wave(16000*16)],16000],[[wave(16000)],100000]])assert.throws(()=>encodePCM(chunks,r))});
test('actual worklet source batches mono audio and outputs only zeros, never microphone monitoring',()=>{
 let Processor,posts=[];const ctx=vm.createContext({Float32Array,AudioWorkletProcessor:class{constructor(){this.port={postMessage:b=>posts.push(b)}}},registerProcessor:(name,c)=>{assert.equal(name,'ayat-capture');Processor=c}});
 new vm.Script(readFileSync(new URL('../virtual/capture-worklet.mjs',import.meta.url),'utf8')).runInContext(ctx);
 const w=new Processor(),out=new Float32Array(128).fill(1);for(let i=0;i<8;i++)assert.equal(w.process([[new Float32Array(128).fill(.25)]],[[out]]),true);
 assert.equal(posts.length,1);assert.equal(posts[0].length,1024);assert.ok(posts[0].every(x=>x===.25));assert.ok(out.every(x=>x===0))
});
test('browser recording explicit start then manual finish returns local clip and releases stream/context',async()=>{const f=fixture();assert.equal(f.calls,0);assert.equal(await f.capture.start(),true);assert.equal(f.module,'/capture-worklet.mjs');for(let i=0;i<8;i++)f.send(wave(1024));assert.equal(f.clip,null);assert.equal(f.capture.finish(),true);assert.ok(readWav(Buffer.from(f.clip)).pcm.length>1600);assert.equal(f.stopped,1);assert.equal(f.closed,1);assert.equal(f.capture.state,'CLIP_READY')});
test('energy endpoint finishes after speech-energy followed by quiet and no automatic upload',async()=>{const f=fixture();await f.capture.start();for(let i=0;i<25;i++)f.send(wave(1024));for(let i=0;i<45;i++)f.send(new Float32Array(1024));assert.equal(f.capture.state,'CLIP_READY');assert.ok(f.clip);assert.equal(f.stopped,1)});
test('recording duration watchdog releases resources and handles invalid short clip',async()=>{const f=fixture();await f.capture.start();f.send(wave(1024));f.expire();assert.equal(f.capture.state,'NO_VALID_CLIP');assert.equal(f.clip,null);assert.equal(f.stopped,1)});
test('late microphone grant after discard stops tracks, never initializes recording',async()=>{let grant;const f=fixture({getStream:()=>new Promise(r=>grant=r)});const pending=f.capture.start();f.capture.cancel();grant(f.stream);assert.equal(await pending,false);assert.equal(f.stopped,1);assert.equal(f.clip,null)});
test('microphone loss, denied permission and malformed worklet messages fail closed',async()=>{const f=fixture();await f.capture.start();f.track.onended();assert.equal(f.capture.state,'DEVICE_LOST');assert.equal(f.stopped,1);const g=fixture({getStream:async()=>{throw Error('denied')}});assert.equal(await g.capture.start(),false);assert.equal(g.capture.state,'BLOCKED_OR_DENIED');const h=fixture();await h.capture.start();h.send({bad:'data'});assert.equal(h.capture.state,'BLOCKED_CAPTURE');assert.equal(h.stopped,1)});
test('cancelled capture discards recorded samples and ignores stale worklet callback',async()=>{const f=fixture();await f.capture.start();const late=f.node.port.onmessage;f.send(wave(1024));f.capture.cancel();late({data:wave(1024)});assert.equal(f.capture.state,'IDLE');assert.equal(f.clip,null);assert.equal(f.capture.count,0);assert.equal(f.stopped,1)});
test('actual local server serves AudioWorklet asset and restricts frontend image source to local blobs',async t=>{
 const {VirtualEngine}=await import('../virtual/engine.mjs'),{virtualServer,listen}=await import('../virtual/full-http.mjs');const e=new VirtualEngine(),s=virtualServer(e),url=await listen(s);t.after(()=>new Promise(r=>{s.closeAllConnections();s.close(()=>{e.close();r()})}));
 const app=await fetch(url+'/'),csp=app.headers.get('Content-Security-Policy');assert.match(csp,/img-src blob:/);assert.match(csp,/script-src 'self'/);assert.ok(!csp.includes('unsafe-inline'));const worklet=await fetch(url+'/capture-worklet.mjs');assert.equal(worklet.status,200);assert.match(await worklet.text(),/registerProcessor\('ayat-capture'/)
});
test('Rev22 microphone permission or AudioContext initialization has a bounded startup and releases late tracks',async()=>{
 let grant;const f=fixture({getStream:()=>new Promise(r=>grant=r)});const pending=f.capture.start();f.expire();assert.equal(f.capture.state,'BLOCKED_OR_DENIED');grant(f.stream);assert.equal(await pending,false);assert.equal(f.stopped,1);assert.equal(f.clip,null)
});

test('Rev25 hands-free capture never submits quiet background noise as a speech turn',async()=>{
 const f=fixture();await f.capture.start({speechOnly:true});for(let i=0;i<100;i++)f.send(new Float32Array(1024).fill(.003));f.expire();assert.equal(f.capture.state,'NO_SPEECH');assert.equal(f.clip,null);assert.equal(f.stopped,1)
});
test('Rev25 hands-free capture keeps a real utterance and rejects an isolated click',async()=>{
 const quiet=new Float32Array(1024).fill(.003);const f=fixture();await f.capture.start({speechOnly:true});f.send(wave(1024));for(let i=0;i<60;i++)f.send(quiet);f.expire();assert.equal(f.capture.state,'NO_SPEECH');assert.equal(f.clip,null);
 const g=fixture();await g.capture.start({speechOnly:true});for(let i=0;i<10;i++)g.send(quiet);for(let i=0;i<18;i++)g.send(wave(1024));for(let i=0;i<45;i++)g.send(quiet);assert.equal(g.capture.state,'CLIP_READY');assert.ok(g.clip)
});
test('Rev25 mic errors expose a bounded actionable permission or device reason',async()=>{
 for(const [name,reason] of [['NotAllowedError','PERMISSION_DENIED'],['NotFoundError','DEVICE_NOT_FOUND'],['NotReadableError','DEVICE_BUSY'],['OverconstrainedError','DEVICE_CONSTRAINT']]){let report;const f=fixture({getStream:async()=>{throw Object.assign(Error('private device name'),{name})},notify:x=>report=x});await f.capture.start();assert.equal(report.state,'BLOCKED_OR_DENIED');assert.equal(report.reason,reason);assert.ok(!JSON.stringify(report).includes('private device name'))}
});

test('Rev26 short renewed speech after a near-endpoint pause resets the silence countdown',async()=>{
 const f=fixture(),quiet=new Float32Array(1024).fill(.003);await f.capture.start({speechOnly:true});
 for(let i=0;i<18;i++)f.send(wave(1024));
 for(let i=0;i<14;i++)f.send(quiet); // sample rate fixture determines the exact count below
 while(f.capture.state==='RECORDING'&&f.capture.quiet+1024<f.capture.rate*.9)f.send(quiet);
 assert.equal(f.capture.state,'RECORDING');
 f.send(wave(1024));f.send(quiet);
 assert.equal(f.capture.state,'RECORDING','renewed speech must reset trailing silence');
 for(let i=0;i<18;i++)f.send(wave(1024));for(let i=0;i<50;i++)f.send(quiet);
 assert.equal(f.capture.state,'CLIP_READY');assert.ok(f.clip)
});
