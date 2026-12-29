import {encryptRecovery,decryptRecovery,MAX_ENVELOPE_CHARS} from './recovery-crypto.mjs';
import {VoiceConversation} from './voice-conversation.mjs';
import {LocalCapture} from './mic-capture.mjs';
import {Projection,previewBlocks,MicDiagnostic,SamplePlayback} from './projection.mjs';
const $=id=>document.getElementById(id),p=new Projection();let token='',epoch=0,overview=null,tab='Core',filter='All',timer=null,inflight=null,view='Browser',leaseEpoch=null,reply='',draft='',noteDraft='',artifactDraft='',askJob=null,replySource='',recoveryText='',recoveryInput='';
const nav=[['Core','◉'],['Canvas','▣'],['Pulse','≋'],['Radar','◎'],['Nexus','◇'],['Control','⚙']];
const groups={All:[],Now:['gateway.session','task.changed','voice.state','health.changed','effect.changed'],Past:['artifact.verified','effect.receipt','memory.changed'],Upcoming:['goal.changed','automation.state'],Trending:['source.observed'],Updates:['incident.changed','release.changed'],Required:['connector.changed','capability.changed','route.changed','effect.changed'],Automation:['automation.state','task.changed'],Logs:['health.changed','incident.changed','effect.receipt'],System:['device.changed','pair.changed','settings.changed','browser.changed']};
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function canWrite(){return !!token&&overview?.role==='owner'&&p.status==='FIXTURE_CONNECTED'}
function button(text,fn,active=false,disabled=!canWrite()){const b=el('button',text);b.disabled=disabled;b.setAttribute('aria-pressed',String(active));b.onclick=fn;return b}
function item(title,body,actions=[]){const a=el('div',undefined,'item');a.append(el('b',title),el('small',body));if(actions.length){const d=el('div',undefined,'controls');d.append(...actions);a.append(d)}return a}
function objects(type){return overview?.objects?.filter(x=>x.type===type)??[]}
let micDisplay={state:'MUTED',level:0},sampleDisplay='IDLE';
let micDevice='',micDevices=[],speakerDevice='',speakerDevices=[],deviceNotice='Default Windows microphone. Refresh to choose a different input.';
function getMicStream(){
 const media=globalThis.navigator?.mediaDevices;if(!media?.getUserMedia)throw Object.assign(Error('Microphone API unavailable'),{name:'NotSupportedError'});
 return media.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true,...(micDevice?{deviceId:{exact:micDevice}}:{})},video:false})
}
async function prepareSpeaker(audio){if(!speakerDevice)return;try{if(typeof audio.setSinkId!=='function')throw Error('unsupported');await audio.setSinkId(speakerDevice)}catch{throw Object.assign(Error('Selected audio output unavailable'),{voiceReason:'SPEAKER_OUTPUT_UNAVAILABLE'})}}
async function refreshMicDevices(){
 if(!audioAllowed()||conversation?.active)return;const g=epoch;
 try{const media=globalThis.navigator?.mediaDevices;if(!media?.enumerateDevices)throw Error('unavailable');const items=await media.enumerateDevices();if(g!==epoch||!audioAllowed()||tab!=='Core')return;micDevices=items.filter(x=>x.kind==='audioinput'&&typeof x.deviceId==='string'&&x.deviceId&&x.deviceId!=='default').slice(0,30).map((x,i)=>({id:x.deviceId,label:x.label||'Microphone '+(i+1)+' (permission required for name)'}));speakerDevices=items.filter(x=>x.kind==='audiooutput'&&typeof x.deviceId==='string'&&x.deviceId&&x.deviceId!=='default').slice(0,30).map((x,i)=>({id:x.deviceId,label:x.label||'Speaker '+(i+1)+' (permission required for name)'}));const lostSpeaker=speakerDevice&&!speakerDevices.some(x=>x.id===speakerDevice);deviceNotice=micDevices.length?micDevices.length+' audio input(s) listed locally. Select an input, then test the meter.':'No named microphone available. Allow microphone permission and recheck Windows input settings.';if((micDevice&&!micDevices.some(x=>x.id===micDevice))||lostSpeaker){stopAudio();deviceNotice='A selected audio device is no longer listed. Choose an available device or the system default explicitly; AYAT will not silently switch.'}}
 catch{if(g!==epoch)return;deviceNotice='Microphone enumeration unavailable. Check browser/Windows microphone access.'}if(g===epoch&&tab==='Core')renderSurface()
}
function micSelector(){const row=el('div',undefined,'controls'),select=el('select');select.setAttribute('aria-label','Microphone input');const def=el('option','System default microphone');def.value='';select.append(def);for(const d of micDevices){const option=el('option',d.label);option.value=d.id;select.append(option)}if(micDevice&&!micDevices.some(x=>x.id===micDevice)){const unavailable=el('option','Selected microphone unavailable');unavailable.value=micDevice;select.append(unavailable)}select.value=micDevice;select.disabled=!audioAllowed();select.onchange=()=>{if(!audioAllowed()||conversation?.active)return;stopAudio();micDevice=select.value;deviceNotice='Input selected for this session. Start the meter or record a test clip.';renderSurface()};const output=el('select');output.setAttribute('aria-label','Speaker output');const defaultOut=el('option','System default speaker / headphones');defaultOut.value='';output.append(defaultOut);for(const d of speakerDevices){const option=el('option',d.label);option.value=d.id;output.append(option)}if(speakerDevice&&!speakerDevices.some(x=>x.id===speakerDevice)){const unavailable=el('option','Selected speaker unavailable');unavailable.value=speakerDevice;output.append(unavailable)}output.value=speakerDevice;output.disabled=!audioAllowed();output.onchange=()=>{if(!audioAllowed()||conversation?.active)return;stopAudio();speakerDevice=output.value;deviceNotice='Output selected for this session. Play the test sample; if unsupported, choose Windows default.';renderSurface()};row.append(select,output,button('Refresh microphone devices',refreshMicDevices,false,!audioAllowed()));return row}
const audioStatus=(x)=>x.state+(x.reason?' · '+x.reason:'');
const mic=new MicDiagnostic({getStream:getMicStream,createContext:()=>new AudioContext(),notify:x=>{micDisplay=x;updateAudioDisplay()}});
const sample=new SamplePlayback({load:async signal=>{const r=await fetch('/api/voice/sample',{headers:{Authorization:'Bearer '+token},signal});if(!r.ok)throw Error('sample unavailable');return r.blob()},makeAudio:url=>new Audio(url),prepareAudio:prepareSpeaker,makeURL:blob=>URL.createObjectURL(blob),dropURL:url=>URL.revokeObjectURL(url),notify:x=>{sampleDisplay=audioStatus(x);updateAudioDisplay()}});
let conversation=null,conversationFence=null,conversationLanguage='hi-IN',conversationDisplay={active:false,phase:'IDLE',detail:'Start an explicitly consented local voice session.',turn:0,transcript:'',reply:''};
let ttsDraft='',ttsLocale='hi-IN',ttsDisplay='IDLE',ttsText=null,voiceTestText=null,voiceNames=[],voiceInventoryKnown=false,voiceInventoryJob=null,voiceInventoryNotice='Choose an exact installed voice or use the first matching female voice.',chosenVoices={};
const tts=new SamplePlayback({load:async(signal,input)=>{
 const {fence=overview?.audioFence,...body}=input;if(chosenVoices[input.locale])body.voiceName=chosenVoices[input.locale];
 const r=await fetch('/api/voice/synthesize',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-AYAT-Voice-Consent':'file-tts','X-AYAT-Audio-Fence':fence},body:JSON.stringify({id:crypto.randomUUID(),...body}),signal});
 if(!r.ok)throw Object.assign(Error('Local speech request failed'),{voiceReason:({409:'SPEECH_BUSY_OR_CANCELLED',429:'SPEECH_CAPACITY_LIMIT',403:'SPEECH_AUTHORIZATION_DENIED',504:'SPEECH_SYNTHESIS_TIMEOUT',502:'EXACT_FEMALE_VOICE_UNAVAILABLE'})[r.status]??'AUDIO_LOAD_OR_PLAYBACK_FAILED'});
 if(r.headers.get('Content-Type')!=='audio/wav'||r.headers.get('X-AYAT-Voice-Locale')!==input.locale||r.headers.get('X-AYAT-Voice-Gender')!=='Female')throw Error('Voice metadata mismatch');
 const b=await r.blob();if(b.size<44||b.size>964096)throw Error('Invalid speech WAV size');return b
},makeAudio:url=>new Audio(url),prepareAudio:prepareSpeaker,makeURL:blob=>URL.createObjectURL(blob),dropURL:url=>URL.revokeObjectURL(url),notify:x=>{ttsDisplay=audioStatus(x);updateReactor();conversation?.speakerState(x.state,x.reason);if(ttsText)ttsText.textContent=ttsDisplay+' · exact female locale requested; sound quality unverified';if(voiceTestText)voiceTestText.textContent='Voice test: '+ttsDisplay}});
let micText=null,micBar=null,sampleText=null;
let clipStatus='IDLE',clipStatusText=null;
const clipPlayer=new SamplePlayback({load:async(_signal,clip)=>clip,makeAudio:url=>new Audio(url),prepareAudio:prepareSpeaker,makeURL:b=>URL.createObjectURL(b),dropURL:u=>URL.revokeObjectURL(u),notify:x=>{clipStatus=audioStatus(x);if(clipStatusText)clipStatusText.textContent='Local clip playback: '+clipStatus}});
let captureText=null,conversationMicText=null,conversationMicBar=null,captureDisplay={state:'IDLE',level:0,seconds:0};
const capture=new LocalCapture({getStream:getMicStream,createContext:()=>new AudioContext(),makeNode:c=>new AudioWorkletNode(c,'ayat-capture',{numberOfInputs:1,numberOfOutputs:1,outputChannelCount:[1]}),notify:x=>{const changed=captureDisplay.state!==x.state;captureDisplay=x;conversation?.captureState(x.state,x.reason);if(changed)Promise.resolve().then(()=>{if(tab==='Core')renderSurface()});updateAudioDisplay();if(captureText)captureText.textContent=audioStatus(x)+' · '+x.seconds.toFixed(1)+' s · '+Math.round(x.level*100)+'% RMS'},onClip:bytes=>{if(conversation?.active){const clip=new Blob([bytes],{type:'audio/wav'});bytes.fill(0);void conversation.clip(clip);return}if(audioAllowed()&&tab==='Core'){voiceFile=new Blob([bytes],{type:'audio/wav'});voiceNotice=overview?.fileSpeech?.enabled?'Microphone clip prepared locally. Play it to check audio or click Transcribe to consent; no audio sent yet.':'Microphone clip prepared locally. Play to verify microphone and speaker. Configure the local STT decoder before transcription.';renderSurface()}bytes.fill(0)}});
let voiceFile=null,voiceLanguage='hi-IN',voiceReview='',voiceJob=null,voiceNotice='Choose a local PCM WAV file.';
let reactorView='';
function updateReactor(){
 const live=audioAllowed(),record=live&&captureDisplay.state==='RECORDING',meter=live&&micDisplay.state==='MEASURING';
 let mode='offline',label='DISCONNECTED',level=0;
 if(p.status==='FIXTURE_CONNECTED'&&overview){
  mode=overview.stopped?'stopped':'ready';label=overview.stopped?'STOPPED':'READY';
  if(live){
   if(record||meter){mode='listen';label=record?'LISTENING':'MIC METER';const measured=record?captureDisplay.level:micDisplay.level;level=Number.isFinite(measured)?Math.max(0,Math.min(5,Math.ceil(measured*5))):0}
   else if(ttsDisplay==='PLAYBACK_STARTED'||conversationDisplay.phase==='SPEAKING'){mode='speak';label='SPEAKING'}
   else if(conversationDisplay.active){mode=['RECOGNIZING','THINKING','PREPARING_SPEECH'].includes(conversationDisplay.phase)?'process':'ready';label=conversationDisplay.phase.replaceAll('_',' ')}
   else if(overview.compute&&overview.compute!=='IDLE'){mode='process';label='PROCESSING'}
  }
 }
 const next=mode+':'+level+':'+label;
 if(next===reactorView)return;reactorView=next;
 $('reactor').setAttribute('data-mode',mode);$('reactor').setAttribute('data-level',String(level));$('companionVoice').textContent=label;
}
function updateAudioDisplay(){updateReactor();const c=$('companionMic');if(c)c.textContent=micDisplay.state==='MEASURING'?'Meter measuring':captureDisplay.state==='RECORDING'?'Recording':'Off / not verified';if(micText)micText.textContent=audioStatus(micDisplay)+' · '+Math.round(micDisplay.level*100)+'% RMS';if(micBar)micBar.value=micDisplay.level;if(sampleText)sampleText.textContent=sampleDisplay+' · retained English diagnostic, not target live voice';if(conversationMicText)conversationMicText.textContent=audioStatus(captureDisplay)+' · '+captureDisplay.seconds.toFixed(1)+' s · '+Math.round(captureDisplay.level*100)+'% RMS';if(conversationMicBar)conversationMicBar.value=captureDisplay.level}
function clearVoice(){clipPlayer.stop();capture.cancel();if(voiceJob){voiceJob.controller.abort();voiceJob=null}voiceFile=null;voiceReview='';voiceNotice='Choose a local PCM WAV file.'}
function stopAudio(){voiceInventoryJob?.controller.abort();voiceInventoryJob=null;if(conversation?.active)conversation.stop();mic.stop();sample.stop();tts.stop();ttsDraft='';clearVoice()}
async function startFileStt(){
 if(!audioAllowed()||!overview?.fileSpeech?.enabled||voiceJob||askJob||!voiceFile)return;
 clipPlayer.stop();capture.cancel();const file=voiceFile,language=voiceLanguage,g=epoch,job={controller:new AbortController()};
 voiceFile=null;voiceReview='';voiceJob=job;voiceNotice='Decoding owner-selected audio locally…';renderSurface();
 const timeout=setTimeout(()=>job.controller.abort(),125000);
 try{
  const r=await fetch('/api/voice/transcribe',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'audio/wav','X-AYAT-Voice-Consent':'file-stt','X-AYAT-Language':language,'X-AYAT-Request-ID':crypto.randomUUID(),'X-AYAT-Audio-Fence':overview.audioFence},body:file,signal:job.controller.signal});
  const x=await r.json();if(!r.ok)throw Error(x.error??'Voice request failed');
  if(g!==epoch||voiceJob!==job||job.controller.signal.aborted)return;
  if(x.state!=='TRANSCRIPT_REVIEW_REQUIRED'||typeof x.text!=='string'||!x.text.trim()||x.text.length>1000)throw Error('Invalid transcript response');
  voiceReview=x.text;voiceNotice='Unverified transcript. Review and correct it before sending any text to the model.';
 }catch(e){if(g===epoch&&voiceJob===job)voiceNotice=job.controller.signal.aborted?'Local transcription cancelled':e.message}
 finally{clearTimeout(timeout);if(voiceJob===job){voiceJob=null;if(g===epoch){await refresh(true);if(g===epoch)renderSurface()}}}
}
function exactLocale(language){return language==='hinglish'?'hi-IN':language}
function conversationReady(spoken=true){return audioAllowed()&&tab==='Core'&&overview?.fileSpeech?.enabled===true&&overview?.inference?.enabled===true&&(!spoken||(overview?.femaleSpeech?.enabled===true&&(!voiceInventoryKnown||voiceNames.some(v=>v.locale===exactLocale(conversationLanguage)))))}
// Abort the old turn first; poll only controller metadata, never resend audio/text.
async function settleVoice(signal){
 const g=epoch,expected=conversationFence,probe=new AbortController(),cancel=()=>probe.abort();
 if(signal.aborted)return false;
 signal.addEventListener('abort',cancel,{once:true});
 const timeout=setTimeout(cancel,5000);
 try{
  while(!probe.signal.aborted&&g===epoch){
   const path=p.stream?'/api/overview?stream='+encodeURIComponent(p.stream)+'&cursor='+p.cursor:'/api/overview';
   const state=await api(path,undefined,probe.signal);
   if(probe.signal.aborted||g!==epoch||state.stopped||state.audioFence!==expected||state.compute==='OWNER_ONLY')return false;
   if(state.compute==='IDLE')return true;
   await new Promise(r=>setTimeout(r,100))
  }
  return false
 }catch{return false}
 finally{clearTimeout(timeout);signal.removeEventListener('abort',cancel)}
}
conversation=new VoiceConversation({
 capture:()=>capture.start({speechOnly:true}),stopCapture:()=>capture.cancel(),stopSpeaker:()=>tts.stop(),canRun:conversationReady,settle:settleVoice,
 transcribe:async(blob,language,signal)=>{
  const r=await fetch('/api/voice/transcribe',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'audio/wav','X-AYAT-Voice-Consent':'file-stt','X-AYAT-Language':language,'X-AYAT-Request-ID':crypto.randomUUID(),'X-AYAT-Audio-Fence':conversationFence},body:blob,signal});
  const x=await r.json();if(!r.ok)throw Object.assign(Error('local recognition failed'),{status:r.status});if(x.state!=='TRANSCRIPT_REVIEW_REQUIRED'||typeof x.text!=='string')throw Error('invalid recognition response');return x.text
 },
 think:async(text,signal)=>{const x=await api('/api/inference',{id:crypto.randomUUID(),text},signal,{'X-AYAT-Audio-Fence':conversationFence});if(typeof x.answer!=='string')throw Error('local response failed');return x.answer},
 speak:(text,locale)=>tts.play({text,locale,fence:conversationFence}),
 notify:x=>{conversationDisplay=x;if(tab==='Core')renderSurface();renderCompanion()}
});
function conversationPanel(){
 const online=overview?.inference?.mode==='online-router',x=conversationDisplay,ready=conversationReady(),card=item('Hands-free local conversation',x.phase+' · '+x.detail);
 card.append(el('small','Half-duplex: mic closes before processing and speaking. Explicit session consent sends captured audio to the local decoder and unreviewed text '+(online?'to the selected online router, which may forward it to your configured provider.':'to the separately configured local model.')+' No tools or accounts. Ends after 8 turns, 5 minutes, or three quiet listening windows. Stop at any time.'));
 if(x.active){
  conversationMicText=el('small');conversationMicBar=el('progress');conversationMicBar.max=1;conversationMicBar.setAttribute('aria-label','Conversation microphone level');card.append(el('small','Turn '+x.turn+' / 8 · '+(x.spoken===false?'text replies only':'female speech output')),conversationMicText,conversationMicBar);updateAudioDisplay();card.append(button('Interrupt / speak again',()=>conversation.interrupt(),false,false),button('Stop conversation',()=>conversation.stop(),false,false));
  if(x.phase==='LISTENING')card.append(button('Finish voice turn',()=>capture.finish(),false,false));
  if(x.transcript)card.append(item('You · unverified transcript',x.transcript));
  if(x.reply)card.append(item('AYAT · '+(online?'online router text':'local model text'),x.reply));
 }else{
  const language=el('select');language.setAttribute('aria-label','Conversation language');for(const [v,label] of [['hi-IN','Hindi'],['ur-IN','Urdu (exact female Urdu voice required)'],['hinglish','Hinglish · Hindi female speech'],['en-IN','Indian English']]){const o=el('option',label);o.value=v;language.append(o)}language.value=conversationLanguage;language.onchange=()=>{conversationLanguage=language.value;renderSurface()};
  const start=spoken=>{if(!conversationReady(spoken)||askJob||voiceJob||voiceInventoryJob)return;stopAudio();conversationFence=overview.audioFence;conversation.start(conversationLanguage,{spoken})};
  const checks=[overview?.fileSpeech?.enabled?'STT configured':'STT unavailable',overview?.inference?.enabled?'Model route configured':'Connect model in Control; no LLM is installed or started by voice setup',!overview?.femaleSpeech?.enabled?'Female voice adapter unavailable':voiceInventoryKnown?(voiceNames.some(v=>v.locale===exactLocale(conversationLanguage))?'Matching female voice found':'No matching female voice installed; select another language or install the voice in Windows Settings'):'Female voice inventory not yet checked'];
  const locale=exactLocale(conversationLanguage),names=el('select');names.setAttribute('aria-label','Conversation female voice');const defaultName=el('option','First exact-locale female voice');defaultName.value='';names.append(defaultName);for(const v of voiceNames.filter(v=>v.locale===locale)){const o=el('option',v.name);o.value=v.name;names.append(o)}names.value=chosenVoices[locale]??'';names.onchange=()=>{if(!audioAllowed()||conversation?.active)return;tts.stop();chosenVoices[locale]=names.value};names.disabled=!audioAllowed()||!overview?.femaleSpeech?.enabled;
  const testText={'hi-IN':'नमस्ते तारिक। क्या आप मेरी आवाज़ सुन पा रहे हैं?','ur-IN':'السلام علیکم طارق، کیا آپ میری آواز سن پا رہے ہیں؟','en-IN':'Hello Tarik. Can you hear my voice clearly?'};
  voiceTestText=el('small','Voice test: '+ttsDisplay);
  const testVoice=button('Test selected female voice',async()=>{if(!audioAllowed()||!overview?.femaleSpeech?.enabled||conversation?.active||voiceInventoryJob||askJob||voiceJob)return;mic.stop();sample.stop();clearVoice();await tts.play({text:testText[locale],locale})},false,!audioAllowed()||!overview?.femaleSpeech?.enabled||!!voiceInventoryJob||!!askJob||!!voiceJob||(voiceInventoryKnown&&!voiceNames.some(v=>v.locale===locale)));
  card.append(language,el('small',checks.join(' · ')),names,testVoice,voiceTestText,button('Check installed female voices',loadVoiceNames,false,!audioAllowed()||!overview?.femaleSpeech?.enabled||!!voiceInventoryJob||!!askJob||!!voiceJob),button('Start local conversation (consent)',()=>start(true),false,!ready||!!askJob||!!voiceJob||!!voiceInventoryJob),button('Start listening with text replies (consent)',()=>start(false),false,!conversationReady(false)||!!askJob||!!voiceJob||!!voiceInventoryJob),el('small',voiceInventoryNotice));
 }
 return card
}
async function loadVoiceNames(){
 if(!audioAllowed()||!overview?.femaleSpeech?.enabled||voiceInventoryJob||conversation?.active||voiceJob||askJob)return;
 const job={controller:new AbortController(),epoch};voiceInventoryJob=job;voiceInventoryNotice='Checking installed female voices…';renderSurface();
 const timeout=setTimeout(()=>job.controller.abort(),10000);
 try{const x=await api('/api/voice/voices',{},job.controller.signal,{'X-AYAT-Voice-Consent':'voice-list'});if(voiceInventoryJob!==job||job.epoch!==epoch)return;
  if(!Array.isArray(x.voices)||x.voices.length>100||x.voices.some(v=>typeof v.name!=='string'||v.name.length>128||!['hi-IN','ur-IN','en-IN'].includes(v.locale)))throw Error('Invalid voice inventory.');
  voiceNames=x.voices;voiceInventoryKnown=true;chosenVoices=Object.fromEntries(Object.entries(chosenVoices).filter(([locale,name])=>voiceNames.some(v=>v.locale===locale&&v.name===name)));voiceInventoryNotice=voiceNames.length?'Choose a voice for the selected language.':'No supported exact-locale female voices installed. Add one in Windows Speech settings.';
 }catch(e){if(voiceInventoryJob===job)voiceInventoryNotice=e.message}
 finally{clearTimeout(timeout);if(voiceInventoryJob===job){voiceInventoryJob=null;renderSurface()}}
}
function synthesisPanel(){
 const enabled=audioAllowed()&&overview?.femaleSpeech?.enabled===true;
 const card=item('Local female speech',(overview?.femaleSpeech?.state??'DISABLED')+' · Exact installed Windows female Hindi, Urdu or Indian English voice only. No male or locale fallback.');
 if(!enabled)return card;
 const editor=el('textarea');editor.setAttribute('aria-label','Speech output text');editor.maxLength=500;editor.value=ttsDraft;
 const locale=el('select');locale.setAttribute('aria-label','Female voice locale');for(const [v,label] of [['hi-IN','Hindi (India)'],['ur-IN','Urdu (India)'],['en-IN','English (India)']]){const option=el('option',label);option.value=v;locale.append(option)}locale.value=ttsLocale;locale.onchange=()=>{ttsLocale=locale.value;tts.stop();renderSurface()};
 const named=el('select');named.setAttribute('aria-label','Installed female voice');const defaultVoice=el('option','First exact-locale female voice');defaultVoice.value='';named.append(defaultVoice);
 for(const v of voiceNames.filter(v=>v.locale===ttsLocale)){const o=el('option',v.name);o.value=v.name;named.append(o)}named.value=chosenVoices[ttsLocale]??'';named.onchange=()=>{chosenVoices[ttsLocale]=named.value;tts.stop()};
 const play=button('Speak selected text',async()=>{if(!audioAllowed()||!overview?.femaleSpeech?.enabled||!ttsDraft.trim()||ttsDraft.length>500)return;mic.stop();sample.stop();clearVoice();await tts.play({text:ttsDraft,locale:ttsLocale});await refresh(true)},false,!ttsDraft.trim()||ttsDraft.length>500);
 editor.oninput=()=>{ttsDraft=editor.value;play.disabled=!ttsDraft.trim()||ttsDraft.length>500};
 ttsText=el('small',ttsDisplay+' · exact female locale requested; sound quality unverified');
 const actions=el('div',undefined,'controls');actions.append(button('Use current reply',()=>{ttsDraft=reply;renderSurface()},false,!reply||reply.length>500),play,button('Stop spoken output',()=>tts.stop(),false,false));
 card.append(editor,locale,button('List installed female voices',loadVoiceNames,false,!!voiceInventoryJob||!!voiceJob||!!askJob),named,el('small',voiceInventoryNotice),actions,ttsText);return card
}
function voicePanel(){
 const recordEnabled=audioAllowed(),enabled=recordEnabled&&overview?.fileSpeech?.enabled===true;
 const panel=el('div',undefined,'item');panel.append(el('b','Local speech file'),el('small',(overview?.fileSpeech?.state??'DISABLED')+' · '+(enabled?(overview.fileSpeech.vad==='SILERO_DECODER_CONFIGURED_UNVERIFIED'?'Silero decoder VAD configured; accuracy unverified. ':'Owner-configured decoder; accuracy unverified. ')+'Select a 16 kHz mono PCM16 WAV, under 30 seconds.':'Decoder disabled or unavailable; local microphone recording and playback remain available. No audio sent.')));
 const file=el('input');file.type='file';file.accept='.wav,audio/wav';file.setAttribute('aria-label','Select local speech WAV');file.disabled=!enabled||!!voiceJob;
 file.onchange=()=>{capture.cancel();voiceReview='';voiceFile=null;const f=file.files?.[0];if(!f||!Number.isFinite(f.size)||f.size<=0||f.size>964096||!(/\.wav$/i.test(f.name??''))){voiceNotice='Select a bounded WAV file.'}else{voiceFile=f;voiceNotice='WAV selected; click Transcribe to consent.'}renderSurface()};
 const locale=el('select');locale.setAttribute('aria-label','Speech language');locale.disabled=!enabled||!!voiceJob;
 for(const [v,label] of [['hi-IN','Hindi'],['ur-IN','Urdu'],['hinglish','Hinglish (auto)'],['en-IN','Indian English']]){const o=el('option',label);o.value=v;locale.append(o)}locale.value=voiceLanguage;locale.onchange=()=>{voiceLanguage=locale.value;voiceReview='';renderSurface()};
 const actions=el('div',undefined,'controls');actions.append(button('Transcribe selected WAV',startFileStt,false,!enabled||!voiceFile||!!voiceJob||!!askJob),button('Discard voice input',()=>{clearVoice();renderSurface()},false,!canWrite()||!(voiceFile||voiceJob||voiceReview)));
 captureText=el('small',audioStatus(captureDisplay)+' · '+captureDisplay.seconds.toFixed(1)+' s');
 const recording=['RECORDING','PERMISSION_PENDING'].includes(capture.state);
 const captureControls=el('div',undefined,'controls');captureControls.append(button('Record microphone clip',async()=>{if(!audioAllowed()||voiceJob||askJob)return;mic.stop();sample.stop();tts.stop();clearVoice();const pending=capture.start();renderSurface();await pending;if(tab==='Core')renderSurface()},false,!recordEnabled||!!voiceJob||!!askJob||recording),button('Finish recording',()=>{capture.finish();renderSurface()},false,capture.state!=='RECORDING'),button('Discard recording',()=>{clearVoice();renderSurface()},false,!recording));
 clipStatusText=el('small','Local clip playback: '+clipStatus);
 const clipActions=el('div',undefined,'controls');clipActions.append(button('Play recorded clip',async()=>{if(!audioAllowed()||!voiceFile||voiceJob||askJob||recording)return;mic.stop();sample.stop();tts.stop();await clipPlayer.play(voiceFile)},false,!recordEnabled||!voiceFile||!!voiceJob||!!askJob||recording),button('Stop recorded clip',()=>clipPlayer.stop(),false,false));
 panel.append(captureControls,captureText,el('small','Recording is browser-local, up to 15 seconds. Energy endpoint is diagnostic only. No automatic transmission or continuous listening.'),clipActions,clipStatusText,file,locale,actions,el('small',voiceNotice));
 if(voiceReview){const edit=el('textarea');edit.value=voiceReview;edit.setAttribute('aria-label','Review speech transcript');edit.maxLength=1000;edit.oninput=()=>{voiceReview=edit.value};panel.append(edit,button(overview?.inference?.mode==='online-router'?'Send reviewed text to online router':'Send reviewed text to local model',async()=>{const t=voiceReview.trim();if(!t||t.length>1000){msg('Review a bounded transcript first');return}if(!audioAllowed()||!overview?.inference?.enabled||askJob)return;clearVoice();await askLocal(t)},false,!enabled||!overview?.inference?.enabled||!!askJob))}
 return panel
}
// Read-only browser preview; frames are volatile object URLs, never in journal.
let previewJob=null,previewURL=null,previewTimer=null,previewStatus='IDLE',previewAt=0;
function renderPreview(){
 const hosts=[$('livePreview'),$('workPreview')].filter(Boolean);
 for(const host of hosts){
  host.replaceChildren();
  if(host===$('workPreview')&&(tab!=='Canvas'||view!=='Browser'))continue;
  if(!previewJob&&!previewURL){if(host===$('workPreview'))host.append(item('Live browser viewport',overview?.liveBrowser?.enabled?'Configured isolated browser. Take a lease, then start preview.':'Not configured. Add the owner-selected local browser launch option; no external tab is being captured.'));else if(previewStatus!=='IDLE')host.append(el('small','Browser preview: '+previewStatus));continue}
  const card=item('Read-only browser preview',previewStatus+(previewAt?' · '+new Date(previewAt).toLocaleTimeString():'')+' · selected local tab only');
  if(previewURL){const image=el('img');image.src=previewURL;image.alt='Current owner-authorized local tab screenshot';image.className='live-frame';const frameURL=previewURL;image.onerror=()=>{if(previewURL===frameURL)stopPreview('IMAGE DECODE BLOCKED')};card.append(image)}
  card.append(button('Stop browser preview',()=>stopPreview('STOPPED'),false,false));host.append(card)
 }
}
function stopPreview(state='IDLE'){
 if(previewJob){previewJob.controller.abort();previewJob=null}if(previewTimer!==null){clearTimeout(previewTimer);previewTimer=null}
 if(previewURL){URL.revokeObjectURL(previewURL);previewURL=null}previewAt=0;previewStatus=state;renderPreview()
}
async function startPreview(){
 if(!canWrite()||!overview?.liveBrowser?.eligible||previewJob)return;
 const job={epoch:overview.liveBrowser.epoch,controller:new AbortController(),deadline:Date.now()+30000};previewJob=job;previewStatus='REQUESTING FRAME';renderPreview();
 async function next(){
  if(previewJob!==job)return;
  if(Date.now()>=job.deadline||!canWrite()||!overview?.liveBrowser?.eligible||overview.liveBrowser.epoch!==job.epoch){stopPreview('LEASE ENDED');return}
  try{
   const r=await fetch('/api/browser/frame',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-AYAT-Preview-Consent':'read-only-frame'},body:JSON.stringify({epoch:job.epoch}),signal:job.controller.signal});
   if(!r.ok||r.headers.get('Content-Type')!=='image/jpeg')throw Error('browser frame unavailable');const b=await r.blob();
   if(previewJob!==job)return;if(b.size<16||b.size>524288)throw Error('bounded browser frame required');
   const url=URL.createObjectURL(b);if(previewURL)URL.revokeObjectURL(previewURL);previewURL=url;previewAt=Date.now();previewStatus='FRAME RECEIVED';renderPreview();
   previewTimer=setTimeout(next,1000)
  }catch{if(previewJob===job)stopPreview('BLOCKED OR LEASE ENDED')}
 }
 await next()
}
function checkPreview(next){
 if(previewJob&&(!next?.eligible||next.epoch!==previewJob.epoch))stopPreview('LEASE CHANGED')
}
let mcpJob=null,mcpNames=[],mcpNotice='Discovery by default. No account access.',mcpArgs='{}',mcpStage=null,mcpResult='';
function clearMcp(){if(mcpJob){mcpJob.controller.abort();mcpJob=null}if(mcpStage&&token){const id=mcpStage.id;void fetch('/api/mcp/discard',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-AYAT-Mcp-Consent':'one-time-readonly'},body:JSON.stringify({id})}).catch(()=>{})}mcpNames=[];mcpStage=null;mcpArgs='{}';mcpResult='';mcpNotice='Discovery by default. No account access.'}
async function discoverTools(){
 if(!canWrite()||overview?.stopped||!overview?.localMcp?.enabled||mcpJob)return;
 const job={controller:new AbortController(),epoch};mcpJob=job;mcpNames=[];mcpNotice='Discovering configured local server…';renderSurface();
 const deadline=setTimeout(()=>job.controller.abort(),12000);
 try{
  const r=await fetch('/api/mcp/discover',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-AYAT-Mcp-Consent':'discovery-only'},body:JSON.stringify({id:crypto.randomUUID()}),signal:job.controller.signal});
  const x=await r.json();if(!r.ok)throw Error(x.error??'MCP discovery blocked');
  if(mcpJob!==job||job.epoch!==epoch||job.controller.signal.aborted)return;
  if(!Array.isArray(x.names)||x.names.length>50||x.names.some(n=>typeof n!=='string'||!(/^[A-Za-z0-9_.-]{1,128}$/).test(n))||x.toolExecution!==false)throw Error('Invalid discovery response');
  mcpNames=x.names;mcpNotice=x.state+' · '+x.protocol+' · no tool invoked';
 }catch(e){if(mcpJob===job)mcpNotice=job.controller.signal.aborted?'Discovery cancelled':e.message}
 finally{clearTimeout(deadline);if(mcpJob===job){mcpJob=null;if(job.epoch===epoch){await refresh(true);if(job.epoch===epoch)renderSurface()}}}
}
async function reviewedMcp(action){
 if(!canWrite()||overview?.stopped||!overview?.localMcp?.readOnlyTool||mcpJob)return;
 let body;
 if(action==='stage'){try{body={tool:overview.localMcp.readOnlyTool,args:JSON.parse(mcpArgs)}}catch{mcpNotice='Enter valid flat JSON arguments.';renderSurface();return}}
 else{if(!mcpStage)return;body={id:mcpStage.id,...(action==='confirm'?{hash:mcpStage.hash}:{})}}
 const job={controller:new AbortController(),epoch};mcpJob=job;mcpResult='';renderSurface();
 const deadline=setTimeout(()=>job.controller.abort(),12000);
 try{
  const r=await fetch('/api/mcp/'+action,{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-AYAT-Mcp-Consent':'one-time-readonly'},body:JSON.stringify(body),signal:job.controller.signal});
  const x=await r.json();if(!r.ok)throw Error(x.error??'MCP action blocked');
  if(mcpJob!==job||job.epoch!==epoch||job.controller.signal.aborted)return;
  if(action==='stage'){
   if(typeof x.id!=='string'||typeof x.hash!=='string'||x.tool!==body.tool||!Number.isFinite(x.expires))throw Error('Invalid approval receipt');
   mcpStage=x;mcpNotice='Review the exact arguments below. Approval expires in 30 seconds.'
  }else if(action==='confirm'){
   if(x.toolExecution!==true||x.state!=='TOOL_RESULT_UNVERIFIED'||typeof x.text!=='string'||x.text.length>8192)throw Error('Invalid tool result');
   mcpStage=null;mcpResult=x.text;mcpNotice='Read-only tool returned unverified text. No automatic follow-up.'
  }else{mcpStage=null;mcpNotice='Approval discarded.'}
 }catch(e){if(mcpJob===job){mcpStage=null;mcpNotice=job.controller.signal.aborted?'MCP cancelled; outcome may be unknown':e.message}}
 finally{clearTimeout(deadline);if(mcpJob===job){mcpJob=null;if(job.epoch===epoch){await refresh(true);if(job.epoch===epoch)renderSurface()}}}
}
let setupJob=null,setupNotice='',previewPort='9222',previewTabs=[],previewTarget='';
function clearSetup(){setupJob?.controller.abort();setupJob=null;setupNotice='';previewTabs=[];previewTarget=''}
async function setupAction(path,body){
 if(!canWrite()||setupJob)return;
 const job={controller:new AbortController(),epoch};setupJob=job;setupNotice='Checking local setup…';renderSurface();
 try{
  const x=await api(path,body,job.controller.signal,{'X-AYAT-Setup-Consent':'trusted-local'});
  if(setupJob!==job||job.epoch!==epoch)return;
  if(path==='/api/browser/tabs'){
   if(!Array.isArray(x.tabs)||x.tabs.length>100||x.tabs.some(t=>typeof t.id!=='string'||typeof t.title!=='string'))throw Error('Invalid tab catalog');
   previewTabs=x.tabs;previewTarget='';setupNotice=x.tabs.length?'Select the tab you deliberately opened in the isolated browser.':'No page tabs found. Open a non-sensitive page in the isolated browser and retry.';
  }else{previewTabs=[];previewTarget='';setupNotice=path.endsWith('/disconnect')?'Adapter disconnected.':'Adapter configured. Run its read-only test to verify it.';stopPreview();clearMcp()}
 }catch(e){if(setupJob===job)setupNotice=e.message}
 finally{if(setupJob===job){setupJob=null;await refresh(true);if(job.epoch===epoch)renderSurface()}}
}
function browserSetup(){
 const active=canWrite()&&!overview?.stopped,enabled=overview?.liveBrowser?.enabled,card=item('Browser connection',setupNotice||'Read-only preview of a selected isolated browser tab.');
 if(!canWrite())return card;
 if(enabled){card.append(button('Disconnect browser adapter',()=>setupAction('/api/browser/disconnect',{}),false,!!setupJob));return card}
 card.append(el('small','On Windows, run Open-AYAT-Preview.cmd to open a separate local debug browser. Do not sign in or display sensitive content there. This is screenshot-only, not desktop control.'));
 const port=el('input');port.type='number';port.min=1024;port.max=65535;port.value=previewPort;port.setAttribute('aria-label','Browser CDP port');port.oninput=()=>{previewPort=port.value;const hadTabs=previewTabs.length>0;previewTabs=[];previewTarget='';if(hadTabs)renderSurface()};
 card.append(el('label','Local browser debugging port'),port,button('Find isolated browser tabs',()=>setupAction('/api/browser/tabs',{port:Number(port.value)}),false,!active||!!setupJob));
 if(previewTabs.length){const sel=el('select');sel.setAttribute('aria-label','Preview tab');const o=el('option','Select preview tab');o.value='';sel.append(o);for(const t of previewTabs){const n=el('option',t.title||t.id);n.value=t.id;sel.append(n)}sel.value=previewTarget;const connect=button('Connect selected browser tab',()=>setupAction('/api/browser/configure',{port:Number(previewPort),target:previewTarget}),false,!active||!previewTarget||!!setupJob);sel.onchange=()=>{previewTarget=sel.value;connect.disabled=!active||!previewTarget||!!setupJob};card.append(sel,connect)}
 return card
}
function mcpSetup(){
 const card=item('MCP connection',setupNotice||'Configure one trusted, already-installed stdio server.');if(!canWrite())return card;
 if(overview?.localMcp?.enabled){card.append(button('Disconnect MCP adapter',()=>setupAction('/api/mcp/disconnect',{}),false,!!setupJob||!!mcpJob));return card}
 const field=(label,placeholder)=>{const v=el('input');v.setAttribute('aria-label',label);v.placeholder=placeholder;return v};
 const binary=field('MCP executable path','Absolute local executable path'),entry=field('MCP entry file','Absolute known server entry file'),tool=field('Optional read-only tool','Exact tool name; leave empty for discovery only'),protocol=el('select');
 protocol.setAttribute('aria-label','MCP protocol version');for(const v of ['2025-11-25','2026-07-28']){const o=el('option',v);o.value=v;protocol.append(o)}protocol.value='2025-11-25';const label=el('label',undefined,'consent-line'),check=el('input');check.type='checkbox';check.setAttribute('aria-label','Trust local MCP software');label.append(check,document.createTextNode('I trust these files. The server may access its own resources; AYAT does not sandbox it.'));
 const connect=button('Configure trusted MCP server',()=>setupAction('/api/mcp/configure',{binary:binary.value.trim(),entry:entry.value.trim(),protocol:protocol.value,tool:tool.value.trim(),trusted:check.checked===true}),false,true);
 const sync=()=>connect.disabled=!check.checked||!binary.value.trim()||!entry.value.trim()||!!setupJob||overview?.stopped;check.onchange=sync;binary.oninput=sync;entry.oninput=sync;
 card.append(binary,entry,protocol,tool,label,connect,el('small','No package installation or account login occurs. After configuration, Discover local MCP tools; calls remain explicitly reviewed.'));
 return card
}
function mcpPanel(){
 const x=overview?.localMcp??{state:'DISABLED',enabled:false};const card=item('Local MCP discovery',x.state+' · '+mcpNotice,[button('Discover local MCP tools',discoverTools,false,!canWrite()||overview?.stopped||!x.enabled||!!mcpJob),button('Clear discovery',()=>{clearMcp();renderSurface()},false,!mcpJob&&!mcpNames.length&&!mcpStage&&!mcpResult)]);
 for(const name of mcpNames)card.append(el('small',name+' · not invoked'));
 if(x.readOnlyTool&&canWrite()){
  const enabled=!overview?.stopped&&!mcpJob;
  card.append(el('b','One-time read-only tool: '+x.readOnlyTool),el('small','Trusted local server only. Its read-only hints do not prove safety. No model-generated calls.'));
  const a=el('textarea');a.setAttribute('aria-label','MCP flat JSON arguments');a.maxLength=4096;a.value=mcpArgs;a.disabled=!enabled||!!mcpStage;a.oninput=()=>{mcpArgs=a.value};card.append(a);
  if(mcpStage){card.append(el('pre',JSON.stringify({tool:mcpStage.tool,args:mcpStage.args},null,2)),button('Confirm exact read-only call',()=>reviewedMcp('confirm'),false,!enabled),button('Discard approval',()=>reviewedMcp('discard'),false,!enabled))}
  else card.append(button('Review read-only call',()=>reviewedMcp('stage'),false,!enabled));
  if(mcpResult)card.append(el('pre',mcpResult))
 }return card
}
// Owner-only online model connection. Client key is read once from the password field.
let routerPort='20128',routerStage=null,routerModel='',routerApproved=false,routerJob=null,routerNotice='Connect to your separately configured local OmniRoute.';
function clearRouterUI(){routerJob?.controller.abort();routerJob=null;routerStage=null;routerModel='';routerApproved=false;routerNotice='Connect to your separately configured local OmniRoute.'}
async function routerAction(action,body){
 if(!canWrite()||routerJob)return;
 const job={controller:new AbortController(),epoch};routerJob=job;routerNotice=action==='models'?'Checking router catalog…':'Updating model connection…';renderSurface();
 const timeout=setTimeout(()=>job.controller.abort(),12000);
 try{
  const x=await api('/api/router/'+action,body,job.controller.signal,{'X-AYAT-Router-Consent':'owner-loopback'});
  if(routerJob!==job||job.epoch!==epoch||job.controller.signal.aborted)return;
  if(action==='models'){
   if(typeof x.id!=='string'||!Number.isFinite(x.expires)||!Array.isArray(x.models)||!x.models.length||x.models.length>1500||x.models.some(m=>typeof m!=='string'||m.length>160))throw Error('Invalid router catalog');
   routerStage=x;routerModel='';routerApproved=false;routerNotice='Catalog received. Select the exact model and confirm data forwarding and cost.';
  }else{
   routerStage=null;routerModel='';routerApproved=false;routerNotice=action==='connect'?'Model route configured. Send a non-sensitive test message to verify inference.':'Router disconnected. No automatic fallback.';
   if(action==='connect'||action==='disconnect'){stopAudio();cancelAsk();reply='';replySource=''}
  }
 }catch(e){if(routerJob===job){routerNotice=job.controller.signal.aborted?'Router request cancelled.':e.message;routerStage=null;routerModel='';routerApproved=false}}
 finally{clearTimeout(timeout);if(routerJob===job){routerJob=null;await refresh(true);if(job.epoch===epoch)renderSurface()}}
}
let adapterLabel='',adapterKey='',adapterGrant=null,adapterJob=null,adapterNotice='';
function clearAdapterUI(){adapterJob?.controller.abort();adapterJob=null;adapterLabel='';adapterKey='';adapterGrant=null;adapterNotice=''}
async function adapterAction(action,body){
 if(!canWrite()||overview?.stopped||adapterJob)return;
 const job={controller:new AbortController(),epoch};adapterJob=job;adapterNotice='';renderSurface();
 const timeout=setTimeout(()=>job.controller.abort(),4000);
 try{
  const out=await api('/api/device/'+action,body,job.controller.signal,{'X-AYAT-Device-Consent':'local-status-only'});
  if(adapterJob!==job||epoch!==job.epoch||overview?.stopped)return;
  if(action==='pair'){adapterGrant=out;adapterLabel='';adapterKey='';adapterNotice='Grant ready. Proof must arrive within two minutes.'}
  else{if(adapterGrant?.id===body.id)adapterGrant=null;adapterNotice='Adapter revoked.'}
 }catch(e){if(adapterJob===job)adapterNotice=e.message}
 finally{clearTimeout(timeout);if(adapterJob===job){adapterJob=null;await refresh(true);if(epoch===job.epoch&&tab==='Control')renderSurface()}}
}
function deviceHubPanel(){
 const card=item('Local Device Hub','Read-only controller status · Ed25519 key proof · loopback only');
 if(!canWrite()){card.append(el('small','Owner access required.'));return card}
 card.append(el('small','Add a trusted local adapter public key. No phone, watch or TV connection, remote transport, personal data or device commands. Sessions expire within 30 minutes and are cleared by Stop or controller restart.'));
 const label=el('input'),key=el('input');
 label.setAttribute('aria-label','Local adapter label');label.setAttribute('maxlength','80');label.placeholder='Adapter label';label.value=adapterLabel;label.oninput=()=>adapterLabel=label.value;
 key.setAttribute('aria-label','Local adapter public key');key.setAttribute('maxlength','128');key.placeholder='Ed25519 public key';key.value=adapterKey;key.oninput=()=>adapterKey=key.value;
 const disabled=!!adapterJob||overview.stopped;label.disabled=disabled;key.disabled=disabled;
 card.append(label,key,button('Pair local read-only adapter',()=>adapterAction('pair',{label:adapterLabel,publicKey:adapterKey}),false,disabled));
 if(adapterNotice)card.append(el('small',adapterNotice));
 const devices=overview?.deviceHub?.devices??[];
 if(adapterGrant&&devices.some(d=>d.id===adapterGrant.id)){const grant=el('textarea');grant.setAttribute('aria-label','Local device pairing grant');grant.setAttribute('readonly','');grant.value=JSON.stringify(adapterGrant);card.append(el('small','Copy grant to the local adapter. No private key or owner token is included.'),grant)}
 for(const d of devices)card.append(item(d.label,d.state+' · '+d.scope+' · SHA-256 '+d.fingerprint+' · Expires '+new Date(d.expiresAt).toLocaleTimeString(),[button('Revoke local adapter',()=>adapterAction('revoke',{id:d.id}),false,disabled)]));
 if(!devices.length)card.append(el('small','No active local adapter sessions.'));
 return card
}
function routerPanel(){
 const x=overview?.inference,online=x?.mode==='online-router',card=item('AI model connection',online?'Online router · '+x.modelAlias+' · '+x.state:routerNotice);
 card.className='item connection-card';
 if(!canWrite()){card.append(el('small','Connect as the owner to configure AI.'));return card}
 if(online){card.append(el('small','This session uses one owner-selected router model. Text and voice transcripts can be forwarded outside your PC. No direct provider calls, automatic retries or offline model downloads by AYAT.'),button('Test connected model',()=>{goSurface('Core');return askLocal('Please reply with AYAT connection OK.')},false,!!routerJob||!!askJob||overview.stopped),button('Disconnect online router',()=>routerAction('disconnect',{}),false,!!routerJob));return card}
 card.append(el('small','Start OmniRoute separately. In the Rev24 bundled edition, use Start-AYAT-Router.cmd. Configure a free-only provider route with billing disabled and create a restricted router client key. AYAT does not install or start an LLM. The router’s own routing, billing and privacy settings are your responsibility.'));
 const dashboard=el('a','Open local router dashboard','router-dashboard');
 dashboard.setAttribute('target','_blank');dashboard.setAttribute('rel','noopener noreferrer');
 const dashboardPort=()=>{const v=Number(routerPort),valid=Number.isInteger(v)&&v>=1024&&v<=65535;dashboard.setAttribute('href',valid?'http://127.0.0.1:'+v+'/':'#');dashboard.setAttribute('aria-disabled',String(!valid));dashboard.onclick=e=>{if(!valid)e?.preventDefault()}};
 dashboardPort();card.append(dashboard);
 if(routerStage&&routerStage.expires>Date.now()){
  const models=el('select');models.setAttribute('aria-label','Router model');const empty=el('option','Select a model');empty.value='';models.append(empty);
  for(const m of routerStage.models){const o=el('option',m);o.value=m;models.append(o)}models.value=routerModel;
  const consent=el('label',undefined,'consent-line'),check=el('input');check.type='checkbox';check.checked=routerApproved;check.setAttribute('aria-label','Approve online forwarding and zero-cost route');consent.append(check,document.createTextNode('I have configured a zero-cost-only route and allow this session to send my entered text and opted-in voice transcripts to it.'));
  const connect=button('Connect selected model',()=>routerAction('connect',{id:routerStage.id,model:routerModel,approved:routerApproved}),false,!routerModel||!routerApproved||!!routerJob||overview.stopped);
  const sync=()=>{connect.disabled=!routerModel||!routerApproved||!!routerJob||overview.stopped};models.onchange=()=>{routerModel=models.value;sync()};check.onchange=()=>{routerApproved=check.checked;sync()};
  card.append(models,consent,connect,button('Discard model selection',()=>routerAction('disconnect',{}),false,!!routerJob));
 }else{
  const port=el('input');port.type='number';port.min=1024;port.max=65535;port.value=routerPort;port.setAttribute('aria-label','Local router port');port.oninput=()=>{routerPort=port.value;dashboardPort()};
  const key=el('input');key.type='password';key.autocomplete='off';key.setAttribute('aria-label','Router client key');key.placeholder='Router-issued client key';
  const discover=button('Discover router models',()=>{const k=key.value;key.value='';return routerAction('models',{port:Number(port.value),key:k})},false,!!routerJob||overview.stopped);
  card.append(el('label','127.0.0.1 port'),port,el('label','Router client key (in memory only)'),key,discover);
 }
 if(routerJob)card.append(el('small','Checking connection. No model request is sent during discovery.'));
 return card
}
function audioAllowed(){return canWrite()&&overview?.stopped===false}
function livePreview(target,value){target.replaceChildren();try{const blocks=previewBlocks(value);if(!blocks.length){target.append(el('p','Type a heading, paragraph, bullet, or code block to preview.'));return}for(const block of blocks){const tag=block.kind==='heading'?'h'+block.level:block.kind==='code'?'pre':'p';target.append(el(tag,(block.kind==='bullet'?'• ':'')+block.text))}}catch(e){target.append(el('p',e.message))}}
function cancelAsk(){if(askJob){askJob.controller.abort();askJob=null}}
let encryptedText='',encryptedInput='',recoveryPasswordField=null,recoveryJob=null;
function clearEncryptedRecovery(){
 recoveryJob?.controller.abort();recoveryJob=null;
 if(recoveryPasswordField)recoveryPasswordField.value='';recoveryPasswordField=null;
 encryptedText='';encryptedInput='';
}
function encryptedRecoveryPanel(){
 const box=item('Encrypted recovery','Encrypt notes, goals and artifacts on this browser before copying the file. Keep your unique passphrase safe; AYAT cannot recover it. This does not encrypt the live workspace database.');
 const password=el('input');password.type='password';password.setAttribute('aria-label','Recovery passphrase');password.setAttribute('autocomplete','new-password');password.setAttribute('maxlength','256');password.placeholder='Unique passphrase (12–256 characters)';recoveryPasswordField=password;
 const output=el('textarea');output.setAttribute('aria-label','Encrypted recovery export');output.setAttribute('readonly','');output.value=encryptedText;
 const input=el('textarea');input.setAttribute('aria-label','Paste encrypted recovery');input.setAttribute('maxlength',String(MAX_ENVELOPE_CHARS));input.value=encryptedInput;input.oninput=()=>encryptedInput=input.value;
 const allowed=()=>canWrite()&&!overview?.stopped&&tab==='Nexus'&&typeof overview?.audioFence==='string';
 const run=async importing=>{
  if(!allowed()||recoveryJob)return;
  const passphrase=password.value,value=input.value;password.value='';
  if(passphrase.length<12||passphrase.length>256){msg('Enter a unique passphrase of 12–256 characters.');return}
  if(importing&&value.length>MAX_ENVELOPE_CHARS){msg('Encrypted recovery exceeds the file size limit.');return}
  const job={epoch,fence:overview.audioFence,controller:new AbortController()};recoveryJob=job;
  const current=()=>recoveryJob===job&&!job.controller.signal.aborted&&job.epoch===epoch&&allowed()&&overview.audioFence===job.fence;
  const timeout=setTimeout(()=>job.controller.abort(),15000);
  if(!importing)encryptedText='';renderSurface();msg(importing?'Unlocking recovery locally…':'Encrypting recovery locally…');
  try{
   if(importing){
    const snapshot=await decryptRecovery(JSON.parse(value),passphrase);if(!current())return;
    const result=await api('/api/workspace/import',{id:crypto.randomUUID(),snapshot},job.controller.signal,{'X-AYAT-Recovery-Fence':job.fence});
    if(!current())return;encryptedInput='';msg('Restored '+result.count+' local records from encrypted recovery.');await refresh(true)
   }else{
    const snapshot=await api('/api/workspace/export',null,job.controller.signal);if(!current())return;
    const envelope=await encryptRecovery(snapshot,passphrase);if(!current())return;
    encryptedText=JSON.stringify(envelope);msg('Encrypted recovery ready. Copy to a private file.')
   }
  }catch(e){if(current())msg(e.message==='Invalid encrypted recovery format.'||e.message.startsWith('Unable to unlock')?e.message:'Encrypted recovery failed. Check the file, connection and passphrase.')}
  finally{clearTimeout(timeout);if(recoveryJob===job){recoveryJob=null;if(job.epoch===epoch&&tab==='Nexus')renderSurface()}}
 };
 const actions=el('div',undefined,'controls');actions.append(button('Create encrypted recovery',()=>run(false),false,!allowed()||!!recoveryJob),button('Restore encrypted as new records',()=>run(true),false,!allowed()||!!recoveryJob));
 box.append(password,actions,el('small','Copy encrypted recovery'),output,el('small','Paste an encrypted recovery to restore copies'),input);return box
}
function clearPrivate(){clearEncryptedRecovery();clearAdapterUI();micDevice='';micDevices=[];speakerDevice='';speakerDevices=[];deviceNotice='Default Windows microphone. Refresh to choose a different input.';voiceNames=[];voiceInventoryKnown=false;chosenVoices={};voiceInventoryNotice='Choose an exact installed voice or use the first matching female voice.';clearSetup();clearRouterUI();conversationDisplay={active:false,phase:'IDLE',detail:'Start an explicitly consented local voice session.',turn:0,transcript:'',reply:''};clearMcp();stopPreview();cancelAsk();stopAudio();overview=null;p.events=[];p.cursor=0;p.stream=null;p.disconnect();reply='';replySource='';draft='';noteDraft='';artifactDraft='';recoveryText='';recoveryInput='';leaseEpoch=null;$('detail').textContent='No private data retained in this view.';}
function msg(s){$('message').textContent=s}
async function api(path,body,signal=null,headers={},method=body?'POST':'GET'){let r=await fetch(path,{headers:{Authorization:'Bearer '+token,...(body?{'Content-Type':'application/json'}:{}),...headers},method,...(body?{body:JSON.stringify(body)}:{}),...(signal?{signal}:globalThis.AbortSignal?.timeout?{signal:globalThis.AbortSignal.timeout(4000)}:{})});let b=await r.json();if(!r.ok)throw Object.assign(Error(b.error??'request failed'),{status:r.status});return b}
async function refresh(force=false){
 if(!token)return;const g=epoch;
 if(inflight?.epoch===g){if(!force)return;await inflight.promise;if(g!==epoch||!token)return;return refresh(false)}
 const task={epoch:g,promise:null};inflight=task;
 task.promise=(async()=>{try{
  const conditional=p.status==='FIXTURE_CONNECTED'&&p.stream&&overview;
  const path=conditional?'/api/overview?stream='+encodeURIComponent(p.stream)+'&cursor='+p.cursor:'/api/overview';
  const data=await api(path);if(g!==epoch)return;
  const browserChanged=!!overview&&(overview.liveBrowser?.eligible!==data.liveBrowser?.eligible||overview.liveBrowser?.epoch!==data.liveBrowser?.epoch||overview.liveBrowser?.enabled!==data.liveBrowser?.enabled);checkPreview(data.liveBrowser);const fenceChanged=!!overview&&overview.audioFence!==data.audioFence;const computeChanged=overview?.compute!==data.compute;const deviceChanged=JSON.stringify(overview?.deviceHub??null)!==JSON.stringify(data.deviceHub??null);if(adapterGrant&&!adapterJob&&overview?.deviceHub?.devices.some(d=>d.id===adapterGrant.id)&&data.deviceHub&&!data.deviceHub.devices.some(d=>d.id===adapterGrant.id))adapterGrant=null;
  if(data.unchanged===true){overview={...overview,liveBrowser:data.liveBrowser,compute:data.compute,deviceHub:data.deviceHub};if(data.stopped||fenceChanged){clearEncryptedRecovery();clearMcp();stopAudio();cancelAsk();if(data.stopped){clearAdapterUI();clearSetup();clearRouterUI()}overview={...overview,audioFence:data.audioFence,stopped:data.stopped};render()}else if(browserChanged||deviceChanged&&tab==='Control')render();else if(computeChanged)renderCompanion();return}
  const changed=p.cursor!==data.highWater||p.stream!==data.stream||p.status!=='FIXTURE_CONNECTED'||overview?.automationVersion!==data.automationVersion||overview?.voice?.state!==data.voice?.state||overview?.stopped!==data.stopped;
  p.snapshot(data);overview=data;if(data.stopped||fenceChanged){clearEncryptedRecovery();clearMcp();stopAudio();cancelAsk();if(data.stopped){clearAdapterUI();clearSetup();clearRouterUI()}}if(changed||fenceChanged||browserChanged||deviceChanged&&tab==='Control')render();else renderPulse()
 }catch(e){if(g===epoch){clearEncryptedRecovery();clearAdapterUI();clearMcp();stopPreview('DISCONNECTED');stopAudio();cancelAsk();if(e.status===403){token='';clearPrivate();clearInterval(timer);render()}else{p.disconnect();render()}msg(e.message)}}finally{if(inflight===task)inflight=null}})();
 return task.promise
}
async function cmd(op,args={}){if(!canWrite())return;const g=epoch;try{const id=crypto.randomUUID();const out=op==='stop'?await api('/api/control/stop',null,null,{'X-AYAT-Request-ID':id},'POST'):await api('/api/command',{id,op,args});if(g!==epoch)return;msg(out.state??'Virtual command accepted');await refresh(true);if(g!==epoch)return;return out}catch(e){if(g===epoch)msg(e.message)}}
async function askLocal(text){
 if(!canWrite()||overview?.stopped||!overview?.inference?.enabled||askJob){msg('Local inference unavailable or busy.');return}
 const g=epoch,job={controller:new AbortController()};
 askJob=job;reply='';replySource='';msg('Waiting for owner-configured local endpoint…');renderSurface();
 const timeout=setTimeout(()=>job.controller.abort(),23000);
 try{
  const result=await api('/api/inference',{id:crypto.randomUUID(),text},job.controller.signal);
  if(g!==epoch||askJob!==job||job.controller.signal.aborted)return;
  reply=result.answer;replySource=(result.source==='OWNER_CONFIGURED_ONLINE_ROUTER'?'Online router response':'Local endpoint response')+' · model identity unverified'+(result.truncated?' · token limit reached':'');msg('Text response received; no tool or account action executed');
  if(draft.trim()==='/ask '+text||draft.trim()===text)draft=''
 }catch(e){if(g===epoch&&askJob===job)msg(job.controller.signal.aborted?'Local request cancelled':e.message)}
 finally{clearTimeout(timeout);if(askJob===job){askJob=null;if(g===epoch){await refresh(true);if(g===epoch)renderSurface()}}}
}
function goSurface(n,nextView=null){if(!nav.some(([name])=>name===n))return;if(tab==='Core'&&n!=='Core')stopAudio();if(tab==='Nexus'&&n!=='Nexus')clearEncryptedRecovery();if(tab==='Canvas'&&(n!=='Canvas'||nextView&&nextView!==view)){stopPreview();clearMcp();clearSetup()}tab=n;if(nextView)view=nextView;renderNav();renderSurface();renderPreview()}
function renderNav(){$('nav').replaceChildren(...nav.map(([n,g])=>{const b=button('',()=>goSurface(n),n===tab,false);b.append(el('span',g),document.createTextNode(n));return b}))}
function renderSurface(){
 if(recoveryPasswordField){recoveryPasswordField.value='';recoveryPasswordField=null}
 $('surfaceTitle').textContent=tab;if($('surfaceLabel'))$('surfaceLabel').textContent=overview?.applicationMode?'LOCAL APP':'VIRTUAL';const s=$('surface');micText=null;micBar=null;sampleText=null;ttsText=null;voiceTestText=null;captureText=null;conversationMicText=null;conversationMicBar=null;clipStatusText=null;s.replaceChildren();const description={Core:'Talk to AYAT, manage your voice session, or run a local command.',Canvas:'Local document preview, virtual artifacts, sample browser session and task execution.',Pulse:'Full event history, source provenance and cross-surface status.',Radar:'Source coverage and freshness. No live location, news or camera feed.',Nexus:'Local durable fixture notes, learning goals and artifact history.',Control:'Configure AI, appearance, local workflows and explicitly labelled integration diagnostics.'};s.append(el('p',description[tab],'description'));
 if(tab==='Core'){if(conversationDisplay.active){s.append(conversationPanel());return}
 const route=overview?.inference;
 s.append(item('AI conversation',route?.enabled?(route.mode==='online-router'?'Online router · ':'Local model · ')+route.modelAlias+' · '+route.state:'No AI model connected. Connect your online router in Control. Local commands remain available.',[button('Set up AI connection',()=>goSurface('Control'),false,false)]));
 let text=el('textarea');text.placeholder=overview?.inference?.mode==='online-router'?'Message AYAT, or /help for local commands…':overview?.applicationMode?'Connect a model or use /help for local commands…':'Virtual lab message, or /help for local commands…';text.setAttribute('aria-label','Virtual message');text.value=draft;text.oninput=()=>draft=text.value;let send=button('Send',async()=>{const t=text.value,trimmed=t.trim(),ask=/^\/ask\s+([\s\S]+)$/.exec(trimmed);if(ask)return askLocal(ask[1]);if(overview?.inference?.mode==='online-router'&&trimmed&&!trimmed.startsWith('/'))return askLocal(trimmed);const local=trimmed.startsWith('/');if(overview?.applicationMode&&!local){msg('No online AI model connected. Use Control to configure your router, or enter /help for offline commands.');return}let r=await cmd(local?'localCommand':'chat',{objectId:crypto.randomUUID(),text:t});if(r){reply=r.answer;replySource=local?'Local deterministic result':'Virtual fixture reply';if(draft===t)draft='';renderSurface()}},false,!canWrite()||!!askJob);const composer=el('div',undefined,'item composer');composer.append(el('b',overview?.inference?.mode==='online-router'?'Message AYAT':'Local commands / '+(overview?.applicationMode?'model not connected':'fixture chat')),text,send);if(reply)composer.append(item('AYAT · '+(replySource||'response'),reply));s.append(composer,conversationPanel());
 const voiceActions=[button('Test Hindi fixture',()=>cmd('voiceFixture',{scenario:'normal',language:'hindi'})),button('Test Urdu fixture',()=>cmd('voiceFixture',{scenario:'normal',language:'urdu'})),button('Test Hinglish fixture',()=>cmd('voiceFixture',{scenario:'normal',language:'hinglish'})),button('Test English fixture',()=>cmd('voiceFixture',{scenario:'normal',language:'english'})),button('Test barge-in',()=>cmd('voiceFixture',{scenario:'barge-in',language:'hinglish'})),button('Test wake word',()=>cmd('voiceFixture',{scenario:'wake',language:'hindi'})),button('Test STT failure',()=>cmd('voiceFixture',{scenario:'stt-error',language:'urdu'})),button('Test model failure',()=>cmd('voiceFixture',{scenario:'model-error',language:'english'})),button('Test TTS failure',()=>cmd('voiceFixture',{scenario:'tts-error',language:'english'})),button('Test stage timeout',()=>cmd('voiceFixture',{scenario:'timeout',language:'hindi'})),button('Test device loss',()=>cmd('voiceFixture',{scenario:'device-loss',language:'hindi'})),button('Mute voice fixture',()=>{stopAudio();return cmd('voiceMute')})];
 const audioCard=item('Audio device diagnostics','Explicit browser-only measurement, no recording or upload. Playback uses a retained English test WAV, not live TTS.');
 micText=el('small');micBar=el('progress');micBar.max=1;micBar.setAttribute('aria-label','Microphone RMS level');sampleText=el('small');
 const audioButtons=el('div',undefined,'controls');audioButtons.append(button('Start microphone meter',()=>{clearVoice();sample.stop();tts.stop();return mic.start()},false,!audioAllowed()),button('Mute microphone',()=>mic.stop(),false,false),button('Play English test sample',()=>{clearVoice();mic.stop();tts.stop();return sample.play()},false,!audioAllowed()),button('Stop sample',()=>sample.stop(),false,false));audioCard.append(micSelector(),el('small',deviceNotice),micText,micBar,sampleText,audioButtons);s.append(audioCard);updateAudioDisplay();
 s.append(voicePanel());
 const modelStatus=overview?.inference??{enabled:false,state:'DISABLED'};
 s.append(item('Text model',modelStatus.state+' · '+(modelStatus.enabled?(modelStatus.mode==='online-router'?'Send a message to the selected router. Text can be sent to its online provider.':'Use /ask <text>. Only entered text is sent to the owner-configured loopback endpoint; identity and offline behavior are unverified.'):'Disabled; no inference request or model download occurs.'),[button('Cancel local response',()=>{cancelAsk();msg('Local request cancelled');renderSurface()},false,!askJob)]));
 const diagnostics=el('details',undefined,'item diagnostics');diagnostics.append(el('summary','Virtual voice test lab'),item('Voice pipeline diagnostic',(overview?.voice?.state??'MUTED')+' · synthetic PCM, transcript and TTS fixtures only. No microphone or speaker.',voiceActions));s.append(diagnostics);s.append(synthesisPanel());for(const o of objects('reminder').slice(-20).reverse())s.append(item('Local reminder',o.body.state+' · '+o.body.text+' · '+new Date(o.body.nextAt).toLocaleString(),o.body.state==='LOCAL_SCHEDULED'?[button('Cancel reminder',()=>cmd('cancelReminder',{objectId:o.id,expectedVersion:o.version}))]:[]));for(const o of objects('chat').slice(-3).reverse())s.append(item(o.body.input,o.body.answer))}
 if(tab==='Canvas'){const tabs=el('div',undefined,'controls');for(const n of ['Browser','App preview','Desktop','Terminal','Files','Research','Automation','API / MCP','Media'])tabs.append(button(n,()=>{if(view==='Browser'&&n!=='Browser')stopPreview();if(view==='API / MCP'&&n!=='API / MCP')clearMcp();if(view!==n)clearSetup();view=n;renderSurface();renderPreview()},n===view,false));s.append(tabs);if(view==='Browser'){s.append(browserSetup());s.append(item('Browser preview',overview?.liveBrowser?.enabled?'Read-only selected isolated tab. Take a 30-second lease, then explicitly start frames in the live viewport and Pulse. No navigation or sign-in control.':'Optional local CDP preview disabled. Lease controls still exercise the virtual fixture.',[button('Take control',async()=>{stopPreview();let r=await cmd('take');if(r)leaseEpoch=r.epoch}),button('Private sign-in mode',async()=>{stopPreview('PRIVATE');let r=await cmd('privacy',{enabled:true});if(r)leaseEpoch=r.epoch}),button('Exit private mode',async()=>{stopPreview();let r=await cmd('privacy',{enabled:false});if(r)leaseEpoch=r.epoch}),button('Release',async()=>{stopPreview();let r=await cmd('release');if(r)leaseEpoch=r.epoch}),button('Start browser preview',startPreview,false,!canWrite()||!overview?.liveBrowser?.eligible||!!previewJob)]));}
 else if(['App preview','Files','Media','Research'].includes(view)){const a=el('textarea');a.placeholder='Enter local artifact text';a.setAttribute('aria-label','Artifact text');a.value=artifactDraft;a.setAttribute('maxlength','4000');const preview=el('div',undefined,'document-preview');a.oninput=()=>{artifactDraft=a.value;if(view==='App preview')livePreview(preview,a.value)};s.append(a,button('Create local virtual artifact',async()=>{const value=a.value;const r=await cmd('makeArtifact',{objectId:crypto.randomUUID(),text:value});if(r&&artifactDraft===value){artifactDraft='';renderSurface()}}));if(view==='App preview'){s.append(el('h3','Live local document preview'),preview);livePreview(preview,artifactDraft)}for(const o of objects('artifact')){const card=item(o.body.title,o.body.text);if(view==='App preview'){const body=el('div',undefined,'document-preview');livePreview(body,o.body.text);card.append(body)}s.append(card)}}
 else if(view==='Automation'){for(const o of objects('task'))s.append(item(o.body.title,o.body.state+' · '+(o.body.detail??'')));}
 else if(view==='API / MCP'){s.append(mcpSetup(),mcpPanel());for(const o of objects('connector'))s.append(item(o.body.title,o.body.state+' · '+o.body.realState))}
 else s.append(item(view,'Virtual viewer only; real host operation is not enabled. Actual task and diagnostic events are shown in Pulse.'))}
 if(tab==='Pulse'){for(const e of p.events.slice(-25).reverse())s.append(item(e.type,e.payload.state??e.payload.summary??'Fixture event',[button('Inspect',()=>$('detail').textContent=JSON.stringify(e,null,2),false,false)]))}
 if(tab==='Radar'){s.append(item('Local awareness','Source unavailable. Current Balasore news, traffic, weather and offers have not been fetched.'),item('Vision & presence','Camera not connected. No capture or identity inference.'),item('World trends','No external feed configured. Trending sample events remain labelled.'))}
 if(tab==='Nexus'){let a=el('textarea');a.placeholder='Private virtual note or goal';a.setAttribute('aria-label','Note or goal');a.value=noteDraft;a.oninput=()=>noteDraft=a.value;const save=async op=>{const value=a.value;const r=await cmd(op,{objectId:crypto.randomUUID(),text:value});if(r&&noteDraft===value){noteDraft='';renderSurface()}};s.append(a,button('Save note',()=>save('saveNote')),button('Save goal',()=>save('saveGoal')));for(const o of [...objects('note'),...objects('goal')])s.append(item(o.body.title,o.body.text,o.type==='note'?[button('Delete note',()=>cmd('deleteNote',{objectId:o.id,expectedVersion:o.version}))]:[]))}
 if(tab==='Nexus'&&overview?.role==='owner'){
  s.append(encryptedRecoveryPanel());
  const rec=item('Unencrypted workspace recovery','Plaintext compatibility option. Export only notes, goals and artifacts as private JSON. No credentials, chat, reminders or automations. Restore creates new records, never replays effects or overwrites existing records.');
  const exportBox=el('textarea');exportBox.setAttribute('aria-label','Recovery export JSON');exportBox.setAttribute('readonly','');exportBox.value=recoveryText;
  const input=el('textarea');input.setAttribute('aria-label','Paste recovery JSON');input.setAttribute('maxlength','131072');input.placeholder='Paste an AYAT recovery JSON document';input.value=recoveryInput;input.oninput=()=>recoveryInput=input.value;
  const actions=el('div',undefined,'controls');actions.append(button('Generate recovery JSON',async()=>{const g=epoch;try{const r=await api('/api/workspace/export');if(g!==epoch)return;recoveryText=JSON.stringify(r,null,2);renderSurface();msg('Recovery JSON ready. Save it privately.')}catch(e){if(g===epoch)msg(e.message)}}),button('Restore as new records',async()=>{const g=epoch,value=input.value;let snapshot;try{snapshot=JSON.parse(value)}catch{msg('Invalid recovery JSON');return}try{const r=await api('/api/workspace/import',{id:crypto.randomUUID(),snapshot});if(g!==epoch)return;msg('Imported '+r.count+' local records; no automations restored');if(recoveryInput===value)recoveryInput='';await refresh(true);if(g===epoch)renderSurface()}catch(e){if(g===epoch)msg(e.message)}}));
  rec.append(actions,el('small','Copy the generated JSON into a private recovery file. Do not share personal content.'),exportBox,el('small','Restore into this session (creates copies)'),input);s.append(rec)
 }
 if(tab==='Control'){const cards=el('div',undefined,'cards');cards.append(routerPanel(),deviceHubPanel());cards.append(item('One backend','Local workspace controller; production OpenClaw is disabled. Optional text inference only when owner configures an external local inference server.'),item('Production readiness','0 / 107 production cases certified. Mic, real models, actual browser, external account authorization and native Windows remain unverified. Optional staging adapters: STT '+(overview?.fileSpeech?.enabled?'configured':'disabled')+' · TTS '+(overview?.femaleSpeech?.enabled?'configured':'disabled')+' · Browser '+(overview?.liveBrowser?.enabled?'configured':'disabled')+' · MCP '+(overview?.localMcp?.enabled?'discovery configured':'disabled')));
 const appearance=overview?.appearance??{theme:'dark',themeVersion:0,reducedMotion:false,motionVersion:0};
 cards.append(item('Appearance',appearance.theme+' theme · '+(appearance.reducedMotion?'reduced motion':'standard motion'),[button(appearance.theme==='dark'?'Switch to light theme':'Switch to dark theme',()=>cmd('setting',{key:'appearance.theme',value:appearance.theme==='dark'?'light':'dark',expectedVersion:appearance.themeVersion})),button(appearance.reducedMotion?'Enable motion':'Reduce motion',()=>cmd('setting',{key:'appearance.reduced_motion',value:!appearance.reducedMotion,expectedVersion:appearance.motionVersion}))]));
 const paused=overview?.automationPaused===true;cards.append(item('Automation scheduler',paused?'PAUSED · no new workflow execution or linked dispatch':'READY · only enabled virtual workflows run',[button(paused?'Resume automations':'Pause automations',()=>cmd('setting',{key:'automation.global_pause',value:!paused,expectedVersion:overview?.automationVersion??0}))]));for(const name of ['gmail','whatsapp','instagram','calendar','github','mcp']){const o=objects('connector').find(x=>x.id===name);cards.append(item(name,(o?.body.state??'NOT_CONNECTED')+' · fixture state only; real provider authorization unavailable',[button('Simulate connect',()=>cmd('connector',{name,action:'simulate-connect'})),button('Disconnect fixture',()=>cmd('connector',{name,action:'disconnect'}))]))}for(const name of ['phone','tv','watch','camera','microphone']){const o=objects('device').find(x=>x.id===name);cards.append(item(name,(o?.body.state??'UNPAIRED')+' · no actual device',[button('Simulate pair',()=>cmd('device',{name,action:'simulate-pair'})),button('Unpair',()=>cmd('device',{name,action:'disconnect'}))]))}
 for(const w of overview?.workflowCatalog??[]){const o=objects('workflow').find(x=>x.id===w.id),enabled=o?.body.enabled===true;cards.append(item(w.id+' · '+w.name,(enabled?'VIRTUAL_ENABLED':'DISABLED')+' · '+w.effect,[button(enabled?'Disable':'Enable fixture',()=>cmd('workflowToggle',{workflowId:w.id,enabled:!enabled,expectedVersion:o?.version??0})),button('Run fixture',()=>cmd('workflowRun',{workflowId:w.id,taskId:crypto.randomUUID()}),false,!canWrite()||!enabled||paused),button('Schedule in 10s',()=>cmd('scheduleWorkflow',{workflowId:w.id,objectId:crypto.randomUUID(),nextAt:Date.now()+10000,intervalMs:0}),false,!canWrite()||!enabled||paused)]))}
 for(const o of objects('schedule'))cards.append(item(o.body.title,o.body.state+' · '+(o.body.nextAt?new Date(o.body.nextAt).toLocaleString():'no upcoming run'),[button('Cancel fixture schedule',()=>cmd('cancelSchedule',{objectId:o.id,expectedVersion:o.version}))]));
 for(const e of overview?.effects??[]){
  const actions=[];
  if(e.state==='PROPOSED')actions.push(button('Approve exact sample',()=>cmd('approve',{effectId:e.id,hash:e.hash})));
  if(e.state==='APPROVED')actions.push(button('Dispatch only to fixture',()=>cmd('dispatch',{effectId:e.id}),false,!canWrite()||paused));
  if(['UNKNOWN','DISPATCHED'].includes(e.state))actions.push(button('Reconcile fixture',()=>cmd('reconcile',{effectId:e.id})));
  cards.append(item('Fixture effect · '+e.id,e.state+' · '+e.args.capability+' · Target: '+e.args.target+' · Body: '+e.args.body+' · Cost: '+e.args.cost+' · SHA-256: '+e.hash+(e.receipt?' · verified local receipt':''),actions));
 }
 cards.append(item('Doctor / upgrades','Stage diagnostic candidate; no production code or settings written.',[button('Stage virtual diagnosis',()=>cmd('doctor',{objectId:crypto.randomUUID()})),button('Resume fixture',()=>cmd('resume'))]));for(const o of objects('candidate'))cards.append(item(o.body.title,o.body.state));s.append(cards)}
}
function renderPulse(){renderPreview();renderCompanion();$('connection').textContent=overview?.applicationMode&&p.status==='FIXTURE_CONNECTED'?'LOCAL APP CONNECTED':p.status.replaceAll('_',' ');$('cursor').textContent='Seq '+p.cursor;$('eventsCount').textContent=p.events.length;$('tasksCount').textContent=objects('task').length;$('pendingCount').textContent=objects('task').filter(x=>x.body.state==='AWAITING_APPROVAL').length;$('stop').disabled=!canWrite();$('seed').disabled=!canWrite();$('disconnect').disabled=!token;const f=$('feed');const list=p.events.filter(e=>filter==='All'||groups[filter].includes(e.type)).slice(-70).reverse();f.replaceChildren(...list.map(e=>{let b=button(e.type+' · '+(e.payload.state??'EVENT'),()=>$('detail').textContent=JSON.stringify(e,null,2),false,false);b.className='event';b.append(el('small','Sequence '+e.seq+' · '+(e.payload.routeMode==='online-router'?'online router · unverified':['LOCAL_FILE_STT','LOCAL_FILE_TTS','LOCAL_TEXT_STAGING','LOCAL_MCP_DISCOVERY','LOCAL_BROWSER_PREVIEW'].includes(e.payload.kind)?'local staging · unverified':'virtual event')));return b}));if(!list.length)f.append(el('p','No matching events.','description'))}
function renderCompanion(){
 const host=$('companionStatus');if(!host)return;host.replaceChildren();
 const active=canWrite()&&!overview?.stopped;
 const lines=[['Controller',p.status==='FIXTURE_CONNECTED'?'Local session connected':p.status.replaceAll('_',' ')],['Pipeline',p.status==='FIXTURE_CONNECTED'?(overview?.stopped?'STOPPED':overview?.compute??'IDLE').replaceAll('_',' '):'DISCONNECTED'],['Local STT',overview?.fileSpeech?.enabled?'Configured · unverified':'Disabled'],['AI model',overview?.inference?.enabled?(overview.inference.mode==='online-router'?'Online router · ':'Local · ')+(({LOCAL_TEXT_RECEIVED_UNVERIFIED:'Response received · unverified',LOCAL_INFERENCE_RUNNING:'Processing',ROUTER_CONFIGURED_UNVERIFIED:'Configured · unverified'})[overview.inference.state]??overview.inference.state):'Not connected'],['Female speech',overview?.femaleSpeech?.enabled?'Configured · unverified':'Disabled'],['Browser frame',previewURL?'Frame received':overview?.liveBrowser?.enabled?'Configured · awaiting lease':'Disabled'],['MCP',overview?.localMcp?.enabled?'Configured · discover first':'Disabled'],['External accounts','Not authorized'],['Automation',overview?.automationPaused?'Paused':active?'Local fixture scheduler':'Blocked']];
 for(const [label,value] of lines){const row=el('div',undefined,'status-row');row.append(el('span',label),el('b',value));host.append(row)}
 updateAudioDisplay()
}
function filters(){$('filters').replaceChildren(...Object.keys(groups).map(n=>button(n,()=>{filter=n;filters();renderPulse()},filter===n,false)))}
function render(){document.body.setAttribute('data-app-connected',String(overview?.applicationMode===true&&p.status==='FIXTURE_CONNECTED'));document.body.setAttribute('data-theme',overview?.appearance?.theme??'dark');document.body.setAttribute('data-reduce-motion',String(overview?.appearance?.reducedMotion===true));renderSurface();renderPulse()}
async function connectSession(nextToken){clearInterval(timer);const g=++epoch;token='';clearPrivate();render();token=nextToken;$('token').value='';try{let data=await api('/api/overview');if(g!==epoch)return;p.snapshot(data);overview=data;msg('Connected to local staging controller; production disabled.');render();timer=setInterval(refresh,1000)}catch(e){if(g===epoch){token='';clearPrivate();msg(e.message);render()}}}
$('connect').onclick=()=>connectSession($('token').value.trim());
$('seed').onclick=async()=>{if(!canWrite())return;const g=epoch;try{await api('/api/seed',{});if(g===epoch)await refresh()}catch(e){if(g===epoch)msg(e.message)}};$('disconnect').onclick=()=>{epoch++;token='';clearInterval(timer);clearPrivate();$('detail').textContent='Disconnected; private data cleared.';render()};$('stop').onclick=()=>{clearEncryptedRecovery();clearAdapterUI();clearSetup();clearRouterUI();clearMcp();stopPreview('STOPPED');cancelAsk();stopAudio();return cmd('stop')};$('mini').onclick=()=>{let on=document.body.classList.toggle('compact');if(on){clearMcp();stopAudio();renderSurface()}$('mini').setAttribute('aria-pressed',String(on));$('mini').textContent=on?'Main window':'Mini screen'};
if(typeof window!=='undefined'){window.addEventListener('pagehide',()=>{clearEncryptedRecovery();clearAdapterUI();clearSetup();clearRouterUI();clearMcp();stopPreview();cancelAsk();stopAudio()});document.addEventListener('visibilitychange',()=>{if(document.hidden){clearEncryptedRecovery();if(tab==='Nexus')renderSurface();clearMcp();stopPreview('HIDDEN');stopAudio()}})}
$('openVoice').onclick=()=>goSurface('Core');$('openBrowser').onclick=()=>goSurface('Canvas','Browser');$('openMcp').onclick=()=>goSurface('Canvas','API / MCP');$('openAutomation').onclick=()=>goSurface('Control');renderNav();filters();render();

// The desktop starter uses a short-lived one-time code in the URL fragment,
// never the reusable owner token in a URL. Remove it before making the request.
if(typeof window!=='undefined'&&window.location&&/^#launch=[a-f0-9]{64}$/.test(window.location.hash)){
 const code=window.location.hash.slice(8);window.history.replaceState(null,'',window.location.pathname+window.location.search);
 void (async()=>{try{
  const r=await fetch('/api/session/bootstrap',{method:'POST',headers:{'Content-Type':'application/json','X-AYAT-Desktop-Launch':'one-time'},body:JSON.stringify({code})});
  if(!r.ok)throw Error('Desktop sign-in expired. Enter the temporary owner token from the launcher.');
  const x=await r.json();if(!/^[a-f0-9]{64}$/.test(x.ownerToken))throw Error('Invalid desktop session.');
  await connectSession(x.ownerToken)
 }catch(e){msg(e.message)}})()
}
