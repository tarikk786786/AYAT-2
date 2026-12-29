// Explicit opt-in probes. No auto startup, downloads, account operations, or live assistant.
import {fileURLToPath} from 'node:url';
import {join,resolve} from 'node:path';
import {cpus,freemem,totalmem,platform,arch} from 'node:os';
import {writeFileSync} from 'node:fs';
import {runBounded,result,privateTemp,localFile,normalizeWav,recognitionAdmission,recognize,fliteDiagnostic,pocketSphinxDiagnostic,captureWindows,exactFemaleVoice,probeHealth,healthURL,phrases,retainedEnglishReference,locales} from '../host/probes.mjs';
const root=fileURLToPath(new URL('../',import.meta.url));
const supported=new Set(['--wav','--whisper-bin','--model','--vad-model','--language','--capture-device','--seconds','--gateway-health']);
const booleans=new Set(['--consent-mic','--sapi','--play-sapi','--reference-phrase']);
export function parseArgs(args){
 const o={};for(let i=0;i<args.length;i++){const a=args[i];if(Object.hasOwn(o,a))throw Error('duplicate option');if(booleans.has(a))o[a]=true;else if(supported.has(a)){const v=args[++i];if(!v||v.startsWith('--'))throw Error('missing option value');o[a]=v}else throw Error('unknown option')}
 if(o['--wav']&&o['--capture-device'])throw Error('choose one WAV or capture');
 if(Boolean(o['--capture-device'])!==Boolean(o['--consent-mic']))throw Error('capture requires device and explicit --consent-mic');
 if(o['--seconds']&&!o['--capture-device'])throw Error('capture duration needs device');
 if(o['--capture-device']&&(!/^([1-9]|1[0-5])$/.test(o['--seconds']??'5')))throw Error('capture duration 1–15 seconds');
 if(Boolean(o['--whisper-bin'])!==Boolean(o['--model']))throw Error('whisper binary and model must be provided together');
 if(o['--vad-model']&&!o['--whisper-bin'])throw Error('VAD needs whisper binary and model');
 if(o['--reference-phrase']&&(!o['--whisper-bin']||(!o['--wav']&&!o['--capture-device'])))throw Error('reference comparison needs whisper and explicitly recorded matching phrase');
 if(!Object.hasOwn(locales,o['--language']??'en-IN'))throw Error('unsupported language');
 if(o['--play-sapi']&&!o['--sapi'])throw Error('playback requires explicit --sapi');
 if(o['--gateway-health'])healthURL(o['--gateway-health']);
 return o
}
function sapi(options,lang){
 if(platform()!=='win32')return {state:'BLOCKED_WINDOWS_REQUIRED',playback:false};
 if(lang==='hinglish')return {state:'BLOCKED_NO_EXACT_HINGLISH_LOCALE',playback:false};
 const helper=join(root,'host','windows-sapi.ps1'),ps=join(process.env.SystemRoot??process.env.SYSTEMROOT??'C:\\Windows','System32','WindowsPowerShell','v1.0','powershell.exe');
 return privateTemp(dir=>{
  const base=['-NoProfile','-NonInteractive','-File',helper],inventory=runBounded(ps,[...base,'-Mode','inventory'],{cwd:dir}),inv=result(inventory);
  if(!inventory.ok)return {state:'BLOCKED_SAPI_INVENTORY',process:inv,playback:false};
  try{
   const voices=JSON.parse(inventory.stdout.trim()),voice=exactFemaleVoice(voices,lang);
   if(!voice)return {state:'BLOCKED_EXACT_FEMALE_LOCALE',process:inv,playback:false,eligible:false};
   const textFile=join(dir,'text.txt'),output=join(dir,'speech.wav');writeFileSync(textFile,phrases[lang],{mode:0o600});
   const s=runBounded(ps,[...base,'-Mode','speak','-Locale',lang,'-TextFile',textFile,'-OutputFile',output],{cwd:dir,timeout:30000});
   if(!s.ok)return {state:'BLOCKED_SAPI_SYNTHESIS',process:result(s),playback:false};
   const meta=JSON.parse(s.stdout.trim());
   if(meta.gender!=='Female'||meta.culture!==lang)return {state:'BLOCKED_SAPI_WRONG_VOICE',playback:false};
   const n=normalizeWav('ffmpeg',output,dir);
   if(n.state!=='NORMALIZED_PCM_FILE'||n.metrics.rms<=30)return {state:'BLOCKED_SAPI_BAD_PCM',process:result(s),playback:false};
   const playback=options['--play-sapi']?result(runBounded('ffplay',['-hide_banner','-loglevel','error','-nodisp','-autoexit','-protocol_whitelist','file,pipe',n.output],{cwd:dir,timeout:30000})):null;
   return {state:'EXACT_FEMALE_LOCALE_FILE_SYNTHESIZED_NOT_AUDITIONED',process:result(s),locale:lang,gender:meta.gender,metrics:n.metrics,playback,physicalSoundHeard:false}
  }catch{return {state:'BLOCKED_SAPI_INVALID_OUTPUT',playback:false}}
 })
}
export async function doctor(options){
 const lang=options['--language']??'en-IN';
 const report={schema:1,scope:'host diagnostics, not production certification',productionAuthorized:false,productionCertified:0,productionCases:107,host:{platform:platform(),arch:arch(),logicalCpu:cpus().length,totalRamMiB:Math.round(totalmem()/1048576),freeRamMiB:Math.round(freemem()/1048576),node:process.version},privacy:{networkDefault:'none',rawAudioKeptAfterNormalRun:false,transcriptKeptAfterNormalRun:false,temporaryAudioAndTranscriptFiles:true,temporaryCleanup:'attempted with finally; not secure erase or crash-proof',credentialRead:false},probes:{}};
 const p=report.probes;
 p.ffmpeg=result(runBounded('ffmpeg',['-version']));
 p.ffplay=result(runBounded('ffplay',['-version']));
 p.modelRuntime={state:'BLOCKED_AUTHORIZED_REAL_GATEWAY_AND_EFFECTIVE_POLICY_REQUIRED'};
 p.liveVoice={state:'BLOCKED_CONTINUOUS_CAPTURE_WAKE_AEC_MODEL_REALTIME_PLAYBACK_REQUIRED'};
 p.sapi=options['--sapi']?sapi(options,lang):{state:'NOT_REQUESTED'};
 p.gateway=options['--gateway-health']?await probeHealth(options['--gateway-health']):{state:'NOT_REQUESTED_NO_NETWORK'};
 p.asr={state:'BLOCKED_WHISPER_BINARY_OR_MODEL_REQUIRED'};
 privateTemp(dir=>{
  const fixture=join(root,'fixtures','voice','english_slt_diagnostic.wav');
  let input=options['--wav']?localFile(resolve(options['--wav']),{extension:'.wav'}):fixture;
  p.capture={state:'NOT_REQUESTED_MUTED'};
  p.flite=fliteDiagnostic('ffmpeg',dir);
  if(options['--capture-device']){
   const c=captureWindows({ffmpeg:'ffmpeg',device:options['--capture-device'],seconds:Number(options['--seconds']??5),consent:true,dir});
   p.capture={state:c.state,process:c.process??null};
   if(!c.output){p.pcm={state:'BLOCKED_UPSTREAM_CAPTURE'};p.asr={state:'BLOCKED_UPSTREAM_CAPTURE'};p.pocketsphinx={state:'BLOCKED_UPSTREAM_CAPTURE'};return}input=c.output
  }
  const n=normalizeWav('ffmpeg',input,dir);
  p.pcm={state:n.state,process:n.process,metrics:n.metrics??null,source:options['--capture-device']?'EXPLICIT_CAPTURE':options['--wav']?'EXPLICIT_WAV':'RETAINED_SYNTHETIC_FIXTURE'};
  if(n.state==='NORMALIZED_PCM_FILE'){
   p.recognitionAdmission=recognitionAdmission(n.metrics);
   if(p.recognitionAdmission.state==='ELIGIBLE_ENERGY_DIAGNOSTIC_ONLY'){
    p.pocketsphinx=pocketSphinxDiagnostic('ffmpeg',n.output,dir);
    p.asr=recognize({binary:options['--whisper-bin']?resolve(options['--whisper-bin']):null,model:options['--model']?resolve(options['--model']):null,audio:n.output,lang,reference:options['--reference-phrase']?phrases[lang]:(!options['--wav']&&!options['--capture-device']&&lang==='en-IN'?retainedEnglishReference:null),vadModel:options['--vad-model']?resolve(options['--vad-model']):null,dir});
   }else {p.asr=p.recognitionAdmission;p.pocketsphinx=p.recognitionAdmission}
  }else {p.asr={state:'BLOCKED_UPSTREAM_PCM'};p.pocketsphinx={state:'BLOCKED_UPSTREAM_PCM'}}
 });
 return report
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 try{
  const options=parseArgs(process.argv.slice(2)),r=await doctor(options);
  console.log(JSON.stringify(r,null,2));
  // Deliberate nonzero: no diagnostic combination certifies production.
  process.exitCode=2
 }catch{console.error('BLOCKED: invalid options, missing/untrusted input, or host probe failed; no production certification. See docs/HOST_STAGING.md.');process.exitCode=1}
}
