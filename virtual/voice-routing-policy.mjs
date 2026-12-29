// Unified voice routing & Bluetooth/device recovery policy (Rev31).
// Enforces exact Indian female speech policy for hi-IN, ur-IN, hinglish and en-IN.
// Never silently falls back to a male or robotic voice, and never starts offline LLMs.
export const VOICE_LOCALES=Object.freeze(['hi-IN','ur-IN','hinglish','en-IN']);

export function resolveVoiceRoute({locale,installedFemaleVoices=[],neuralCloudAuthorized=false,textReplyConsent=false}){
 if(!VOICE_LOCALES.includes(locale))return {state:'BLOCKED_UNSUPPORTED_LOCALE',mode:'none',voice:null,spoken:false};
 const targetLocale=locale==='hinglish'?'hi-IN':locale;
 const exact=installedFemaleVoices.filter(v=>v&&v.gender==='Female'&&v.locale===targetLocale);
 if(exact.length>0){
  return {state:'READY_LOCAL_FEMALE_VOICE',mode:'local_sapi_female',locale:targetLocale,voice:exact[0].name,spoken:true,fallback:'none'};
 }
 if(neuralCloudAuthorized){
  return {state:'READY_AUTHORIZED_NEURAL_CLOUD',mode:'authorized_cloud_female',locale:targetLocale,voice:null,spoken:true,fallback:'explicit_neural_only'};
 }
 if(textReplyConsent){
  return {state:'TEXT_REPLY_ONLY_CONSENTED',mode:'text_only',locale:targetLocale,voice:null,spoken:false,reason:'NO_EXACT_FEMALE_LOCAL_VOICE'};
 }
 return {state:'BLOCKED_NO_EXACT_FEMALE_VOICE',mode:'blocked',locale:targetLocale,voice:null,spoken:false,reason:'INSTALL_FEMALE_VOICE_OR_CONSENT_TEXT_REPLY'};
}

// Bounded Bluetooth / microphone / speaker disconnect recovery state machine.
export class AudioDeviceRecovery{
 constructor({maxRetries=3,cooldownMs=1000,now=Date.now}={}){
  this.maxRetries=maxRetries;this.cooldownMs=cooldownMs;this.now=now;
  this.reset();
 }
 reset(){
  this.state='IDLE';this.deviceId=null;this.retries=0;this.nextRetryAt=0;this.lastError='';
 }
 select(deviceId){
  if(typeof deviceId!=='string'||!deviceId.trim())throw Error('Device ID required.');
  this.deviceId=deviceId.trim();this.state='SELECTED';this.retries=0;this.nextRetryAt=0;this.lastError='';
  return this.status();
 }
 onDisconnect(reason='DEVICE_LOST'){
  this.lastError=String(reason||'DEVICE_LOST');
  if(this.retries>=this.maxRetries){this.state='BLOCKED_DEVICE_LOST';return this.status()}
  this.retries++;this.state='RECOVERING';this.nextRetryAt=this.now()+this.cooldownMs*this.retries;
  return this.status();
 }
 canRetry(){
  return this.state==='RECOVERING'&&this.now()>=this.nextRetryAt;
 }
 onRecovered(){
  this.state='SELECTED';this.retries=0;this.nextRetryAt=0;this.lastError='';
  return this.status();
 }
 status(){
  return {state:this.state,deviceId:this.deviceId,retries:this.retries,maxRetries:this.maxRetries,nextRetryAt:this.nextRetryAt,lastError:this.lastError};
 }
}

// Split streaming text into TTS-safe sentence chunks without splitting UTF-16 surrogates.
export function splitSpeechChunks(text,maxChars=240){
 if(typeof text!=='string'||!text.trim())return [];
 const clean=text.trim().toWellFormed();
 const chunks=[];let rest=clean;
 while(rest.length>0){
  if(rest.length<=maxChars){chunks.push(rest);break}
  let cut=rest.slice(0,maxChars).search(/[.!?\u0964\u06D4][^.!?\u0964\u06D4]*$/);
  if(cut>=40)cut+=1;
  else{
   const sp=rest.lastIndexOf(' ',maxChars);
   cut=sp>=40?sp:maxChars;
  }
  if(/[\uD800-\uDBFF]$/.test(rest.slice(0,cut)))cut-=1;
  const piece=rest.slice(0,cut).trim();
  if(piece)chunks.push(piece);
  rest=rest.slice(cut).trim();
 }
 return chunks;
}
