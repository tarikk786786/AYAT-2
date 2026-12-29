import {test} from 'node:test';
import assert from 'node:assert/strict';
import {existsSync,readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {synthesisConfig,synthesisInput,synthesize} from '../virtual/local-synthesis.mjs';
import {runDecoder,voiceConfig} from '../virtual/local-voice.mjs';
import {readWav,writeWav} from '../virtual/voice-pipeline.mjs';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
const fixturePath=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url)),wav=readFileSync(fixturePath);
const cfg=synthesisConfig(process.execPath,{timeoutMs:3000}),text='آج का plan बताओ';
const arg=(args,name)=>args[args.indexOf(name)+1];
const fixture=async(_,args,o)=>{
 assert.equal(readFileSync(arg(args,'-TextFile'),'utf8'),text);
 assert.equal(args.includes(text),false);
 await runDecoder(process.execPath,['-e','const fs=require("node:fs");fs.copyFileSync(process.argv[1],process.argv[2]);fs.writeFileSync(process.argv[3],JSON.stringify({gender:"Female",culture:process.argv[4]}))',fixturePath,arg(args,'-OutputFile'),arg(args,'-MetadataFile'),arg(args,'-Locale')],o)
};
function lab(t,runner=fixture,config=cfg){const e=new VirtualEngine(':memory:',':memory:',()=>Date.now(),null,voiceConfig(process.execPath,fixturePath),undefined,config,runner);const o=e.issue(),v=e.issue('viewer');t.after(()=>e.close());return {e,o,v}}
async function http(t,f){const s=virtualServer(f.e),url=await listen(s);t.after(()=>new Promise(r=>{s.closeAllConnections();s.close(r)}));return {url,post:(body={id:'voice',text,locale:'ur-IN'},token=f.o,consent='file-tts',signal)=>fetch(url+'/api/voice/synthesize',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-AYAT-Voice-Consent':consent},body:JSON.stringify(body),signal})}}
const wait=async(fn)=>{for(let i=0;i<250;i++){if(fn())return;await new Promise(r=>setTimeout(r,10))}throw Error('condition timeout')};
const pending=()=>{let start,dir;const entered=new Promise(r=>start=r);return {entered,get dir(){return dir},runner:async(_,a,o)=>{dir=o.cwd;start();await new Promise(r=>o.signal.addEventListener('abort',r,{once:true}))}}};
test('local synthesis requires exact local voice locale and bounded plain text',()=>{assert.equal(synthesisInput(' '+text+' ','ur-IN'),text);for(const [t,l] of [[text,'hinglish'],[text,'en-US'],['','hi-IN'],['x'.repeat(501),'hi-IN'],['x\0y','hi-IN']])assert.throws(()=>synthesisInput(t,l),{code:400});assert.throws(()=>synthesisConfig('https://example.invalid'),{code:400})});
test('actual synthesis file transport with spawned deterministic fixture rewrites bounded WAV and cleans directory',async()=>{let dir;const r=await synthesize(cfg,text,'ur-IN',null,async(b,a,o)=>{dir=o.cwd;await fixture(b,a,o)});assert.equal(r.locale,'ur-IN');assert.equal(r.gender,'Female');assert.equal(r.productionCertified,false);assert.ok(readWav(r.wav).durationMs>100);assert.equal(existsSync(dir),false)});
test('synthesis rejects wrong gender and locale, missing metadata, silence and malformed waveform',async()=>{for(const [meta,audio] of [[{gender:'Male',culture:'ur-IN'},wav],[{gender:'Female',culture:'en-IN'},wav],[null,wav],[{gender:'Female',culture:'ur-IN'},writeWav(new Int16Array(16000))],[{gender:'Female',culture:'ur-IN'},Buffer.alloc(20)]]){let dir;await assert.rejects(synthesize(cfg,text,'ur-IN',null,async(_,a,o)=>{dir=o.cwd;if(meta)await writeFile(arg(a,'-MetadataFile'),JSON.stringify(meta));await writeFile(arg(a,'-OutputFile'),audio)}),{code:502});assert.equal(existsSync(dir),false)}});
test('synthesis decoder failure has no wrong-voice fallback or provider-exception disclosure',async()=>{let calls=0;await assert.rejects(synthesize(cfg,text,'hi-IN',null,async()=>{calls++;throw Object.assign(Error('private engine error'),{code:502})}),e=>e.code===502&&!e.message.includes('private engine error'));assert.equal(calls,1)});
test('synthesis HTTP denies disabled, viewer, missing consent and extra request properties',async t=>{let n=0;const f=lab(t,()=>{n++},null),a=await http(t,f);assert.equal((await a.post()).status,409);assert.equal((await a.post(undefined,f.v)).status,403);const g=lab(t,()=>{n++}),b=await http(t,g);assert.equal((await b.post(undefined,g.o,'no')).status,403);assert.equal((await b.post({id:'wrong',text,locale:'ur-IN',voice:'male'})).status,400);assert.equal(n,0)});
test('synthesis HTTP exact female metadata and audio returned without text or waveform in events',async t=>{const f=lab(t),a=await http(t,f),r=await a.post();assert.equal(r.status,200);assert.equal(r.headers.get('X-AYAT-Voice-Locale'),'ur-IN');assert.equal(r.headers.get('X-AYAT-Voice-Gender'),'Female');assert.equal(r.headers.get('Cache-Control'),'no-store');assert.ok(readWav(Buffer.from(await r.arrayBuffer())).pcm.length>0);assert.equal(f.e.overview(f.o).femaleSpeech.state,'LOCAL_WAV_GENERATED_UNVERIFIED');assert.ok(!JSON.stringify(f.e.overview(f.o)).includes(text));assert.ok(!JSON.stringify(f.e.overview(f.v)).includes('LOCAL_FILE_TTS'));assert.equal((await a.post()).status,409)});
test('synthesis mutual compute exclusion, mute cancellation and temporary file cleanup',async t=>{const d=pending(),f=lab(t,d.runner),p=f.e.speakFile(f.o,'s',text,'ur-IN'),rejected=assert.rejects(p,{code:409});await d.entered;await assert.rejects(f.e.recognizeFile(f.o,'other','ur-IN',wav),{code:409});await assert.rejects(f.e.speakFile(f.o,'other',text,'ur-IN'),{code:409});f.e.command(f.o,'mute','voiceMute');await rejected;assert.equal(f.e.overview(f.o).femaleSpeech.state,'CANCELLED_MUTED');assert.equal(existsSync(d.dir),false)});
test('synthesis disconnect cancels active process and no late WAV is exposed',async t=>{const d=pending(),f=lab(t,d.runner),a=await http(t,f),ac=new AbortController(),p=a.post(undefined,f.o,'file-tts',ac.signal),rejected=assert.rejects(p);await d.entered;ac.abort();await rejected;await wait(()=>!f.e.ttsJob);assert.equal(f.e.overview(f.o).femaleSpeech.state,'CANCELLED_CLIENT');assert.equal(existsSync(d.dir),false)});
test('synthesis Stop and token revoke do not allow stale audio output',async t=>{for(const op of ['stop','revoke']){const d=pending(),f=lab(t,d.runner),p=f.e.speakFile(f.o,'v',text,'ur-IN'),rejected=assert.rejects(p,{code:409});await d.entered;if(op==='stop')f.e.command(f.o,'stop','stop');else f.e.revoke(f.o);await rejected;assert.equal(f.e.overview(f.e.issue()).femaleSpeech.state,op==='stop'?'CANCELLED_STOP':'CANCELLED_REVOKED');assert.equal(existsSync(d.dir),false)}});
test('synthesis restart never restores voice permission and records previously interrupted generation',t=>{const dir=mkdtempSync(join(tmpdir(),'ayat-tts-restart-'));t.after(()=>rmSync(dir,{recursive:true,force:true}));let e=new VirtualEngine(join(dir,'j'),join(dir,'p'),()=>Date.now(),null,null,undefined,cfg);try{e.ttsEvent('LOCAL_TTS_RUNNING');e.close();e=null;e=new VirtualEngine(join(dir,'j'),join(dir,'p'));const o=e.issue();assert.equal(e.overview(o).femaleSpeech.enabled,false);assert.equal(e.snapshot(o).events.filter(x=>x.payload.kind==='LOCAL_FILE_TTS').at(-1).payload.state,'CANCELLED_RESTART')}finally{e?.close()}});
test('non-Windows native SAPI launch is fail-closed; Windows source contains exact female check',()=>{const src=readFileSync(new URL('../host/windows-sapi-local.ps1',import.meta.url),'utf8');assert.match(src,/Gender\.ToString\(\) -cne 'Female'/);assert.match(src,/Culture\.Name -cne \$Locale/);if(process.platform!=='win32'){const r=spawnSync(process.execPath,[fileURLToPath(new URL('../virtual/main.mjs',import.meta.url)),'--owner-windows-tts',process.execPath],{encoding:'utf8'});assert.notEqual(r.status,0);assert.match(r.stderr,/Windows only/)}});
test('Rev22 stale conversation audio fence rejects delayed speech synthesis before dispatch',async t=>{
 let calls=0;const f=lab(t,async(...args)=>{calls++;return fixture(...args)}),a=await http(t,f);const fence=f.e.overview(f.o).audioFence;
 f.e.command(f.o,'mute','voiceMute');const r=await fetch(a.url+'/api/voice/synthesize',{method:'POST',headers:{Authorization:'Bearer '+f.o,'Content-Type':'application/json','X-AYAT-Voice-Consent':'file-tts','X-AYAT-Audio-Fence':fence},body:JSON.stringify({id:'stale',text,locale:'ur-IN'})});assert.equal(r.status,409);assert.equal(calls,0)
});
test('Rev23 exact named female selection refuses mismatched voice metadata without fallback',async()=>{
 const runner=async(_,a)=>{assert.equal(arg(a,'-VoiceName'),'Selected Female');await writeFile(arg(a,'-OutputFile'),wav);await writeFile(arg(a,'-MetadataFile'),JSON.stringify({gender:'Female',culture:'hi-IN',name:'Wrong Female'}))};
 await assert.rejects(synthesize(cfg,'नमस्ते','hi-IN',null,runner,'Selected Female'),{code:502})
});
test('Rev23 voice inventory HTTP owner consent validates female locale and no journal identity storage',async t=>{
 const f=lab(t,async(_,a)=>{assert.ok(a.some(x=>x.endsWith('windows-sapi-voices.ps1')));await writeFile(arg(a,'-OutputFile'),JSON.stringify([{name:'Fixture Female',locale:'ur-IN',gender:'Female'}]))}),a=await http(t,f);
 const post=(token,consent='voice-list')=>fetch(a.url+'/api/voice/voices',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-AYAT-Voice-Consent':consent},body:'{}'});
 assert.equal((await post(f.v)).status,403);assert.equal((await post(f.o,'no')).status,403);const r=await post(f.o);assert.equal(r.status,200);assert.deepEqual((await r.json()).voices,[{name:'Fixture Female',locale:'ur-IN'}]);assert.ok(!JSON.stringify(f.e.overview(f.o)).includes('Fixture Female'))
});
