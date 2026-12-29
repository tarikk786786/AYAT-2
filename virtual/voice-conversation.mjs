// Explicit bounded, half-duplex local voice session. No storage, cloud, tools, or autonomous actions.
// One mic -> local STT -> text-only inference -> exact-locale local TTS -> next mic.
const speechLocales={'hi-IN':'hi-IN','ur-IN':'ur-IN','hinglish':'hi-IN','en-IN':'en-IN'};
const nonSpeech=s=>/^\s*(?:\[(?:blank_audio|silence|music|noise|inaudible|no speech)\]|\((?:silence|music|noise|inaudible|no speech)\))\s*[.!]?\s*$/i.test(s);
const bounded=(s,n)=>{const x=s.slice(0,n);return /[\uD800-\uDBFF]$/.test(x)?x.slice(0,-1):x};
const clean=(s,n)=>typeof s==='string'&&s.trim()&&!s.includes('\0')?bounded(s.trim().toWellFormed(),n):'';
const languageNames={'hi-IN':'Hindi','ur-IN':'Urdu','hinglish':'Hinglish','en-IN':'Indian English'};
export class VoiceConversation{
 constructor({capture,stopCapture,transcribe,think,speak,stopSpeaker,canRun,settle=null,notify=()=>{},now=Date.now,schedule=(fn,ms)=>globalThis.setTimeout(fn,ms),unschedule=id=>globalThis.clearTimeout(id)}){
  Object.assign(this,{capture,stopCapture,transcribe,think,speak,stopSpeaker,canRun,settle,notify,now,schedule,unschedule});this.active=false;this.spoken=true;this.idleWindows=0;this.sessionEpoch=0;this.phase='IDLE';this.generation=0;this.turn=0;this.previous=null;this.transcript='';this.reply='';this.timer=null;this.job=null;this.detail='Start an explicitly consented local voice session.';
 }
 report(phase,detail){this.phase=phase;this.detail=detail;this.notify({active:this.active,phase,detail,turn:this.turn,spoken:this.spoken,transcript:this.transcript,reply:this.reply})}
 live(g){
  if(!this.active||g!==this.generation)return false;
  if(this.now()>=this.deadline){this.stop('Session limit reached. Start another session explicitly.','COMPLETE');return false}
  if(!this.canRun(this.spoken)){this.stop('Owner scope or adapter readiness lost.','BLOCKED');return false}
  return true
 }
 stop(reason='Session stopped. Microphone and speaker released.',phase='STOPPED'){
  this.active=false;this.sessionEpoch++;this.generation++;this.job?.abort();this.job=null;if(this.timer!==null){this.unschedule(this.timer);this.timer=null}
  this.previous=null;this.transcript='';this.reply='';this.stopCapture();this.stopSpeaker();this.report(phase,reason)
 }
 start(language,{spoken=true}={}){
  if(!Object.hasOwn(speechLocales,language)||!this.canRun(spoken)||this.active)return false;
  this.spoken=spoken!==false;this.language=language;this.locale=speechLocales[language];this.turn=0;this.idleWindows=0;this.active=true;this.deadline=this.now()+300000;const session=++this.sessionEpoch;this.timer=this.schedule(()=>{if(session===this.sessionEpoch)this.stop('Five-minute session limit reached. Start again explicitly.','COMPLETE')},300000);void this.listen();return true
 }
 async listen(){
  if(!this.active)return;if(this.turn>=8||this.now()>=this.deadline){this.stop('Session limit reached. Start another session explicitly.','COMPLETE');return}
  if(!this.canRun(this.spoken)){this.stop('Owner scope or adapter readiness lost.','BLOCKED');return}
  const g=++this.generation;this.job?.abort();this.job=null;this.report('STARTING_MIC','Opening microphone. Speaker is off.');
  try{const ok=await this.capture();if(this.live(g)&&!ok&&this.phase==='STARTING_MIC')this.stop('Microphone unavailable or permission denied.','BLOCKED')}catch{if(this.live(g))this.stop('Microphone could not start.','BLOCKED')}
 }
 quietRetry(){
  if(++this.idleWindows>=3){this.stop('No sustained speech in three listening windows. Microphone released; start again explicitly.','COMPLETE');return}
  this.report('WAITING_FOR_SPEECH','No speech detected. Listening again; no audio sent to a model.');void this.listen()
 }
 captureState(state,reason=''){
  if(!this.active||!['STARTING_MIC','LISTENING'].includes(this.phase))return;
  if(state==='RECORDING'&&this.phase!=='LISTENING')this.report('LISTENING','Listening for a short turn. Speak naturally, then pause.');
  if(state==='NO_SPEECH'){this.quietRetry();return}
  if(['NO_VALID_CLIP','DEVICE_LOST','BLOCKED_CAPTURE','BLOCKED_OR_DENIED'].includes(state))this.stop('Microphone or audio capture blocked'+(reason?' · '+reason:'')+'. Check permissions, input device and audio settings.','BLOCKED')
 }
 async clip(blob){
  if(!this.active||this.phase!=='LISTENING')return false;
  const g=this.generation,job=new AbortController();this.job=job;this.turn++;this.transcript='';this.reply='';this.report('RECOGNIZING','Decoding local audio. No microphone active.');
  try{
   const transcript=clean(await this.transcribe(blob,this.language,job.signal),1000);
   if(!this.live(g))return false;if(!transcript||nonSpeech(transcript)){this.turn--;this.quietRetry();return false}this.idleWindows=0;this.transcript=transcript;this.report('THINKING','Sending unverified transcript to the selected text route.');
   const instruction='You are AYAT, a warm, respectful AI with an Indian Muslim female persona. Speak naturally in '+languageNames[this.language]+', using concise replies (max 450 characters). Do not claim real human identity, unverified memories, actions or device access. Be honest when uncertain.\n';
   const current='Current user message:\n'+transcript;
   const context=this.previous?'Previous turn for context only: '+JSON.stringify(this.previous)+'\n':'';
   // Preserve the complete current transcript; older context is optional.
   const prompt=instruction+(instruction.length+context.length+current.length<=2000?context:'')+current;
   const reply=clean(await this.think(prompt,job.signal),8000);
   if(!this.live(g))return false;if(!reply)throw Error('empty model response');this.reply=reply;this.previous={user:bounded(transcript,300),assistant:bounded(reply,300)};if(!this.spoken){this.report('TURN_COMPLETE','Text reply ready; resuming microphone without speech output.');void this.listen();return true}this.report('PREPARING_SPEECH','Preparing exact local female voice. Output is limited to 500 characters.');
   const ok=await this.speak(bounded(reply,500),this.locale);
   if(this.live(g)&&!ok)this.stop('Local female voice unavailable or audio playback blocked. Check speaker and voice installation.','BLOCKED');
   return ok;
  }catch(e){if(this.live(g)){const stage=this.phase==='RECOGNIZING'?'recognition':this.phase==='THINKING'?'model':'speech';const detail=({409:'Controller busy or turn cancelled. Wait for the pipeline to become idle.',429:'Request quota or capacity limit reached. Check the selected service; no automatic retry.',403:'Authorization denied. Recheck the connection and permissions.',504:'Request timed out. Check the selected adapter and retry manually.'})[e?.status];this.stop('Voice '+stage+' stage failed. '+(detail??'Inspect controller logs and retry after fixing it.'),'BLOCKED')}return false}
  finally{if(this.job===job)this.job=null}
 }
 speakerState(state,reason=''){
  if(!this.active||!['PREPARING_SPEECH','SPEAKING'].includes(this.phase))return;
  if(state==='PLAYBACK_STARTED')this.report('SPEAKING','Playing selected local female voice. Interrupt to speak now.');
  else if(state==='ENDED'){this.report('TURN_COMPLETE','Speech ended. Resuming listening.');void this.listen()}
  else if(state==='BLOCKED')this.stop('Female speech output blocked'+(reason?' · '+reason:'')+'. Check installed voices, browser sound permission and Windows output.','BLOCKED')
 }
 interrupt(){
  if(!this.active)return false;
  const processing=['RECOGNIZING','THINKING','PREPARING_SPEECH','INTERRUPTING'].includes(this.phase);
  this.report('INTERRUPTING','Cancelling the current turn before reopening the microphone.');const g=++this.generation;this.job?.abort();this.job=null;this.transcript='';this.reply='';this.stopCapture();this.stopSpeaker();
  if(processing&&this.settle){
   const job=new AbortController();this.job=job;
   void this.resumeAfterSettlement(g,job)
  }else void this.listen();
  return true
 }
 async resumeAfterSettlement(g,job){
  try{
   const ready=await this.settle(job.signal);
   if(!this.live(g)||job.signal.aborted)return;
   if(!ready){this.stop('Controller did not confirm an idle pipeline. Start again after checking the connection.','BLOCKED');return}
   if(this.job===job)this.job=null;void this.listen()
  }catch{if(this.live(g)&&!job.signal.aborted)this.stop('Could not confirm cancellation. Check the controller and start again.','BLOCKED')}
  finally{if(this.job===job)this.job=null}
 }
}
