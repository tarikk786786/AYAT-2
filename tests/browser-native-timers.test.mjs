import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

// WebIDL browser timers require their Window receiver; Node's timers do not.
// Exercise actual class default callbacks with a strict Window-like receiver.
function browserContext(file,classes){
 const ctx=vm.createContext({AbortController,console});
 const src=readFileSync(new URL('../virtual/'+file,import.meta.url),'utf8').replace(/\bexport\s+(?=(?:class|function|const)\b)/g,'');
 vm.runInContext(`
  globalThis.calls=[];
  let next=1;
  function createTimer(kind){return function(fn,ms){if(this!==globalThis)throw new TypeError('Illegal invocation');calls.push([kind,ms]);return next++}}
  function clearTimer(kind){return function(id){if(this!==globalThis)throw new TypeError('Illegal invocation');calls.push([kind,id])}}
  globalThis.setTimeout=createTimer('timeout');globalThis.clearTimeout=clearTimer('clearTimeout');
  globalThis.setInterval=createTimer('interval');globalThis.clearInterval=clearTimer('clearInterval');
 `+src+'\n'+classes.map(c=>'globalThis.'+c+'='+c+';').join('\n'),ctx);
 return ctx
}
test('Rev24 browser-native microphone capture permission and recording timers never use an illegal Window receiver',async()=>{
 const c=browserContext('mic-capture.mjs',['LocalCapture']);
 const pending=vm.runInContext(`
  globalThis.mic=new LocalCapture({getStream:()=>new Promise(()=>{}),createContext:()=>null,makeNode:()=>null});
  mic.start();
 `,c);
 await Promise.resolve();
 assert.equal(vm.runInContext('mic.state',c),'PERMISSION_PENDING');
 assert.equal(vm.runInContext('calls[0][0]',c),'timeout');
 vm.runInContext('mic.cancel()',c);
 assert.equal(vm.runInContext('calls[1][0]',c),'clearTimeout');
 assert.equal(vm.runInContext('mic.state',c),'IDLE');
 // Pending never-resolved permission is intentionally abandoned, no handles.
 void pending
});
test('Rev24 browser-native continuous conversation session starts and cancels Window-bound timeout safely',async()=>{
 const c=browserContext('voice-conversation.mjs',['VoiceConversation']);
 vm.runInContext(`
  globalThis.voice=new VoiceConversation({capture:async()=>true,stopCapture:()=>{},transcribe:async()=>'',think:async()=>'',speak:async()=>false,stopSpeaker:()=>{},canRun:()=>true});
  voice.start('hi-IN');voice.stop();
 `,c);
 assert.equal(vm.runInContext('calls[0][0]',c),'timeout');
 assert.equal(vm.runInContext('calls[1][0]',c),'clearTimeout');
 assert.equal(vm.runInContext('voice.active',c),false)
});
test('Rev24 browser-native speech playback preparation timers and mute cancellation bind Window correctly',async()=>{
 const c=browserContext('projection.mjs',['SamplePlayback']);
 vm.runInContext(`globalThis.playback=new SamplePlayback({load:()=>new Promise(()=>{}),makeAudio:()=>null,makeURL:()=>'',dropURL:()=>{}});playback.play();`,c);
 await Promise.resolve();assert.equal(vm.runInContext('calls[0][0]',c),'timeout');
 vm.runInContext('playback.stop()',c);assert.equal(vm.runInContext('calls[1][0]',c),'clearTimeout');
});
test('Rev24 browser-native real microphone meter schedule and stop bind Window interval methods',async()=>{
 const c=browserContext('projection.mjs',['MicDiagnostic']);
 const done=vm.runInContext(`
  globalThis.meter=new MicDiagnostic({getStream:async()=>({getTracks:()=>[{stop(){}}]}),createContext:()=>({resume:async()=>{},createMediaStreamSource:()=>({connect(){},disconnect(){}}),createAnalyser:()=>({fftSize:2048,getFloatTimeDomainData(){}}),close(){}})});
  meter.start();
 `,c);
 await done;
 assert.equal(vm.runInContext('calls[0][0]',c),'interval');
 vm.runInContext('meter.stop()',c);assert.equal(vm.runInContext('calls[1][0]',c),'clearInterval')
});
