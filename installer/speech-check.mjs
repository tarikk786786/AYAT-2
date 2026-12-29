// Opt-in, offline file diagnostics. No physical capture, playback, or credentials.
// Use the identical validators and speech adapters as the normal conversation.
import {readFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
import {phrases,retainedEnglishReference,wordError} from '../host/probes.mjs';
import {transcribe} from '../virtual/local-voice.mjs';
import {listFemaleVoices,synthesize,SPEAK_LOCALES} from '../virtual/local-synthesis.mjs';
import {readWav} from '../virtual/voice-pipeline.mjs';
const fixture=new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url);
const elapsed=start=>Math.round(performance.now()-start);
const failure=e=>e?.code===504?'TIMEOUT':e?.code===409?'CANCELLED':'BLOCKED';
export async function localSpeechCheck({voice,tts,sttRunner,ttsRunner,signal=new AbortController().signal}){
 const result={scope:'SYNTHETIC_LOCAL_FILE_DIAGNOSTICS',physicalMicrophone:false,physicalSpeaker:false,productionCertified:false,recognition:null,inventory:null,synthesis:[]};
 let start=performance.now();
 try{
  const out=await transcribe(voice,readFileSync(fixture),'en-IN',signal,sttRunner);
  const metrics=wordError(retainedEnglishReference,out.text);
  result.recognition={state:metrics.wer===0?'REFERENCE_MATCH':'REFERENCE_MISMATCH_REVIEW',locale:'en-IN',vadConfigured:!!voice?.vadModel,elapsedMs:elapsed(start),wer:metrics.wer,referenceWords:metrics.referenceWords,observedWords:metrics.observedWords};
 }catch(e){result.recognition={state:failure(e),locale:'en-IN',elapsedMs:elapsed(start)}}
 let voices=null;start=performance.now();
 try{voices=await listFemaleVoices(tts,signal,ttsRunner);result.inventory={state:'INVENTORY_OBSERVED',elapsedMs:elapsed(start)}}
 catch(e){result.inventory={state:failure(e),elapsedMs:elapsed(start)}}
 for(const locale of SPEAK_LOCALES){
  const row={locale,exactFemaleRequired:true};start=performance.now();
  const candidate=voices?.find(v=>v.locale===locale);
  if(!candidate){result.synthesis.push({...row,state:voices?'VOICE_NOT_INSTALLED':'INVENTORY_UNAVAILABLE'});continue}
  try{
   const out=await synthesize(tts,phrases[locale],locale,signal,ttsRunner,candidate.name);
   const info=readWav(out.wav);result.synthesis.push({...row,state:'WAV_VALIDATED',elapsedMs:elapsed(start),durationMs:Math.round(info.durationMs)})
  }catch(e){result.synthesis.push({...row,state:failure(e),elapsedMs:elapsed(start)})}
 }
 result.state=result.recognition.state==='REFERENCE_MATCH'&&result.synthesis.every(x=>x.state==='WAV_VALIDATED')?'LOCAL_FILE_DIAGNOSTICS_OBSERVED':'PARTIAL_OR_BLOCKED';
 return result
}
