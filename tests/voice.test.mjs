import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {VoicePipeline,voiceScenario,VOICE_FIXTURES,FRAME,ONSET,OFFSET,MAX_RECORD_FRAMES,RATE,rms,correlation,tone,silence,splitFrames,readWav,writeWav} from '../virtual/voice-pipeline.mjs';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
function session(){let now=0;const events=[],v=new VoicePipeline({emit:e=>events.push(e),clock:()=>now});return {v,events,advance:ms=>now+=ms}}
function record(v){v.start();for(let i=0;i<ONSET;i++)v.frame(tone());for(let i=0;i<OFFSET;i++)v.frame(silence());assert.equal(v.state,'TRANSCRIBING');return v.generation}
function transcript(v,g,lang='hi-IN',text='आज की योजना बताओ',confidence=.95){return v.transcriptReady(g,{text,language:lang,confidence,source:'FIXTURE_TRANSCRIPT'})}
function respond(v,g,lang='hi-IN'){return v.responseReady(g,{text:'Fixture reply',language:lang,source:'FIXTURE_RESPONSE'})}
function speaking(v,frames=12){const g=record(v);assert.ok(transcript(v,g));assert.ok(respond(v,g));assert.ok(v.audioReady(g,tone(220,3500,frames)));return g}
function engine(t){let l=new VirtualEngine();t.after(()=>l.close());const o=l.issue(),a=l.issue('agent'),view=l.issue('viewer');return {l,o,a,view,c:(id,op,args={})=>l.command(o,id,op,args)}}
test('V01 PCM WAV signed 16-bit roundtrip and 20ms frame sizing',()=>{
 const original=Int16Array.from([-32768,-1000,-1,0,1,1000,32767]);const result=readWav(writeWav(original));assert.deepEqual(result.pcm,original);assert.equal(result.rate,RATE);assert.equal(result.channels,1);const frames=splitFrames(original);assert.equal(frames.length,1);assert.equal(frames[0].length,FRAME);assert.equal(frames[0][6],32767);assert.equal(frames[0][7],0)
});
test('V02 WAV malformed headers, wrong format/rate/channels, truncated sizes and trailing data denied',()=>{
 const good=writeWav(tone());
 for(const mutate of [b=>b.write('RIFX'),b=>b.writeUInt16LE(3,20),b=>b.writeUInt16LE(2,22),b=>b.writeUInt32LE(48000,24),b=>b.writeUInt16LE(8,34),b=>b.writeUInt32LE(1,40),b=>b.writeUInt32LE(999999,40)]){
  const b=Buffer.from(good);mutate(b);assert.throws(()=>readWav(b),{code:400})
 }
 assert.throws(()=>readWav(good.subarray(0,-1)),{code:400});assert.throws(()=>readWav(Buffer.concat([good,Buffer.alloc(1)])),{code:400})
});
test('V03 RMS, echo correlation, and clipping-aware signed sample values are finite',()=>{
 assert.equal(rms(silence()),0);let a=tone(250,4000),b=tone(530,4000);assert.ok(rms(a)>2700&&rms(a)<2900);assert.equal(correlation(a,a),1);assert.ok(correlation(a,b)<.15);assert.equal(correlation(a,silence()),0);assert.throws(()=>rms(new Int16Array()),{code:400})
});
test('V04 default muted, no auto capture, and exact fixture wake consent including Hindi and Urdu',()=>{
 const {v}=session();for(let i=0;i<5;i++)v.frame(tone());assert.equal(v.state,'MUTED');v.start({wakeRequired:true});
 assert.equal(v.wake('Please Ayat listen'),false);for(let i=0;i<5;i++)v.frame(tone());assert.equal(v.state,'WAIT_WAKE');
 for(const word of ['Ayat','आयत','آیت']){v.start({wakeRequired:true});assert.equal(v.wake(word),true);assert.equal(v.state,'LISTENING')}
 assert.equal(v.status().capture,false)
});
test('V05 silence, low noise and short impulse do not start recording; sustained onset does',()=>{
 const {v}=session();v.start();for(let i=0;i<50;i++)v.frame(tone(200,200));assert.equal(v.state,'LISTENING');
 v.frame(tone());v.frame(silence());for(let i=0;i<ONSET-1;i++)v.frame(tone());assert.equal(v.state,'LISTENING');
 v.frame(tone());assert.equal(v.state,'RECORDING');
});
test('V06 end-of-utterance debounce and maximum recording duration are bounded',()=>{
 const {v}=session();v.start();for(let i=0;i<ONSET;i++)v.frame(tone());for(let i=0;i<OFFSET-1;i++)v.frame(silence());assert.equal(v.state,'RECORDING');
 v.frame(silence());assert.equal(v.state,'TRANSCRIBING');v.start();for(let i=0;i<MAX_RECORD_FRAMES;i++)v.frame(tone());assert.equal(v.state,'TRANSCRIBING');assert.match(v.lastReason,/maximum/)
});
test('V07 all four labelled language paths exercise complete pipeline and return to listening',()=>{
 for(const locale of Object.keys(VOICE_FIXTURES)){
  const states=[];const r=voiceScenario('normal',locale,e=>states.push(e.state));
  assert.deepEqual(states,['LISTENING','RECORDING','TRANSCRIBING','THINKING','SYNTHESIZING','SPEAKING','LISTENING']);assert.equal(r.state,'LISTENING');assert.equal(r.queuedSamples,0);assert.equal(r.realSTT,false);assert.equal(r.realTTS,false);
 }
});
test('V08 reject empty, low-confidence, nonfixture or invalid-language transcription',()=>{
 const {v}=session();let g=record(v);assert.equal(transcript(v,g,'hi-IN','',.95),false);assert.equal(v.state,'LISTENING');
 g=record(v);assert.equal(transcript(v,g,'hi-IN','ambiguous',.2),false);assert.equal(v.state,'LISTENING');
 g=record(v);assert.throws(()=>transcript(v,g,'ar-SA'),{code:400});assert.throws(()=>v.transcriptReady(g,{text:'x',language:'hi-IN',confidence:.9,source:'LIVE'}),{code:400});assert.equal(v.state,'TRANSCRIBING');
});
test('V09 keep Hindi/Urdu/Hinglish/English routing labels without silently changing language',()=>{
 const {v}=session();for(const f of Object.values(VOICE_FIXTURES)){const g=record(v);assert.ok(transcript(v,g,f.language,f.text));assert.equal(v.transcript,f.text);assert.throws(()=>respond(v,g,f.language==='en-IN'?'hi-IN':'en-IN'),{code:400});assert.ok(v.responseReady(g,{text:f.response,language:f.language,source:'FIXTURE_RESPONSE'}));assert.equal(v.response,f.response)}
});
test('V10 stale or duplicate transcript/model/synthesis callbacks cannot advance new generation',()=>{
 const {v}=session();let g=record(v);assert.ok(transcript(v,g));assert.equal(transcript(v,g),false);assert.ok(respond(v,g));assert.equal(respond(v,g),false);
 v.mute();let n=record(v);assert.notEqual(n,g);assert.equal(transcript(v,g),false);assert.ok(transcript(v,n));assert.equal(respond(v,g),false);assert.ok(respond(v,n));assert.equal(v.audioReady(g,tone()),false);assert.ok(v.audioReady(n,tone()));assert.equal(v.audioReady(n,tone()),false)
});
test('V11 silent, malformed and oversized TTS PCM cannot be queued',()=>{
 const {v}=session();let g=record(v);transcript(v,g);respond(v,g);
 for(const x of [null,new Int16Array(),silence(),new Int16Array(RATE*21)])assert.throws(()=>v.audioReady(g,x),{code:400});
 assert.equal(v.state,'SYNTHESIZING');assert.ok(v.audioReady(g,tone()));
});
test('V12 PCM playback dequeue preserves sample count, pads final partial frame and restores listening',()=>{
 const {v}=session();let g=record(v);transcript(v,g);respond(v,g);let out=tone(215,3000,2).slice(0,FRAME+10);v.audioReady(g,out);
 let a=v.outputFrame(g),b=v.outputFrame(g);assert.deepEqual(a,out.slice(0,FRAME));assert.deepEqual(b.slice(0,10),out.slice(FRAME));assert.ok(b.slice(10).every(n=>n===0));assert.equal(v.outputFrame(g),null);assert.equal(v.state,'LISTENING');assert.equal(v.status().queuedSamples,0)
});
test('V13 correlated and attenuated speaker echo does not interrupt, even over prolonged frames',()=>{
 const {v}=session();const g=speaking(v);const ref=v.outputFrame(g);for(let i=0;i<50;i++){const echo=Int16Array.from(ref,n=>Math.trunc(n*.65));v.frame(echo,ref)}assert.equal(v.state,'SPEAKING');assert.equal(v.generation,g);
});
test('V14 true independent synthetic barge-in fences old playback in exactly three 20ms frames',()=>{
 const {v,events}=session();const g=speaking(v);const ref=v.outputFrame(g);for(let i=0;i<ONSET-1;i++){v.frame(tone(530,6000),ref);assert.equal(v.state,'SPEAKING')};v.frame(tone(530,6000),ref);
 assert.equal(v.state,'RECORDING');assert.notEqual(v.generation,g);assert.equal(v.outputFrame(g),null);assert.equal(v.status().queuedSamples,0);assert.ok(events.some(e=>e.state==='INTERRUPTING'));
});
test('V15 speech after interruption begins new fixture response and returns to listening',()=>{
 const states=[];const r=voiceScenario('barge-in','hinglish',e=>states.push(e.state));assert.equal(states.filter(x=>x==='SPEAKING').length,2);assert.equal(states.filter(x=>x==='INTERRUPTING').length,1);assert.equal(r.state,'LISTENING')
});
test('V16 mute clears playback, response and transcript immediately; no auto re-arm',()=>{
 const {v}=session();const g=speaking(v);v.mute();assert.equal(v.state,'MUTED');assert.equal(v.outputFrame(g),null);assert.equal(v.transcript,null);assert.equal(v.response,null);assert.equal(v.status().queuedSamples,0);for(let i=0;i<ONSET+4;i++)v.frame(tone());assert.equal(v.state,'MUTED')
});
test('V17 STT/model/TTS failure explicitly returns to listening, no fake speech emitted',()=>{
 for(const s of ['stt-error','model-error','tts-error']){const events=[];const r=voiceScenario(s,'urdu',e=>events.push(e));assert.equal(r.state,'LISTENING');assert.ok(!events.some(e=>e.state==='SPEAKING'));assert.match(r.reason,/UNAVAILABLE/)}
});
test('V18 STT, model, synthesis and playback deadlines expire; stale completions ignored',()=>{
 const {v,advance}=session();let g=record(v);advance(5001);assert.equal(transcript(v,g),false);assert.match(v.lastReason,/timeout/);g=record(v);transcript(v,g);advance(10001);assert.equal(respond(v,g),false);
 g=record(v);transcript(v,g);respond(v,g);advance(10001);assert.equal(v.audioReady(g,tone()),false);g=speaking(v,1);advance(5021);assert.equal(v.outputFrame(g),null);assert.equal(v.state,'LISTENING')
});
test('V19 simulated device loss is fail-closed muted and requires explicit new start',()=>{
 const {v}=session();const g=speaking(v);assert.ok(v.failure(g,'DEVICE_LOST'));assert.equal(v.state,'MUTED');assert.equal(v.outputFrame(g),null);for(let i=0;i<10;i++)v.frame(tone());assert.equal(v.state,'MUTED')
});
test('V20 malformed PCM frames and invalid scenario cannot mutate pipeline',()=>{
 const {v}=session();v.start();assert.throws(()=>v.frame(new Int16Array(319)),{code:400});assert.throws(()=>v.frame(tone(),new Int16Array(1)),{code:400});assert.equal(v.state,'LISTENING');assert.throws(()=>voiceScenario('arbitrary','hindi'),{code:400});assert.throws(()=>voiceScenario('normal','unknown'),{code:400})
});
test('V21 actual unified engine voice journal has truthful labels, no transcript or PCM exposure, viewer denied',t=>{
 const f=engine(t);assert.equal(f.l.overview(f.o).voice.state,'MUTED');const r=f.c('v1','voiceFixture',{scenario:'normal',language:'hindi'});
 assert.equal(r.state,'LISTENING');const events=f.l.snapshot(f.o).events.filter(x=>x.type==='voice.state');assert.equal(events.length,7);
 for(const e of events){assert.equal(e.payload.fixtureRunId,r.fixtureRunId);assert.equal(e.payload.capture,false);assert.equal(e.payload.playback,false);assert.equal(e.payload.realSTT,false);assert.equal(e.payload.realTTS,false)}
 assert.ok(!JSON.stringify(events).includes(VOICE_FIXTURES.hindi.text));assert.ok(!JSON.stringify(events).includes(VOICE_FIXTURES.hindi.response));assert.equal(f.l.snapshot(f.view).events.length,0);
 for(const tok of [f.a,f.view])assert.throws(()=>f.l.command(tok,'bad','voiceFixture',{scenario:'normal',language:'hindi'}),{code:403})
});
test('V22 duplicate voice command is idempotent and separate runs uniquely correlated',t=>{
 const f=engine(t);const a={scenario:'normal',language:'hindi'};const r=f.c('v1','voiceFixture',a),n=f.l.snapshot(f.o).highWater;assert.deepEqual(f.c('v1','voiceFixture',a),r);assert.equal(f.l.snapshot(f.o).highWater,n);assert.notEqual(f.c('v2','voiceFixture',a).fixtureRunId,r.fixtureRunId)
});
test('V23 global Stop blocks scenarios; Resume does not automatically re-arm',t=>{
 const f=engine(t);f.c('v1','voiceFixture',{scenario:'normal',language:'hindi'});f.c('stop','stop');assert.equal(f.l.overview(f.o).voice.state,'MUTED');assert.throws(()=>f.c('bad','voiceFixture',{scenario:'normal',language:'hindi'}),{code:409});f.c('resume','resume');assert.equal(f.l.overview(f.o).voice.state,'MUTED');
});
test('V24 actual SQLite reopen never restores listening state; historical voice events remain',t=>{
 const dir=mkdtempSync(join(tmpdir(),'ayat-voice-reopen-'));let l;t.after(()=>{l?.close();rmSync(dir,{recursive:true,force:true})});
 l=new VirtualEngine(join(dir,'j.db'),join(dir,'p.db'));let o=l.issue();l.command(o,'v1','voiceFixture',{scenario:'normal',language:'hindi'});assert.equal(l.overview(o).voice.state,'LISTENING');l.close();l=new VirtualEngine(join(dir,'j.db'),join(dir,'p.db'));o=l.issue();assert.equal(l.overview(o).voice.state,'MUTED');assert.equal(l.snapshot(o).events.filter(e=>e.type==='voice.state').at(-1).payload.reason,'restart cleared fixture consent')
});
test('V25 voice command over actual HTTP returns journal readback; unauthorized commands denied',async t=>{
 const f=engine(t),s=virtualServer(f.l),url=await listen(s);t.after(()=>new Promise(r=>s.close(r)));const opts=token=>({method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify({id:'v1',op:'voiceFixture',args:{scenario:'barge-in',language:'hinglish'}})});
 assert.equal((await fetch(url+'/api/command',opts(f.view))).status,403);const r=await fetch(url+'/api/command',opts(f.o));assert.equal(r.status,200);assert.equal((await r.json()).state,'LISTENING');const data=await(await fetch(url+'/api/overview',{headers:{Authorization:'Bearer '+f.o}})).json();assert.ok(data.events.some(e=>e.payload.state==='INTERRUPTING'));assert.equal(data.voice.capture,false)
});
test('V27 conversational 180ms internal pause must not end a recording',()=>{
 const {v}=session();v.start();for(let i=0;i<ONSET;i++)v.frame(tone());for(let i=0;i<9;i++)v.frame(silence());assert.equal(v.state,'RECORDING');
 v.frame(tone());for(let i=0;i<OFFSET;i++)v.frame(silence());assert.equal(v.state,'TRANSCRIBING')
});
const actualSpeech=()=>readWav(readFileSync(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url)));
function segment(pcm){
 const {v}=session();let end=null;v.start();const frames=splitFrames(pcm);for(let i=0;i<frames.length;i++){v.frame(frames[i]);if(v.state==='TRANSCRIBING'&&end===null)end=i}
 for(let i=0;i<OFFSET+5;i++){v.frame(silence());if(v.state==='TRANSCRIBING'&&end===null)end=frames.length+i}
 return {end,last:frames.findLastIndex(f=>rms(f)>=550),state:v.state}
}
test('V28 actual offline SLT speech waveform no longer terminates before final speech energy',()=>{
 const wav=actualSpeech();assert.equal(wav.rate,16000);assert.ok(wav.durationMs>5000);const s=segment(wav.pcm);assert.equal(s.state,'TRANSCRIBING');assert.ok(s.end>s.last,'endpoint '+s.end+' preceded last speech-energy frame '+s.last)
});
test('V29 actual speech PCM queue, correlated echo and independent interruption use same playback path',()=>{
 const {v}=session();const g=record(v);transcript(v,g,'en-IN','fixture text, not actual recognition');respond(v,g,'en-IN');v.audioReady(g,actualSpeech().pcm);let out;
 for(let i=0;i<100;i++){out=v.outputFrame(g);if(out&&rms(out)>900)break}
 assert.ok(out&&rms(out)>900);for(let i=0;i<10;i++)v.frame(out,out);assert.equal(v.state,'SPEAKING');for(let i=0;i<ONSET;i++)v.frame(tone(530,6000),out);
 assert.equal(v.state,'RECORDING');assert.equal(v.outputFrame(g),null);assert.equal(v.status().queuedSamples,0)
});
test('V30 actual speech with moderate attenuation and deterministic low noise remains one energy segment',()=>{
 const pcm=actualSpeech().pcm;const variant=Int16Array.from(pcm,(n,i)=>Math.round(n*.6)+((i*73)%201)-100);const s=segment(variant);assert.equal(s.state,'TRANSCRIBING');assert.ok(s.end>s.last,'attenuated speech endpoint cut early')
});
test('V31 actual segmented PCM includes bounded pre-roll, spoken frames and end silence',()=>{
 const {v}=session();v.start();for(let i=0;i<15;i++)v.frame(silence());for(let i=0;i<ONSET;i++)v.frame(tone());for(let i=0;i<OFFSET;i++)v.frame(silence());
 const g=v.generation,pcm=v.utterancePCM(g);assert.equal(pcm.length,(8+OFFSET)*FRAME);assert.ok(pcm.slice(0,5*FRAME).every(n=>n===0));assert.ok(rms(pcm.slice(5*FRAME,8*FRAME))>1000);assert.equal(v.utterancePCM(g-1),null);
});
test('V32 utterance PCM is cleared after labelled transcription, timeout, mute and restart',()=>{
 const {v,advance}=session();let g=record(v);assert.ok(v.utterancePCM(g).length);assert.ok(transcript(v,g));assert.equal(v.utterancePCM(g),null);assert.equal(v.inputFrames.length,0);
 g=record(v);advance(5001);assert.equal(v.utterancePCM(g),null);assert.equal(v.inputFrames.length,0);
 g=record(v);v.mute();assert.equal(v.utterancePCM(g),null);assert.equal(v.inputFrames.length,0)
});
test('V33 interruption capture contains independent onset, not the correlated playback reference',()=>{
 const {v}=session();const g=speaking(v);const ref=v.outputFrame(g);for(let i=0;i<9;i++)v.frame(ref,ref);const independent=tone(530,6000);for(let i=0;i<ONSET;i++)v.frame(independent,ref);for(let i=0;i<OFFSET;i++)v.frame(silence());
 const pcm=v.utterancePCM(v.generation);assert.equal(pcm.length,(ONSET+OFFSET)*FRAME);assert.deepEqual(pcm.slice(0,FRAME),independent);assert.equal(v.outputFrame(g),null)
});
test('V34 bounded PCM buffer cannot grow beyond 15 seconds of fixture recording',()=>{
 const {v}=session();v.start();for(let i=0;i<MAX_RECORD_FRAMES+30;i++)v.frame(tone());assert.equal(v.state,'TRANSCRIBING');assert.ok(v.utterancePCM(v.generation).length<=MAX_RECORD_FRAMES*FRAME)
});
test('V35 short delayed attenuated playback echo must not trigger barge-in',()=>{
 const {v}=session();const g=speaking(v);const ref=v.outputFrame(g),echo=new Int16Array(FRAME);const lag=17;for(let i=lag;i<FRAME;i++)echo[i]=Math.trunc(ref[i-lag]*.7);
 for(let i=0;i<ONSET+2;i++)v.frame(echo,ref);assert.equal(v.state,'SPEAKING');assert.equal(v.generation,g)
});
test('V36 late provider error in wrong phase cannot change completed or newer active turn',()=>{
 const {v}=session();const g=speaking(v,1);assert.ok(v.outputFrame(g));assert.equal(v.outputFrame(g),null);assert.equal(v.state,'LISTENING');
 assert.equal(v.failure(g,'TTS_UNAVAILABLE'),false);assert.equal(v.state,'LISTENING');const n=record(v);assert.equal(v.failure(n,'MODEL_UNAVAILABLE'),false);assert.equal(v.state,'TRANSCRIBING')
});
