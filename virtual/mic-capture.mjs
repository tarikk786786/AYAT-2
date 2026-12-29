// Explicit, bounded browser recording. No networking, storage or automatic upload.
const TARGET=16000,MAX_SECONDS=15;
const micFailure=e=>({NotAllowedError:'PERMISSION_DENIED',SecurityError:'PERMISSION_DENIED',NotFoundError:'DEVICE_NOT_FOUND',NotReadableError:'DEVICE_BUSY',AbortError:'DEVICE_BUSY',OverconstrainedError:'DEVICE_CONSTRAINT',NotSupportedError:'BROWSER_UNSUPPORTED'}[e?.name]??'CAPTURE_SETUP_FAILED');
function fail(ok,msg){if(!ok)throw Error(msg)}
export function encodePCM(chunks,rate){
 fail(Number.isInteger(rate)&&rate>=8000&&rate<=96000&&Array.isArray(chunks),'unsupported audio sample rate');
 let size=0;for(const x of chunks){fail(x instanceof Float32Array&&x.length>0,'invalid audio samples');size+=x.length;fail(size<=rate*MAX_SECONDS,'recording limit exceeded')}
 const len=Math.floor(size*TARGET/rate);fail(len>=1600&&len<=TARGET*MAX_SECONDS,'recording must be 0.1–15 seconds');
 const x=new Float32Array(size);let pos=0;for(const b of chunks){x.set(b,pos);pos+=b.length}
 const bytes=new Uint8Array(44+len*2),v=new DataView(bytes.buffer);
 const s=(p,t)=>{for(let i=0;i<t.length;i++)bytes[p+i]=t.charCodeAt(i)};
 s(0,'RIFF');v.setUint32(4,bytes.length-8,true);s(8,'WAVEfmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,TARGET,true);v.setUint32(28,TARGET*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);s(36,'data');v.setUint32(40,len*2,true);
 // Area averaging on downsample; linear interpolation on upsample.
 const ratio=rate/TARGET;
 let peak=0;for(let i=0;i<len;i++){
  let n=0;
  if(ratio>=1){const a=i*ratio,b=Math.min(size,(i+1)*ratio);for(let j=Math.floor(a);j<Math.ceil(b);j++){const w=Math.min(b,j+1)-Math.max(a,j);if(w>0)n+=x[j]*w}n/=b-a}
  else{const a=i*ratio,j=Math.floor(a),f=a-j;n=x[j]*(1-f)+(x[Math.min(size-1,j+1)]??0)*f}
  fail(Number.isFinite(n),'invalid audio sample');n=Math.max(-1,Math.min(1,n));peak=Math.max(peak,Math.abs(n));v.setInt16(44+i*2,Math.round(n*(n<0?32768:32767)),true)
 }
 x.fill(0);fail(peak>0.001,'no audible signal detected');return bytes
}
export class LocalCapture{
 constructor({getStream,createContext,makeNode,notify=()=>{},onClip=()=>{},schedule=(fn,ms)=>globalThis.setTimeout(fn,ms),unschedule=id=>globalThis.clearTimeout(id)}={}){
  Object.assign(this,{getStream,createContext,makeNode,notify,onClip,schedule,unschedule});this.generation=0;this.state='IDLE';this.chunks=[];this.count=0;this.rate=0;this.quiet=0;this.heard=false;this.speechOnly=false;this.voiced=0;this.noise=.003;
 }
 report(state,level=0,reason=''){this.state=state;this.notify({state,level,seconds:this.rate?this.count/this.rate:0,reason})}
 reset(){this.generation++;if(this.timer!==undefined){this.unschedule(this.timer);this.timer=undefined}
  if(this.node){this.node.port.onmessage=null;this.node.onprocessorerror=null;try{this.node.port.close()}catch{}}
  try{this.node?.disconnect();this.source?.disconnect()}catch{}this.node=null;this.source=null;
  for(const t of this.stream?.getTracks()??[]){try{t.onended=null;t.stop()}catch{}}this.stream=null;
  if(this.context){try{Promise.resolve(this.context.close()).catch(()=>{})}catch{}this.context=null}
  for(const c of this.chunks)c.fill(0);this.chunks=[];this.count=0;this.rate=0;this.quiet=0;this.heard=false;this.speechOnly=false;this.voiced=0;this.noise=.003;
 }
 cancel(){this.reset();this.report('IDLE')}
 finish(){
  if(this.state!=='RECORDING')return false;
  if(this.speechOnly&&!this.heard){this.reset();this.report('NO_SPEECH',0,'NO_SUSTAINED_SPEECH');return false}
  let wav;try{wav=encodePCM(this.chunks,this.rate)}catch{this.reset();this.report('NO_VALID_CLIP');return false}
  this.reset();this.report('CLIP_READY');this.onClip(wav);return true
 }
 ingest(g,data){
  if(g!==this.generation||this.state!=='RECORDING')return;
  if(!(data instanceof Float32Array)||!data.length||data.length>4096){this.cancel();this.report('BLOCKED_CAPTURE');return}
  const left=this.rate*MAX_SECONDS-this.count;if(left<=0){this.finish();return}
  const b=data.slice(0,left);let sum=0;for(const n of b){if(!Number.isFinite(n)){this.cancel();this.report('BLOCKED_CAPTURE');return}sum+=n*n}
  const level=Math.min(1,Math.sqrt(sum/b.length));this.chunks.push(b);this.count+=b.length;
  if(this.speechOnly){
   // Conservative energy gate: require sustained activity rather than a click,
   // and adapt only to quiet frames. This is not trained speech VAD.
   const threshold=Math.max(.012,Math.min(.05,this.noise*3));
   if(level>=threshold){this.voiced+=b.length;if(this.voiced>=this.rate*.10)this.heard=true;if(this.heard)this.quiet=0}
   else{this.voiced=0;if(this.heard)this.quiet+=b.length;else this.noise=.96*this.noise+.04*level}
  }else if(level>=0.015){this.heard=true;this.quiet=0}else if(this.heard)this.quiet+=b.length;
  this.report('RECORDING',level);
  // A simple energy endpoint, not trained VAD or guaranteed speech separation.
  if(this.count>=this.rate*MAX_SECONDS||(this.heard&&this.count>=this.rate*.4&&this.quiet>=this.rate*.9))this.finish()
 }
 async start({speechOnly=false}={}){
  this.cancel();this.speechOnly=speechOnly===true;const g=this.generation;this.report('PERMISSION_PENDING');
  this.timer=this.schedule(()=>{if(g===this.generation){this.reset();this.report('BLOCKED_OR_DENIED',0,'PERMISSION_OR_AUDIO_START_TIMEOUT')}},20000);
  try{
   const stream=await this.getStream();if(g!==this.generation){for(const t of stream.getTracks())t.stop();return false}
   this.stream=stream;const tracks=stream.getAudioTracks();if(!tracks.length)throw Error('no microphone');
   for(const t of tracks)t.onended=()=>{if(g===this.generation){this.cancel();this.report('DEVICE_LOST',0,'DEVICE_DISCONNECTED')}};
   const c=this.createContext();this.context=c;await c.resume?.();if(g!==this.generation)return false;
   if(!Number.isInteger(c.sampleRate)||c.sampleRate<8000||c.sampleRate>96000)throw Error('unsupported audio format');this.rate=c.sampleRate;
   await c.audioWorklet.addModule('/capture-worklet.mjs');if(g!==this.generation)return false;
   this.source=c.createMediaStreamSource(stream);this.node=this.makeNode(c);
   this.node.port.onmessage=e=>this.ingest(g,e.data);this.node.onprocessorerror=()=>{if(g===this.generation){this.cancel();this.report('BLOCKED_CAPTURE',0,'AUDIO_WORKLET_FAILED')}};
   this.source.connect(this.node);this.node.connect(c.destination);
   this.unschedule(this.timer);this.timer=undefined;this.report('RECORDING');this.timer=this.schedule(()=>{if(g===this.generation)this.finish()},15000);return true
  }catch(e){if(g===this.generation){this.cancel();this.report('BLOCKED_OR_DENIED',0,micFailure(e))}return false}
 }
}
