// Opt-in host laboratory only. It never starts the assistant or dispatches tools.
import {spawnSync} from 'node:child_process';
import {request} from 'node:http';
import {lstatSync,realpathSync,readFileSync,writeFileSync,mkdtempSync,rmSync,existsSync} from 'node:fs';
import {join,isAbsolute,extname} from 'node:path';
import {tmpdir} from 'node:os';
import {performance} from 'node:perf_hooks';
import {readWav,splitFrames,VoicePipeline,silence,rms} from '../virtual/voice-pipeline.mjs';
const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
const round=x=>Math.round(x*100)/100;
export const locales=Object.freeze({'hi-IN':'hi','ur-IN':'ur','hinglish':'auto','en-IN':'en'});
export const phrases=Object.freeze({'hi-IN':'नमस्ते तारिक, आज का कार्यक्रम बताओ।','ur-IN':'السلام علیکم طارق، آج کا منصوبہ بتاؤ۔','hinglish':'Ayat, aaj ka plan kya hai?','en-IN':'Hello Tarik, this is a local voice test.'});
export const retainedEnglishReference='Hello Tarik. This is an offline female voice diagnostic. You can interrupt this test sentence.';
export function safeEnv(source=process.env){
 const env={};for(const [k,v] of Object.entries(source))if(['PATH','PATHEXT','SYSTEMROOT','WINDIR','SYSTEMDRIVE','TEMP','TMP','TMPDIR','LANG','LC_ALL'].includes(k.toUpperCase()))env[k]=v;return env
}
export function runBounded(command,args,{cwd,timeout=20000,input,maxBuffer=1024*1024}={}){
 assert(typeof command==='string'&&command.length>0&&Array.isArray(args)&&args.every(a=>typeof a==='string'&&!a.includes('\0')),'invalid executable or argument');
 assert(Number.isInteger(timeout)&&timeout>=10&&timeout<=180000&&Number.isInteger(maxBuffer)&&maxBuffer>=1024&&maxBuffer<=8*1024*1024,'invalid process bounds');
 const start=performance.now();
 const r=spawnSync(command,args,{cwd,env:safeEnv(),timeout,maxBuffer,input,encoding:'utf8',shell:false,windowsHide:true});
 return {ok:r.status===0&&!r.error&&!r.signal,exit:r.status??null,reason:r.error?.code??(r.signal?'SIGNAL':r.status===0?'OK':'NONZERO'),elapsedMs:round(performance.now()-start),stdout:r.stdout??'',stderr:r.stderr??''}
}
export const result=r=>({ok:r.ok,exit:r.exit,reason:r.reason,elapsedMs:r.elapsedMs});
export function localFile(path,{maxBytes=16*1024*1024,extension}={}){
 assert(typeof path==='string'&&isAbsolute(path)&&!path.includes('\0')&&!/^(?:\\\\|\/\/|\\\?\\)/.test(path),'absolute local path required');
 const s=lstatSync(path);assert(s.isFile()&&!s.isSymbolicLink()&&s.size>0&&s.size<=maxBytes,'regular nonempty bounded file required');
 const real=realpathSync(path);assert(!/^(?:\\\\|\/\/)/.test(real),'network paths denied');
 if(extension)assert(extname(real).toLowerCase()===extension,'wrong file extension');return real
}
export function privateTemp(fn){const dir=mkdtempSync(join(tmpdir(),'ayat-host-'));try{return fn(dir)}finally{rmSync(dir,{recursive:true,force:true})}}
export function normalizeWav(ffmpeg,input,dir){
 const path=localFile(input,{extension:'.wav'}),output=join(dir,'normalized.wav');
 const r=runBounded(ffmpeg,['-nostdin','-hide_banner','-loglevel','error','-protocol_whitelist','file,pipe','-f','wav','-i',path,'-vn','-sn','-dn','-t','30','-ar','16000','-ac','1','-c:a','pcm_s16le','-n',output],{cwd:dir});
 if(!r.ok)return {state:'BLOCKED_NORMALIZE',process:result(r)};
 try{
  const bytes=readFileSync(localFile(output,{maxBytes:1024*1024,extension:'.wav'}));const wav=readWav(bytes);
  return {state:'NORMALIZED_PCM_FILE',process:result(r),output,wav,metrics:pcmMetrics(wav.pcm)}
 }catch{return {state:'BLOCKED_INVALID_OUTPUT',process:result(r)}}
}
export function pcmMetrics(pcm){
 assert(pcm instanceof Int16Array&&pcm.length>0&&pcm.length<=16000*30,'nonempty bounded PCM required');
 let peak=0,clipped=0;for(const n of pcm){peak=Math.max(peak,Math.abs(n));if(n===-32768||n===32767)clipped++}
 const v=new VoicePipeline(),frames=splitFrames(pcm);let segments=0,lastEndFrame=-1,partial=false;v.start();
 for(let i=0;i<frames.length;i++){v.frame(frames[i]);if(v.state==='TRANSCRIBING'){segments++;lastEndFrame=i;v.start()}}
 for(let i=0;i<20;i++){v.frame(silence());if(v.state==='TRANSCRIBING'){segments++;lastEndFrame=frames.length+i;v.start()}}
 if(v.state==='RECORDING')partial=true;v.mute();
 return {sampleRate:16000,channels:1,samples:pcm.length,durationMs:pcm.length/16,rms:round(rms(pcm)),peak,clipped,energySegments:segments,lastEndFrame,partial,diagnosticOnly:true,inputLimitSeconds:30}
}
export function wordError(expected,actual){
 const tokens=x=>x.normalize('NFKC').toLowerCase().replace(/[\p{P}\p{S}]/gu,' ').trim().split(/\s+/u).filter(Boolean);
 assert(typeof expected==='string'&&typeof actual==='string'&&expected.length<=1000&&actual.length<=1000,'bounded text required');
 const a=tokens(expected),b=tokens(actual);assert(a.length>0,'reference words required');
 let prev=Array.from({length:b.length+1},(_,i)=>i);for(let i=1;i<=a.length;i++){let next=[i];for(let j=1;j<=b.length;j++)next[j]=Math.min(prev[j]+1,next[j-1]+1,prev[j-1]+(a[i-1]===b[j-1]?0:1));prev=next}
 return {referenceWords:a.length,observedWords:b.length,editDistance:prev[b.length],wer:round(prev[b.length]/a.length),note:'normalized word edit distance; script/transliteration and semantic accuracy require review'}
}
export function whisperArgs({model,audio,lang,prefix,threads=2,vadModel=null}){
 assert(Object.hasOwn(locales,lang)&&Number.isInteger(threads)&&threads>=1&&threads<=4,'unsupported locale or CPU thread budget');
 return ['-m',model,'-f',audio,'-l',locales[lang],'-t',String(threads),'-ng','-nf','-sns',...(vadModel?['--vad','--vad-model',vadModel]:[]),'--output-txt','-of',prefix]
}
export function recognitionAdmission(metrics){
 if(!metrics||!Number.isFinite(metrics.rms)||!Number.isFinite(metrics.durationMs)||!Number.isInteger(metrics.energySegments)||metrics.rms<=30||metrics.energySegments<=0)return {state:'BLOCKED_NO_DETECTED_ENERGY_SEGMENT'};
 if(metrics.durationMs>=30000)return {state:'BLOCKED_INPUT_LIMIT_POSSIBLY_TRUNCATED'};
 return {state:'ELIGIBLE_ENERGY_DIAGNOSTIC_ONLY'}
}
export function recognize({binary,model,audio,lang,reference,dir,vadModel=null}){
 if(!binary||!model)return {state:'BLOCKED_WHISPER_BINARY_OR_MODEL_REQUIRED'};
 const executable=localFile(binary,{maxBytes:512*1024*1024}),weight=localFile(model,{maxBytes:1024*1024*1024}),prefix=join(dir,'recognized');
 const vad=vadModel?localFile(vadModel,{maxBytes:5*1024*1024,extension:".bin"}):null;
 const r=runBounded(executable,whisperArgs({model:weight,audio,lang,prefix,vadModel:vad}),{cwd:dir,timeout:120000});
 if(!r.ok)return {state:'BLOCKED_STT_PROCESS',process:result(r)};
 try{
  const transcript=readFileSync(localFile(prefix+'.txt',{maxBytes:16384,extension:'.txt'}),'utf8').trim();
  if(!transcript||transcript.length>1000)return {state:'BLOCKED_EMPTY_OR_OVERSIZED_TRANSCRIPT',process:result(r)};
  return {state:'TRANSCRIPT_OBSERVED_NOT_CERTIFIED',process:result(r),language:lang,vadConfigured:!!vad,characters:transcript.length,accuracy:reference?wordError(reference,transcript):null,transcriptRetainedInReport:false}
 }catch{return {state:'BLOCKED_STT_OUTPUT',process:result(r)}}
}
export function fliteDiagnostic(ffmpeg,dir){
 const output=join(dir,'flite.wav');writeFileSync(join(dir,'sentence.txt'),phrases['en-IN'],{mode:0o600});
 const r=runBounded(ffmpeg,['-nostdin','-hide_banner','-loglevel','error','-f','lavfi','-i','flite=textfile=sentence.txt:voice=slt','-ar','16000','-ac','1','-c:a','pcm_s16le','-t','15','-n',output],{cwd:dir});
 if(!r.ok)return {state:'BLOCKED_FLITE',process:result(r)};
 try{const wav=readWav(readFileSync(localFile(output,{maxBytes:1024*1024,extension:'.wav'})));const metrics=pcmMetrics(wav.pcm);return {state:metrics.rms>30?'SYNTHESIZED_ENGLISH_DIAGNOSTIC':'BLOCKED_SILENT_TTS',process:result(r),metrics,voice:'slt',locale:'English diagnostic; not target Indian multilingual voice'}}catch{return {state:'BLOCKED_TTS_OUTPUT',process:result(r)}}
}
export function pocketSphinxDiagnostic(ffmpeg,audio,dir){
 const r=runBounded(ffmpeg,['-nostdin','-hide_banner','-loglevel','error','-protocol_whitelist','file,pipe','-f','wav','-i',audio,'-af','asr,ametadata=mode=print:file=recognition.txt','-f','null','-'],{cwd:dir});
 let count=0;if(r.ok&&existsSync(join(dir,'recognition.txt'))){try{count=readFileSync(localFile(join(dir,'recognition.txt'),{maxBytes:16384}),'utf8').split(/\r?\n/).filter(x=>x.startsWith('lavfi.asr.text=')&&x.slice(15).trim()).length}catch{}}
 return {state:r.ok&&count?'TRANSCRIPT_OBSERVED_NOT_CERTIFIED':'BLOCKED_NO_TRANSCRIPT',count,process:result(r)}
}
export function exactFemaleVoice(voices,locale){
 assert(['hi-IN','ur-IN','en-IN'].includes(locale)&&Array.isArray(voices),'exact supported locale required');
 return voices.find(v=>v.enabled===true&&v.gender==='Female'&&v.culture===locale&&typeof v.name==='string'&&v.name.trim())??null
}
export function captureArgs(device,seconds,output){
 assert(typeof device==='string'&&device.trim()===device&&device.length>0&&device.length<=256&&!/[\x00-\x1f]/.test(device)&&!/:(?:video|audio)=/i.test(device)&&Number.isInteger(seconds)&&seconds>=1&&seconds<=15,'explicit audio device and 1–15 seconds required');
 return ['-nostdin','-hide_banner','-loglevel','error','-f','dshow','-i','audio='+device,'-t',String(seconds),'-ar','16000','-ac','1','-c:a','pcm_s16le','-n',output]
}
export function captureWindows({ffmpeg,device,seconds,consent,dir,platform=process.platform}){
 assert(consent===true,'explicit microphone consent required');if(platform!=='win32')return {state:'BLOCKED_WINDOWS_DIRECTSHOW_REQUIRED'};
 const output=join(dir,'captured.wav'),r=runBounded(ffmpeg,captureArgs(device,seconds,output),{cwd:dir,timeout:(seconds+15)*1000});
 return r.ok?{state:'CAPTURED_FILE_NOT_LIVE_LOOP',output,process:result(r)}:{state:'BLOCKED_CAPTURE_PROCESS',process:result(r)}
}
export function healthURL(value){
 assert(typeof value==='string'&&/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/health$/.test(value),'only explicit numeric loopback /health allowed');
 const u=new URL(value);assert(Number(u.port)>=1024&&Number(u.port)<=65535,'port must be 1024–65535');return u
}
export async function probeHealth(value,{timeout=1500,maxBytes=8192}={}){
 const url=healthURL(value);assert(Number.isInteger(timeout)&&timeout>=10&&timeout<=5000&&Number.isInteger(maxBytes)&&maxBytes>=128&&maxBytes<=8192,'invalid health bounds');
 const start=performance.now();
 return await new Promise(resolve=>{
  let settled=false;const finish=value=>{if(!settled){settled=true;clearTimeout(timer);resolve(value)}};
  const failure={state:'BLOCKED_HTTP_UNAVAILABLE',authorizedModel:false,policyVerified:false};
  const req=request(url,{method:'GET',agent:false,headers:{accept:'application/json'}},res=>{
   const status=res.statusCode??0;
   if(status>=300&&status<400){finish({state:'BLOCKED_REDIRECT',status});res.destroy();return}
   let bytes=0;res.on('data',chunk=>{bytes+=chunk.length;if(bytes>maxBytes){finish({state:'BLOCKED_OVERSIZED_HTTP',status});res.destroy()}});
   res.on('end',()=>finish({state:status>=200&&status<300?'HTTP_REACHABLE_ONLY':'HTTP_ERROR',status,bytes,elapsedMs:round(performance.now()-start),authorizedModel:false,policyVerified:false}));
   res.on('error',()=>finish(failure));res.on('aborted',()=>finish(failure));
  });
  const timer=setTimeout(()=>{finish(failure);req.destroy()},timeout);
  req.on('error',()=>finish(failure));req.end();
 })
}
