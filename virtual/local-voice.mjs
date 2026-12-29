// Owner-configured, file-only local STT. This module never opens a microphone,
// supplies credentials, calls inference or dispatches a tool.
import {spawn} from 'node:child_process';
import {mkdtemp,writeFile,readFile,lstat,rm} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {localFile,safeEnv,whisperArgs,pcmMetrics,recognitionAdmission,locales} from '../host/probes.mjs';
import {readWav,writeWav} from './voice-pipeline.mjs';
import {parseLaunch} from './local-inference.mjs';
const error=(code,message)=>Object.assign(Error(message),{code});
const require=(v,code,message)=>{if(!v)throw error(code,message)};
export const MAX_WAV_BYTES=16000*2*30+4096;
export function voiceConfig(binary,model,{timeoutMs=120000,vadModel=null}={}){
 require(Number.isInteger(timeoutMs)&&timeoutMs>=50&&timeoutMs<=120000,400,'invalid decoder timeout');
 try{return Object.freeze({binary:localFile(binary,{maxBytes:512*1024*1024}),model:localFile(model,{maxBytes:1024*1024*1024}),timeoutMs,...(vadModel!==null?{vadModel:localFile(vadModel,{maxBytes:5*1024*1024,extension:".bin"})}:{})})}catch{throw error(400,'explicit trusted local decoder executable and model files required')}
}
export function parseVoiceLaunch(args){
 let voice=null,vadModel=null;const rest=[];
 for(let i=0;i<args.length;i++){
  if(args[i]==='--owner-local-stt'){
   require(!voice&&i+2<args.length,400,'use --owner-local-stt <absolute-whisper-cli> <absolute-model>');
   voice=voiceConfig(args[++i],args[++i]);
  }else if(args[i]==="--owner-local-vad"){
   require(vadModel===null&&i+1<args.length,400,"use --owner-local-vad <absolute-vad-bin> once");
   vadModel=args[++i];
  }else rest.push(args[i]);
 }
 require(vadModel===null||voice,400,"VAD requires an owner-configured decoder");
 if(vadModel!==null)voice=voiceConfig(voice.binary,voice.model,{timeoutMs:voice.timeoutMs,vadModel});
 return {...parseLaunch(rest),voice}
}
// Only a trusted owner-selected executable may be used. No shell, inherited API keys,
// unbounded output, or child completion after timeout/cancellation. Wait for child close.
export function runDecoder(command,args,{cwd,signal,timeoutMs}){
 if(signal?.aborted)return Promise.reject(error(409,'voice request cancelled'));
 return new Promise((resolve,reject)=>{
  let child,timer,reason=null,bytes=0;
  const stop=e=>{if(!reason){reason=e;try{child?.kill('SIGKILL')}catch{}child?.stdout?.destroy();child?.stderr?.destroy()}};
  const abort=()=>stop(error(409,'voice request cancelled'));
  try{
   child=spawn(command,args,{cwd,env:safeEnv(),stdio:['ignore','pipe','pipe'],shell:false,windowsHide:true});
   const count=b=>{bytes+=b.length;if(bytes>1024*1024)stop(error(502,'decoder output limit exceeded'))};
   child.stdout.on('data',count);child.stderr.on('data',count);
   child.on('error',()=>stop(error(502,'local decoder unavailable')));
   child.once('close',(code)=>{
    clearTimeout(timer);signal?.removeEventListener('abort',abort);
    if(reason)return reject(reason);
    if(code!==0)return reject(error(502,'local decoder failed'));
    resolve()
   });
   signal?.addEventListener('abort',abort,{once:true});
   timer=setTimeout(()=>stop(error(504,'local decoder timed out')),timeoutMs);
   if(signal?.aborted)abort();
  }catch{clearTimeout(timer);signal?.removeEventListener('abort',abort);reject(error(502,'local decoder unavailable'))}
 })
}
export function inspectClip(bytes,language){
 require(Object.hasOwn(locales,language),400,'explicit supported speech locale required');
 require(Buffer.isBuffer(bytes)&&bytes.length<=MAX_WAV_BYTES,413,'WAV exceeds local audio limit');
 const wav=readWav(bytes);
 require(wav.durationMs>=100&&wav.durationMs<30000,400,'WAV duration must be 0.1 to under 30 seconds');
 const metrics=pcmMetrics(wav.pcm);
 require(recognitionAdmission(metrics).state==='ELIGIBLE_ENERGY_DIAGNOSTIC_ONLY',400,'no eligible audio energy segment; not a speech recognition result');
 return wav.pcm
}
export function validateTranscript(bytes){
 let text;try{text=new TextDecoder('utf-8',{fatal:true}).decode(bytes).trim()}catch{throw error(502,'decoder output is not valid UTF-8')}
 require(text.length>0&&text.length<=1000&&!/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(text),502,'empty, invalid or oversized decoder transcript');
 return text
}
export async function transcribe(config,bytes,language,signal,runner=runDecoder){
 const pcm=inspectClip(bytes,language);
 if(signal?.aborted)throw error(409,'voice request cancelled');
 const dir=await mkdtemp(join(tmpdir(),'ayat-stt-'));
 try{
  const audio=join(dir,'input.wav'),prefix=join(dir,'recognized');
  // Rewrite validated PCM only: discard metadata and unrelated RIFF chunks.
  await writeFile(audio,writeWav(pcm),{mode:0o600,flag:'wx'});
  if(signal?.aborted)throw error(409,'voice request cancelled');
  await runner(config.binary,whisperArgs({model:config.model,audio,lang:language,prefix,vadModel:config.vadModel}),{cwd:dir,timeoutMs:config.timeoutMs,signal});
  if(signal?.aborted)throw error(409,'voice request cancelled');
  const path=prefix+'.txt';let data;
  try{const s=await lstat(path);require(s.isFile()&&!s.isSymbolicLink()&&s.size>0&&s.size<=16384,502,'invalid decoder output file');data=await readFile(path);require(data.length<=16384,502,'decoder output limit exceeded')}catch{throw error(502,'decoder did not produce a bounded transcript')}
  if(signal?.aborted)throw error(409,'voice request cancelled');
  return {state:'TRANSCRIPT_REVIEW_REQUIRED',text:validateTranscript(data),language,source:'OWNER_CONFIGURED_LOCAL_DECODER',accuracyVerified:false,modelIdentityVerified:false,productionCertified:false,automaticInference:false};
 }finally{await rm(dir,{recursive:true,force:true,maxRetries:3,retryDelay:50})}
}
