// Windows application distribution. Runtime files are outside the source gate;
// their exact publisher-derived pins are inside it. No network/bootstrap download.
import {createHash,randomUUID} from 'node:crypto';
import {createReadStream,existsSync,lstatSync,mkdirSync,readFileSync,realpathSync,cpSync,renameSync,rmSync,readdirSync} from 'node:fs';
import {dirname,join,resolve,relative,isAbsolute,sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
import {checkLatest} from '../scripts/gate-policy.mjs';
import {runBounded} from '../host/probes.mjs';
import {listFemaleVoices,synthesisConfig} from '../virtual/local-synthesis.mjs';
import {voiceConfig} from '../virtual/local-voice.mjs';
import {localSpeechCheck} from './speech-check.mjs';
const root=resolve(fileURLToPath(new URL('../../',import.meta.url)));
const pins=JSON.parse(readFileSync(new URL('./runtime-pins.json',import.meta.url),'utf8'));
const routerPins=JSON.parse(readFileSync(new URL('./router-pins.json',import.meta.url),'utf8'));
export const launchers=Object.freeze(['Install-AYAT.cmd','Start-AYAT.cmd','Start-AYAT-Text.cmd','Start-AYAT-Router.cmd','Check-AYAT.cmd','Open-AYAT-Preview.cmd','README-FIRST.txt']);
const fail=m=>{throw Error(m)};
const need=(condition,message)=>{if(!condition)fail(message)};
const plainDir=p=>{const s=lstatSync(p);need(s.isDirectory()&&!s.isSymbolicLink(),'Unsafe directory: '+p);return p};
const plainFile=p=>{const s=lstatSync(p);need(s.isFile()&&!s.isSymbolicLink(),'Unsafe file: '+p);return s};
function same(a,b){return process.platform==='win32'?a.toLowerCase()===b.toLowerCase():a===b}
function within(parent,child){const rel=relative(parent,child);return rel!==''&&!isAbsolute(rel)&&rel!=='..'&&!rel.startsWith('..'+sep)}
function walk(dir,prefix=''){
 plainDir(dir);let out=[];
 for(const item of readdirSync(dir,{withFileTypes:true})){
  const path=join(dir,item.name),name=prefix+item.name;
  need(!item.isSymbolicLink(),'Package links are not allowed: '+name);
  if(item.isDirectory())out.push(...walk(path,name+'/'));else{plainFile(path);out.push(name)}
 }
 return out.sort()
}
export async function fileHash(path){const h=createHash('sha256');for await(const b of createReadStream(path))h.update(b);return h.digest('hex')}
export function validatePinSet(m){
 need(m?.schema===1&&m.target==='win32-x64'&&m.speechOnly===true&&Array.isArray(m.files)&&m.files.length>0&&m.files.length<=100,'Invalid Windows runtime pins');
 const seen=new Set();
 for(const f of m.files){
  need(typeof f.path==='string'&&/^(node|whisper|models|licenses)\/[A-Za-z0-9][A-Za-z0-9._-]{0,120}$/.test(f.path)&&!f.path.endsWith('.')&&!f.path.endsWith(' ')&&Number.isSafeInteger(f.bytes)&&f.bytes>0&&f.bytes<512*1024*1024&&/^[a-f0-9]{64}$/.test(f.sha256),'Invalid pinned runtime member');
  const path=f.path.toLowerCase();need(!seen.has(path),'Duplicate runtime path');seen.add(path)
 }
 need(seen.has('node/node.exe')&&seen.has('whisper/whisper-cli.exe')&&seen.has('models/ggml-base.bin'),'Missing mandatory speech runtime');
 const vad='models/ggml-silero-v6.2.0.bin';
 need([...seen].filter(p=>p.startsWith('models/')).every(p=>p==='models/ggml-base.bin'||p===vad),'Unexpected model weight');
 need(seen.has(vad)===(m.vadModel===vad)&&(!seen.has(vad)||seen.has('licenses/silero-license.txt')),'Missing or undeclared VAD model or license');
 return m.files
}
export async function verifyRuntime(dir,m=pins){
 const files=validatePinSet(m),actual=walk(dir);
 need(JSON.stringify(actual)===JSON.stringify(files.map(f=>f.path).sort()),'Runtime payload incomplete or contains unexpected files');
 for(const f of files){
  const p=join(dir,...f.path.split('/'));need(plainFile(p).size===f.bytes,'Runtime size mismatch: '+f.path);
  need(await fileHash(p)===f.sha256,'Runtime checksum mismatch: '+f.path)
 }
 return {files:files.length,bytes:files.reduce((n,f)=>n+f.bytes,0)}
}
export async function verifyRouter(dir,m=routerPins){
 need(m?.schema===1&&m.target==='win32-x64'&&m.version==='3.8.56'&&Array.isArray(m.files)&&m.files.length===2,'Invalid router pins');
 const expected=['OMNIROUTE-LICENSE.txt','OmniRoute.3.8.56.exe'].sort();
 need(JSON.stringify(walk(dir))===JSON.stringify(expected)&&JSON.stringify(m.files.map(f=>f.path).sort())===JSON.stringify(expected),'Router payload missing or contains unexpected files');
 for(const f of m.files){
  const p=join(dir,f.path),st=plainFile(p);
  need(Number.isSafeInteger(f.bytes)&&f.bytes>0&&f.bytes===st.size&&/^[a-f0-9]{64}$/.test(f.sha256)&&await fileHash(p)===f.sha256,'Router payload checksum/size mismatch: '+f.path)
 }
 return {routerBytes:m.files.reduce((n,f)=>n+f.bytes,0),routerVersion:m.version}
}
export async function verifyPackage(folder=root){
 folder=resolve(folder);plainDir(folder);
 const app=plainDir(join(folder,'app')),runtime=plainDir(join(folder,'runtime')),router=plainDir(join(folder,'router'));
 need(same(realpathSync(app),app)&&same(realpathSync(runtime),runtime)&&same(realpathSync(router),router),'Package paths must not traverse links');
 // Reject runtime/state and extra trees that the virtual gate intentionally excludes.
 for(const name of ['.git','.ayat-virtual','.ayat-state','node_modules','docs/repeat'])need(!existsSync(join(app,name)),'Unexpected app state in distribution: '+name);
 walk(app);
 const gate=checkLatest(app);
 for(const f of launchers){
  const a=join(folder,f),b=join(app,'installer',f);plainFile(a);plainFile(b);
  need(readFileSync(a).equals(readFileSync(b)),'Outer launcher does not match verified source: '+f)
 }
 const payload=await verifyRuntime(runtime),onlineRouter=await verifyRouter(router);
 return {sourceDigest:gate.sourceDigest,tests:gate.testsPerCycle,cycles:gate.requestedCycles,...payload,...onlineRouter}
}
export function ensureDirectory(path){
 mkdirSync(path,{recursive:true,mode:0o700});plainDir(path);
 need(same(realpathSync(path),resolve(path)),'User directory must not traverse links: '+path);
 return path
}
export async function installBundle(source,base,verify=verifyPackage,version='Rev24'){
 need(['Rev24','Rev25','Rev26','Rev27','Rev28','Rev29','Rev30'].includes(version),'Unsupported installation version');
 source=resolve(source);base=resolve(base);
 need(!same(source,base)&&!within(source,base),'Choose an installation directory outside the extracted bundle');
 const receipt=await verify(source);
 ensureDirectory(base);
 const dest=join(base,version);
 need(!within(dest,source),'Extract a fresh bundle outside the installation target');
 if(existsSync(dest)){
  plainDir(dest);const existing=await verify(dest);
  need(receipt.sourceDigest===existing.sourceDigest,'Existing '+version+' installation is different. Move it aside manually; no overwrite.');
  return {path:dest,reused:true}
 }
 const stage=join(base,'.'+version+'-stage-'+randomUUID());mkdirSync(stage,{mode:0o700});
 try{
  for(const item of ['app','runtime','router',...launchers]){
   cpSync(join(source,item),join(stage,item),{recursive:true,errorOnExist:true,force:false,dereference:false})
  }
  const staged=await verify(stage);need(staged.sourceDigest===receipt.sourceDigest,'Staged source changed');
  need(!existsSync(dest),'Installation target appeared during setup; no overwrite');
  renameSync(stage,dest);return {path:dest,reused:false}
 }catch(e){rmSync(stage,{recursive:true,force:true});throw e}
}
export function launchPlan(folder,workspace,systemRoot,{textOnly=false}={}){
 const n=join(folder,'runtime','node','node.exe'),app=join(folder,'app','virtual','main.mjs'),w=join(folder,'runtime','whisper','whisper-cli.exe'),m=join(folder,'runtime','models','ggml-base.bin'),vad=join(folder,'runtime','models','ggml-silero-v6.2.0.bin'),ps=join(systemRoot,'System32','WindowsPowerShell','v1.0','powershell.exe');
 return {command:n,args:[app,'--desktop',...(textOnly?[]:['--owner-local-stt',w,m,'--owner-local-vad',vad,'--owner-windows-tts',ps])],cwd:workspace,whisper:w,vad,powershell:ps}
}
function windowsRoots(){
 need(process.platform==='win32'&&process.arch==='x64','This package targets Windows 11 x64. Use verify-package to inspect it on other platforms.');
 const local=process.env.LOCALAPPDATA,system=process.env.SystemRoot??process.env.SYSTEMROOT;
 need(typeof local==='string'&&isAbsolute(local)&&typeof system==='string'&&isAbsolute(system),'Windows local application or system folder unavailable');
 const owner=join(local,'AYAT'),ps=join(system,'System32','WindowsPowerShell','v1.0','powershell.exe');
 plainFile(ps);return {local,system,owner,ps}
}
function callSetup(folder,ps,mode,extra=[]){
 const helper=join(folder,'app','installer','windows-setup.ps1');
 plainFile(helper);const r=runBounded(ps,['-NoProfile','-NonInteractive','-File',helper,'-Mode',mode,...extra],{cwd:join(folder,'app'),timeout:20000,maxBuffer:32768});
 if(!r.ok)fail('Windows '+mode+' blocked: review PowerShell policy and normal-user privileges. No bypass was attempted.');
 return r.stdout.trim()
}
async function hostCheck(folder,roots,{textOnly=false,deep=false}={}){
 const plan=launchPlan(folder,roots.local,roots.system,{textOnly});
 const node=runBounded(plan.command,['--version'],{cwd:folder,timeout:10000,maxBuffer:32768});
 need(node.ok&&node.stdout.trim()==='v24.24.0','Bundled Node failed its version check');
 console.log('Node v24.24.0: actual executable started.');
 if(textOnly)return plan;
 const w=runBounded(plan.whisper,['--help'],{cwd:dirname(plan.whisper),timeout:10000,maxBuffer:131072});
 need(w.ok&&/whisper|usage/i.test(w.stdout+w.stderr),'Speech decoder cannot start. Check the Microsoft Visual C++ x64 runtime and Windows security policy. No automatic download. Start-AYAT-Text.cmd is available.');
 console.log('Whisper CPU decoder: actual executable started. STT and Silero VAD weight checksums verified.');
 if(deep){
  console.log('Running optional local file speech diagnostics. No microphone, playback or online service.');
  const report=await localSpeechCheck({voice:voiceConfig(plan.whisper,join(folder,'runtime','models','ggml-base.bin'),{timeoutMs:60000,vadModel:plan.vad}),tts:synthesisConfig(plan.powershell,{timeoutMs:15000})});
  console.log(JSON.stringify(report,null,2));
  console.log('Actual physical mic, speaker, other recognition languages and provider conversations require in-app owner checks.');
  if(report.state!=='LOCAL_FILE_DIAGNOSTICS_OBSERVED')process.exitCode=2;
  return plan
 }
 try{
  const voices=await listFemaleVoices(synthesisConfig(plan.powershell),new AbortController().signal);
  for(const locale of ['hi-IN','ur-IN','en-IN']){
   const names=voices.filter(v=>v.locale===locale).map(v=>v.name);
   console.log(locale+' female Windows voices: '+(names.join(', ')||'not installed (speech for this locale is blocked)'))
  }
 }catch{console.warn('Female Windows voice inventory unavailable; check System.Speech and PowerShell policy. No male fallback.')}
 console.log('Physical microphone, actual STT and female speech still need the in-app checks.');
 return plan
}
async function start(folder,roots,textOnly=false){
 callSetup(folder,roots.ps,'CheckOwner');
 const workspace=ensureDirectory(join(roots.owner,'CompleteWorkspace'));
 await hostCheck(folder,roots,{textOnly});
 const p=launchPlan(folder,workspace,roots.system,{textOnly});
 console.log('Opening AYAT. The backend terminal must remain open; use Ctrl+C to stop.');
 const child=spawn(p.command,p.args,{cwd:p.cwd,stdio:'inherit',shell:false,windowsHide:false});
 const hold=()=>{};process.on('SIGINT',hold);
 try{let code=await new Promise((ok,no)=>{child.once('error',no);child.once('exit',(status,signal)=>ok(status??(signal?1:0)))});if(code!==0)process.exitCode=code}
 finally{process.removeListener('SIGINT',hold)}
}
async function cli(){
 const mode=process.argv[2];need(process.argv.length===3&&['verify-package','install','start','text','router','check'].includes(mode),'Use verify-package, install, start, text, router or check.');
 const receipt=await verifyPackage(root);
 console.log('Verified application source, '+receipt.tests+' tests × '+receipt.cycles+' cycles, and '+receipt.files+' pinned runtime files ('+Math.round(receipt.bytes/1024/1024)+' MiB), plus separate OmniRoute '+receipt.routerVersion+' ('+Math.round(receipt.routerBytes/1024/1024)+' MiB).');
 if(mode==='verify-package')return;
 const roots=windowsRoots();callSetup(root,roots.ps,'CheckOwner');
 if(mode==='check'){await hostCheck(root,roots,{deep:true});return}
 if(mode==='router'){
  const exe=join(root,'router','OmniRoute.3.8.56.exe'),cwd=ensureDirectory(join(roots.owner,'RouterWorkspace'));
  // Launch only on the explicit owner action; no credentials, provider or model config supplied.
  console.log('Opening separate OmniRoute process. Configure loopback and your own free online provider; AYAT does not certify upstream behavior.');
  const child=spawn(exe,[],{cwd,stdio:'ignore',shell:false,detached:true,windowsHide:false});
  await new Promise((ok,no)=>{child.once('spawn',ok);child.once('error',no)});child.unref();return
 }
 if(mode==='install'){
  const r=await installBundle(root,join(roots.owner,'Apps'),verifyPackage,'Rev30');
  console.log(r.reused?'Verified the existing Rev30 installation.':'Installed '+r.path+' without touching existing projects.');
  try{console.log(callSetup(r.path,roots.ps,'Shortcut',['-LaunchPath',join(r.path,'Start-AYAT.cmd'),'-Version','Rev30']))}
  catch(e){console.warn('Start menu shortcut not created. Run Start-AYAT.cmd inside '+r.path+'. '+e.message)}
  await start(r.path,roots);return
 }
 await start(root,roots,mode==='text')
}
if(process.argv[1]&&same(resolve(process.argv[1]),fileURLToPath(import.meta.url)))cli().catch(e=>{console.error('AYAT setup blocked: '+e.message);process.exitCode=1});
