// One owner workstation, persistent local workspace and optional Chromium app window.
// No model installation, auto-login to external services, elevated privileges or shell execution.
import {randomUUID,randomBytes,timingSafeEqual} from 'node:crypto';
import {existsSync,lstatSync,readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {spawn} from 'node:child_process';
export function desktopSession(root){
 const marker=join(root,'desktop-session.txt');
 if(!existsSync(marker)){
  // Reserve the workspace directory first; races cannot overwrite the marker.
  const id=randomUUID();mkdirSync(join(root,id),{mode:0o700});
  try{writeFileSync(marker,id+'\n',{flag:'wx',mode:0o600})}catch(e){if(e.code!=='EEXIST')throw e}
 }
 const st=lstatSync(marker);if(!st.isFile()||st.isSymbolicLink()||st.size>40)throw Error('Invalid desktop workspace marker.');
 const id=readFileSync(marker,'utf8').trim();
 if(!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(id))throw Error('Invalid desktop workspace ID.');
 return id
}
export function bootstrapGrant(owner,{clock=Date.now}={}){
 const code=randomBytes(32).toString('hex'),expires=clock()+120000;let consumed=false;
 return {code,consume(value){
  if(consumed||clock()>=expires||typeof value!=='string'||!/^[a-f0-9]{64}$/.test(value)||!timingSafeEqual(Buffer.from(value,'hex'),Buffer.from(code,'hex')))return null;
  consumed=true;return owner
 }}
}
export function openDesktop(url,root,{platform=process.platform,env=process.env,exists=existsSync,launch=spawn}={}){
 if(platform!=='win32')return false;
 const prefixes=[env['ProgramFiles(x86)'],env.ProgramFiles,env.LOCALAPPDATA].filter(Boolean);
 const candidates=prefixes.flatMap(p=>[join(p,'Microsoft','Edge','Application','msedge.exe'),join(p,'Google','Chrome','Application','chrome.exe')]);
 const browser=candidates.find(p=>exists(p));if(!browser)return false;
 try{const child=launch(browser,['--app='+url,'--user-data-dir='+join(root,'desktop-browser-profile'),'--no-first-run','--disable-background-mode'],{stdio:'ignore',shell:false,detached:true,windowsHide:true});child.on('error',()=>console.error('Automatic browser window unavailable; use the printed local address and owner token.'));child.unref();return true}catch{return false}
}
