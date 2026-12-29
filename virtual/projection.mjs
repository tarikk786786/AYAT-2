// Client-side pure reducer. It never performs side effects.
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
const validEvent=(e,stream)=>e&&typeof e==='object'&&e.version===1&&e.stream===stream&&e.fixture===true&&typeof e.id==='string'&&e.id.length>0&&Number.isSafeInteger(e.seq)&&e.seq>=1;
export class Projection{
 constructor(){this.stream=null;this.cursor=0;this.events=[];this.status='DISCONNECTED'}
 snapshot(s){
  if(!s||s.version!==1||s.fixture!==true||typeof s.stream!=='string'||!Array.isArray(s.events)||s.events.length!==s.highWater||s.events.some((e,i)=>!validEvent(e,s.stream)||e.seq!==i+1)||new Set(s.events.map(e=>e.id)).size!==s.events.length)throw Error('invalid snapshot');
  this.stream=s.stream;this.cursor=s.highWater;this.events=structuredClone(s.events);this.status='FIXTURE_CONNECTED';
 }
 delta(s){
  if(!s||s.version!==1||s.fixture!==true||s.stream!==this.stream||!Array.isArray(s.events)){this.status='RESYNC_REQUIRED';return false}
  let next=this.events.slice(),cursor=this.cursor,ids=new Set(next.map(e=>e.id));
  for(const e of s.events){
   if(!validEvent(e,this.stream)){this.status='RESYNC_REQUIRED';return false}
   if(e.seq<=cursor){if(canonical(next[e.seq-1])!==canonical(e)){this.status='RESYNC_REQUIRED';return false}continue}
   if(e.seq!==cursor+1||ids.has(e.id)){this.status='RESYNC_REQUIRED';return false}
   next.push(structuredClone(e));ids.add(e.id);cursor=e.seq;
  }
  this.events=next;this.cursor=cursor;this.status='FIXTURE_CONNECTED';return true
 }
 disconnect(){this.status='STALE_FIXTURE'}
 latest(type){return this.events.findLast(e=>e.type===type)}
}

// Pure tokenization: user content is rendered as textContent, never HTML.
export function previewBlocks(input){
 if(typeof input!=='string'||input.length>4000)throw Error('preview limit 4000 characters');
 const blocks=[];let code=null;
 for(const line of input.split(/\r?\n/).slice(0,250)){
  if(/^\s*```/.test(line)){if(code!==null){blocks.push({kind:'code',text:code.join('\n')});code=null}else code=[];continue}
  if(code!==null){code.push(line);continue}
  const h=/^(#{1,3})\s+(.*)$/.exec(line),b=/^\s*[-*]\s+(.*)$/.exec(line);
  if(h)blocks.push({kind:'heading',level:h[1].length,text:h[2]});else if(b)blocks.push({kind:'bullet',text:b[1]});else if(line.trim())blocks.push({kind:'paragraph',text:line});
 }
 if(code!==null)blocks.push({kind:'code',text:code.join('\n')});return blocks
}

// Explicit device measurement; no recognition, recording, transmission, or synthesis.
export class MicDiagnostic{
 constructor({getStream,createContext,notify=()=>{},schedule=(fn,ms)=>globalThis.setInterval(fn,ms),unschedule=id=>globalThis.clearInterval(id),clock=()=>Date.now()}={}){
  this.getStream=getStream;this.createContext=createContext;this.notify=notify;this.schedule=schedule;this.unschedule=unschedule;this.clock=clock;this.generation=0;this.state='MUTED';this.stream=null;this.context=null;this.source=null;this.timer=null
 }
 report(state,level=0,reason=''){this.state=state;this.notify({state,level,reason,scope:'browser local meter only'})}
 stop(){this.generation++;if(this.timer!==null){this.unschedule(this.timer);this.timer=null}try{this.source?.disconnect()}catch{}this.source=null;for(const t of this.stream?.getTracks()??[]){try{t.stop()}catch{}}this.stream=null;if(this.context){try{Promise.resolve(this.context.close()).catch(()=>{})}catch{}this.context=null}this.report('MUTED')}
 async start(){
  this.stop();const g=this.generation;this.report('PERMISSION_PENDING');
  if(!this.getStream||!this.createContext){this.report('UNSUPPORTED');return false}
  try{
   let deadline=this.clock()+20000,measure=null;
   this.timer=this.schedule(()=>{
    if(g!==this.generation)return;
    if(this.clock()>=deadline){this.stop();this.report(measure?'TIME_LIMIT':'BLOCKED_OR_DENIED',0,measure?'METER_TIME_LIMIT':'PERMISSION_OR_AUDIO_START_TIMEOUT');return}
    if(measure)try{measure()}catch{this.stop();this.report('DEVICE_LOST')}
   },100);
   const stream=await this.getStream();
   if(g!==this.generation){for(const t of stream.getTracks())t.stop();return false}
   this.stream=stream;const c=this.createContext();this.context=c;await c.resume?.();
   if(g!==this.generation)return false;
   const source=c.createMediaStreamSource(stream),analyser=c.createAnalyser();this.source=source;analyser.fftSize=1024;source.connect(analyser);
   const samples=new Float32Array(analyser.fftSize);
   for(const track of stream.getAudioTracks())track.onended=()=>{if(g===this.generation){this.stop();this.report('DEVICE_LOST')}};
   if(!stream.getAudioTracks().length)throw Error('no audio track');
   this.report('MEASURING');
   deadline=this.clock()+60000;measure=()=>{analyser.getFloatTimeDomainData(samples);let sum=0;for(const n of samples)sum+=n*n;this.report('MEASURING',Math.min(1,Math.sqrt(sum/samples.length)))};
   return true
  }catch(e){if(g===this.generation){this.stop();this.report('BLOCKED_OR_DENIED',0,({NotAllowedError:'PERMISSION_DENIED',SecurityError:'PERMISSION_DENIED',NotFoundError:'DEVICE_NOT_FOUND',NotReadableError:'DEVICE_BUSY',OverconstrainedError:'DEVICE_CONSTRAINT'}[e?.name]??'CAPTURE_SETUP_FAILED'))}return false}
 }
}

// Owner-triggered bounded local WAV playback, with generation and object URL cleanup.
export class SamplePlayback{
 constructor({load,makeAudio,makeURL,dropURL,prepareAudio=async()=>{},notify=()=>{},schedule=(fn,ms)=>globalThis.setTimeout(fn,ms),unschedule=id=>globalThis.clearTimeout(id)}={}){Object.assign(this,{load,makeAudio,makeURL,dropURL,prepareAudio,notify,schedule,unschedule});this.generation=0;this.state='IDLE';this.audio=null;this.url=null;this.abort=null;this.timer=null}
 report(state,reason=''){this.state=state;this.notify({state,reason})}
 arm(g,ms){
  if(this.timer!==null)this.unschedule(this.timer);
  this.timer=this.schedule(()=>{if(g===this.generation){this.stop();this.report('BLOCKED','PLAYBACK_TIMEOUT')}},ms);
  this.timer?.unref?.()
 }
 stop(){this.generation++;if(this.timer!==null){this.unschedule(this.timer);this.timer=null}this.abort?.abort();this.abort=null;if(this.audio){this.audio.onended=null;this.audio.onerror=null;try{this.audio.pause();this.audio.removeAttribute('src');this.audio.load()}catch{}this.audio=null}if(this.url){this.dropURL(this.url);this.url=null}this.report('IDLE')}
 async play(input){
  this.stop();const g=this.generation;this.report('LOADING');this.abort=new AbortController();this.arm(g,40000);
  try{const bytes=await this.load(this.abort.signal,input);if(g!==this.generation)return false;this.url=this.makeURL(bytes);const a=this.makeAudio(this.url);this.audio=a;a.onended=()=>{if(g===this.generation){this.stop();this.report('ENDED')}};a.onerror=()=>{if(g===this.generation){this.stop();this.report('BLOCKED','AUDIO_DECODE_OR_OUTPUT_FAILED')}};await this.prepareAudio(a);if(g!==this.generation)return false;await a.play();if(g!==this.generation)return false;this.report('PLAYBACK_STARTED');this.arm(g,35000);return true}catch(e){if(g===this.generation){this.stop();this.report('BLOCKED',e?.voiceReason==='SPEAKER_OUTPUT_UNAVAILABLE'?'SPEAKER_OUTPUT_UNAVAILABLE':e?.name==='NotAllowedError'?'AUTOPLAY_DENIED':e?.name==='NotSupportedError'?'AUDIO_FORMAT_UNSUPPORTED':['EXACT_FEMALE_VOICE_UNAVAILABLE','SPEECH_BUSY_OR_CANCELLED','SPEECH_CAPACITY_LIMIT','SPEECH_AUTHORIZATION_DENIED','SPEECH_SYNTHESIS_TIMEOUT'].includes(e?.voiceReason)?e.voiceReason:'AUDIO_LOAD_OR_PLAYBACK_FAILED')}return false}
 }
}
