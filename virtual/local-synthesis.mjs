// One-shot exact female locale speech WAV. No voice fallback or implicit playback.
import {mkdtemp,writeFile,readFile,lstat,rm} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {localFile} from '../host/probes.mjs';
import {readWav,writeWav,rms} from './voice-pipeline.mjs';
import {runDecoder,MAX_WAV_BYTES} from './local-voice.mjs';
const error=(code,message)=>Object.assign(Error(message),{code});
const require=(v,code,message)=>{if(!v)throw error(code,message)};
const helper=fileURLToPath(new URL('../host/windows-sapi-local.ps1',import.meta.url));
const inventoryHelper=fileURLToPath(new URL('../host/windows-sapi-voices.ps1',import.meta.url));
export const voiceNameValid=n=>typeof n==='string'&&n.length>=1&&n.length<=128&&n.trim()===n&&!n.startsWith('-')&&!/[\x00-\x1f\x7f]/.test(n);
export const SPEAK_LOCALES=Object.freeze(['hi-IN','ur-IN','en-IN']);
export function synthesisConfig(binary,{timeoutMs=30000}={}){
 require(Number.isInteger(timeoutMs)&&timeoutMs>=50&&timeoutMs<=30000,400,'invalid synthesis timeout');
 try{return Object.freeze({binary:localFile(binary,{maxBytes:512*1024*1024}),timeoutMs})}catch{throw error(400,'explicit trusted local PowerShell executable required')}
}
export function synthesisInput(text,locale){
 require(SPEAK_LOCALES.includes(locale),400,'exact female voice locale required; no automatic Hinglish or male fallback');
 require(typeof text==='string'&&text.trim()&&text.length<=500&&!/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(text),400,'synthesis text must be 1–500 characters');return text.trim()
}
async function bounded(path,limit){
 const s=await lstat(path);require(s.isFile()&&!s.isSymbolicLink()&&s.size>0&&s.size<=limit,502,'invalid synthesis output');const b=await readFile(path);require(b.length<=limit,502,'oversized synthesis output');return b
}
export async function listFemaleVoices(config,signal,runner=runDecoder){
 if(signal?.aborted)throw error(409,'voice inventory cancelled');
 const dir=await mkdtemp(join(tmpdir(),'ayat-voices-'));
 try{
  const output=join(dir,'voices.json');await runner(config.binary,['-NoProfile','-NonInteractive','-File',inventoryHelper,'-OutputFile',output],{cwd:dir,timeoutMs:Math.min(config.timeoutMs,8000),signal});
  if(signal?.aborted)throw error(409,'voice inventory cancelled');
  let data;try{data=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await bounded(output,32768)))}catch{throw error(502,'invalid voice inventory')}
  require(Array.isArray(data)&&data.length<=100&&data.every(v=>v?.gender==='Female'&&SPEAK_LOCALES.includes(v.locale)&&voiceNameValid(v.name)),502,'invalid female voice inventory');
  const map=new Map();for(const v of data)map.set(v.locale+'\0'+v.name,{name:v.name,locale:v.locale});return [...map.values()]
 }finally{await rm(dir,{recursive:true,force:true,maxRetries:3,retryDelay:50})}
}
export async function synthesize(config,text,locale,signal,runner=runDecoder,voiceName){
 text=synthesisInput(text,locale);require(voiceName===undefined||voiceNameValid(voiceName),400,'invalid exact voice name');
 if(signal?.aborted)throw error(409,'speech synthesis cancelled');
 const dir=await mkdtemp(join(tmpdir(),'ayat-tts-'));
 try{
  const input=join(dir,'text.txt'),output=join(dir,'speech.wav'),meta=join(dir,'voice.json');
  await writeFile(input,text,{mode:0o600,flag:'wx'});
  if(signal?.aborted)throw error(409,'speech synthesis cancelled');
  try{await runner(config.binary,['-NoProfile','-NonInteractive','-File',helper,'-Locale',locale,'-TextFile',input,'-OutputFile',output,'-MetadataFile',meta,...(voiceName!==undefined?['-VoiceName',voiceName]:[])],{cwd:dir,timeoutMs:config.timeoutMs,signal})}
  catch(e){if(e.code===409||e.code===504)throw e;throw error(502,'exact female local voice unavailable or synthesis failed; no fallback')}
  if(signal?.aborted)throw error(409,'speech synthesis cancelled');
  let metadata,pcm;
  try{
   metadata=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await bounded(meta,1024)));
   require(metadata?.gender==='Female'&&metadata.culture===locale&&(voiceName===undefined||metadata.name===voiceName),502,'exact female voice metadata required');
   const wav=readWav(await bounded(output,MAX_WAV_BYTES));
   require(wav.durationMs>=100&&wav.durationMs<30000&&rms(wav.pcm)>30,502,'silent or invalid speech WAV');
   pcm=wav.pcm;
  }catch{throw error(502,'exact voice metadata or bounded speech WAV invalid')}
  if(signal?.aborted)throw error(409,'speech synthesis cancelled');
  return {wav:writeWav(pcm),locale,gender:'Female',source:'OWNER_CONFIGURED_WINDOWS_SAPI',identityVerified:false,productionCertified:false}
 }finally{await rm(dir,{recursive:true,force:true,maxRetries:3,retryDelay:50})}
}
