import {test} from 'node:test';
import assert from 'node:assert/strict';
import {VoiceConversation} from '../virtual/voice-conversation.mjs';
function fixture(overrides={}){
 let recordings=0,stops=0,plays=0,stopped=0,allowed=true,prompts=[],captured=[],timer,now=0,session;
 session=new VoiceConversation({capture:async()=>{recordings++;session.captureState('RECORDING');return true},stopCapture:()=>stops++,transcribe:async(clip,locale)=>{captured.push(locale);return 'hello'},think:async text=>{prompts.push(text);return 'fixture answer'},speak:async(text,locale)=>{plays++;assert.equal(locale,'hi-IN');session.speakerState('PLAYBACK_STARTED');return true},stopSpeaker:()=>stopped++,canRun:()=>allowed,now:()=>now,schedule:f=>{timer=f;return 1},unschedule:()=>{timer=null},...overrides});
 return {session,prompts,captured,get recordings(){return recordings},get plays(){return plays},get stopped(){return stopped},get stops(){return stops},set allowed(x){allowed=x},advance(){now=300000;timer?.()}};
}
test('Rev20 conversation sequential recognition model speech and automatic relisten with bounded previous turn',async()=>{const f=fixture();assert.equal(f.recordings,0);assert.equal(f.session.start('hinglish'),true);assert.equal(f.session.phase,'LISTENING');await f.session.clip(new Blob());assert.equal(f.session.phase,'SPEAKING');assert.equal(f.recordings,1);assert.deepEqual(f.captured,['hinglish']);f.session.speakerState('ENDED');assert.equal(f.recordings,2);await f.session.clip(new Blob());assert.match(f.prompts[1],/Previous turn for context only/);f.session.stop();assert.equal(f.session.previous,null);assert.equal(f.session.reply,'');assert.equal(f.session.active,false)});
test('Rev20 manual interruption stops output before reopening microphone',async()=>{const f=fixture();f.session.start('hi-IN');await f.session.clip(new Blob());assert.equal(f.session.interrupt(),true);assert.equal(f.stopped,1);assert.equal(f.recordings,2);assert.equal(f.session.phase,'LISTENING');f.session.stop()});
test('Rev20 stop fences pending recognition and prevents model or speaker dispatch',async()=>{let resolve;const f=fixture({transcribe:()=>new Promise(r=>resolve=r)});f.session.start('hi-IN');const pending=f.session.clip(new Blob());f.session.stop();resolve('late owner transcript');await pending;assert.equal(f.prompts.length,0);assert.equal(f.plays,0);assert.equal(f.session.transcript,'')});
test('Rev20 missing adapters never open microphone and speaker errors stop session without retry',async()=>{const f=fixture({speak:async()=>false});f.allowed=false;assert.equal(f.session.start('hi-IN'),false);assert.equal(f.recordings,0);f.allowed=true;f.session.start('hi-IN');await f.session.clip(new Blob());assert.equal(f.session.phase,'BLOCKED');assert.equal(f.recordings,1);assert.equal(f.session.active,false)});
test('Rev20 device loss, silence and global timer stop without reopening microphone',()=>{const f=fixture();f.session.start('hi-IN');f.session.captureState('DEVICE_LOST');assert.equal(f.session.phase,'BLOCKED');f.session.start('hi-IN');f.session.captureState('NO_VALID_CLIP');assert.equal(f.session.active,false);f.session.start('hi-IN');f.advance();assert.equal(f.session.phase,'COMPLETE');assert.equal(f.recordings,3)});
test('Rev20 eight turns maximum and no automatic restart',async()=>{const f=fixture();f.session.start('hi-IN');for(let i=0;i<8;i++){await f.session.clip(new Blob());f.session.speakerState('ENDED')}assert.equal(f.plays,8);assert.equal(f.recordings,8);assert.equal(f.session.active,false);assert.equal(f.session.phase,'COMPLETE')});
test('Rev20 exact Urdu locale is required; no silent Hindi or English fallback',async()=>{let actual;const f=fixture({speak:async(_,locale)=>{actual=locale;return false}});f.session.start('ur-IN');await f.session.clip(new Blob());assert.equal(actual,'ur-IN');assert.equal(f.session.phase,'BLOCKED')});
test('Rev22 lost readiness during recognition releases the entire conversation instead of hanging',async()=>{
 let resolve;const f=fixture({transcribe:()=>new Promise(r=>resolve=r)});f.session.start('hi-IN');const pending=f.session.clip(new Blob());f.allowed=false;resolve('stale transcript');await pending;
 assert.equal(f.session.active,false);assert.equal(f.session.phase,'BLOCKED');assert.equal(f.prompts.length,0);assert.equal(f.plays,0);assert.equal(f.stops,1);
});
test('Rev22 long multilingual transcript remains complete even with previous quoted conversation context',async()=>{
 const current='नमस्ते "'+ '\\"'.repeat(490)+' آخر';
 let n=0;const f=fixture({transcribe:async()=>++n===1?'\\'.repeat(300):current,think:undefined});f.session.think=async text=>{f.prompts.push(text);return '"'.repeat(300)};
 f.session.start('hi-IN');await f.session.clip(new Blob());f.session.speakerState('ENDED');await f.session.clip(new Blob());assert.ok(f.prompts[1].length<=2000);assert.ok(f.prompts[1].includes(current));f.session.stop();
});
test('Rev22 expired or lost readiness after microphone startup closes capture immediately',async()=>{
 let finish;const f=fixture({capture:()=>new Promise(r=>finish=r)});f.session.start('hi-IN');f.allowed=false;finish(true);await Promise.resolve();await Promise.resolve();assert.equal(f.session.active,false);assert.equal(f.stops,1);
});

test('Rev25 quiet listening windows rearm boundedly with no recognition or model call',async()=>{
 const f=fixture();f.session.start('hi-IN');for(let i=0;i<2;i++){f.session.captureState('NO_SPEECH');await Promise.resolve();assert.equal(f.session.active,true);assert.equal(f.session.phase,'LISTENING')};f.session.captureState('NO_SPEECH');assert.equal(f.session.active,false);assert.equal(f.recordings,3);assert.equal(f.captured.length,0);assert.equal(f.prompts.length,0)
});
test('Rev25 interrupt during pending recognition restarts listening and discards stale text',async()=>{
 let release;const f=fixture({transcribe:()=>new Promise(r=>release=r)});f.session.start('hi-IN');const pending=f.session.clip(new Blob());assert.equal(f.session.phase,'RECOGNIZING');f.session.interrupt();assert.equal(f.session.phase,'LISTENING');assert.equal(f.recordings,2);release('stale transcript');await pending;assert.equal(f.prompts.length,0);assert.equal(f.session.active,true);f.session.stop()
});
test('Rev25 interrupt during pending model or synthesis aborts old turn and resumes microphone',async()=>{
 for(const stage of ['think','speak']){let release;const f=fixture({[stage]:()=>new Promise(r=>release=r)});f.session.start('hi-IN');const pending=f.session.clip(new Blob());for(let i=0;i<8&&!release;i++)await Promise.resolve();assert.ok(release);f.session.interrupt();assert.equal(f.session.phase,'LISTENING');assert.equal(f.recordings,2);release(stage==='think'?'old reply':true);await pending;assert.equal(f.session.phase,'LISTENING');f.session.stop()}
});
test('Rev25 decoder non-speech placeholder never reaches the selected model',async()=>{
 const f=fixture({transcribe:async()=> '[BLANK_AUDIO]'});f.session.start('hi-IN');await f.session.clip(new Blob());assert.equal(f.prompts.length,0);assert.equal(f.plays,0);assert.equal(f.recordings,2);assert.equal(f.session.active,true);f.session.stop()
});
test('Rev25 explicit speech-to-text conversation mode remains usable without female synthesis',async()=>{
 const f=fixture({canRun:spoken=>!spoken});assert.equal(f.session.start('hi-IN'),false);assert.equal(f.session.start('hi-IN',{spoken:false}),true);await f.session.clip(new Blob());assert.equal(f.prompts.length,1);assert.equal(f.plays,0);assert.equal(f.recordings,2);assert.equal(f.session.reply,'fixture answer');f.session.stop()
});

test('Rev26 voice errors give actionable bounded reasons and never retry a failed turn',async()=>{
 for(const [status,message] of [[409,/Controller busy/],[429,/quota or capacity/],[403,/Authorization denied/],[504,/timed out/]]){
  let calls=0;const f=fixture({think:async()=>{calls++;throw Object.assign(Error('sensitive upstream detail'),{status})}});
  f.session.start('hi-IN');await f.session.clip(new Blob());assert.equal(f.session.phase,'BLOCKED');assert.match(f.session.detail,message);
  assert.doesNotMatch(f.session.detail,/sensitive upstream/);assert.equal(calls,1);assert.equal(f.plays,0);assert.equal(f.recordings,1);assert.equal(f.session.active,false)
 }
});

test('Rev27 processing interruption waits for confirmed controller settlement before reopening the microphone',async()=>{
 let finishOld,settle,settleSignal;const f=fixture({transcribe:()=>new Promise(r=>finishOld=r),settle:signal=>{settleSignal=signal;return new Promise(r=>settle=r)}});
 f.session.start('hi-IN');const pending=f.session.clip(new Blob());assert.equal(f.session.phase,'RECOGNIZING');f.session.interrupt();
 assert.equal(f.session.phase,'INTERRUPTING');assert.equal(f.recordings,1);assert.ok(settleSignal);
 finishOld('stale transcript');await pending;assert.equal(f.prompts.length,0);
 settle(true);await Promise.resolve();await Promise.resolve();assert.equal(f.session.phase,'LISTENING');assert.equal(f.recordings,2);f.session.stop();
});

test('Rev27 Stop and lost settlement do not restart microphone or retry the interrupted turn',async()=>{
 for(const stop of [true,false]){
  let complete,settle,signal;const f=fixture({transcribe:()=>new Promise(r=>complete=r),settle:s=>{signal=s;return new Promise(r=>settle=r)}});
  f.session.start('hi-IN');const pending=f.session.clip(new Blob());f.session.interrupt();
  if(stop){f.session.stop();assert.equal(signal.aborted,true)}settle(!stop?false:true);complete('discarded');await pending;await Promise.resolve();
  assert.equal(f.session.active,false);assert.equal(f.recordings,1);assert.equal(f.plays,0);assert.equal(f.prompts.length,0);assert.equal(f.session.phase,stop?'STOPPED':'BLOCKED')
 }
});
test('Rev30 voice keeps the selected language persona and never splits a surrogate pair at the speech boundary',async()=>{
 let spoken;const f=fixture({think:async text=>{f.prompts.push(text);return 'अ'.repeat(499)+'🌙'},speak:async text=>{spoken=text;return true}});
 f.session.start('hinglish');await f.session.clip(new Blob());
 assert.match(f.prompts[0],/warm.*Indian Muslim female/i);assert.match(f.prompts[0],/Hinglish/);assert.match(f.prompts[0],/Do not claim/i);
 assert.equal(spoken,'अ'.repeat(499));assert.equal(spoken.isWellFormed(),true);f.session.stop()
});
