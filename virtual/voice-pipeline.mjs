// Offline voice laboratory. No microphone, external model, or speaker is opened.
// Energy gate and echo correlation are deterministic diagnostics, not a trained VAD/AEC.
export const RATE=16000, FRAME=320, FRAME_MS=20, ONSET=3, OFFSET=20, PRE_ROLL=8, MAX_RECORD_FRAMES=750, MAX_OUTPUT=RATE*20;
export const LANGS=['hi-IN','ur-IN','hinglish','en-IN'];
const fail=(ok,msg)=>{if(!ok)throw Object.assign(Error(msg),{code:400})};
const validFrame=x=>x instanceof Int16Array&&x.length===FRAME;
export function rms(frame){fail(frame instanceof Int16Array&&frame.length>0,'invalid PCM');let sum=0;for(const n of frame)sum+=n*n;return Math.sqrt(sum/frame.length)}
export function correlation(a,b){fail(validFrame(a)&&validFrame(b),'invalid echo frame');let x=0,y=0,xy=0;for(let i=0;i<FRAME;i++){x+=a[i]*a[i];y+=b[i]*b[i];xy+=a[i]*b[i]}return x&&y?Math.abs(xy/Math.sqrt(x*y)):0}
// Short alignment search (±3 ms) for fixture echo; not real room echo cancellation.
export function echoCorrelation(a,b,maxLag=48){
 fail(validFrame(a)&&validFrame(b)&&Number.isInteger(maxLag)&&maxLag>=0&&maxLag<=48,'invalid echo frame/lag');
 let best=correlation(a,b);if(best>=.92)return best;
 for(let lag=-maxLag;lag<=maxLag;lag++){if(lag===0)continue;let aa=0,bb=0,ab=0;
  const start=Math.max(0,lag),end=Math.min(FRAME,FRAME+lag);
  for(let i=start;i<end;i++){let x=a[i],y=b[i-lag];aa+=x*x;bb+=y*y;ab+=x*y}
  if(aa&&bb)best=Math.max(best,Math.abs(ab/Math.sqrt(aa*bb)));if(best>=.92)return best;
 }
 return best
}
export function tone(freq=250,amp=4000,frames=1){fail(Number.isFinite(freq)&&freq>0&&freq<RATE/2&&Number.isFinite(amp)&&amp>=0&&amp<=32767&&Number.isInteger(frames)&&frames>=1&&frames<=MAX_RECORD_FRAMES,'invalid fixture tone');return Int16Array.from({length:FRAME*frames},(_,i)=>Math.round(amp*Math.sin(2*Math.PI*freq*i/RATE)))}
export const silence=()=>new Int16Array(FRAME);
export function splitFrames(pcm){fail(pcm instanceof Int16Array,'invalid PCM');const frames=[];for(let n=0;n<pcm.length;n+=FRAME){const a=new Int16Array(FRAME);a.set(pcm.subarray(n,n+FRAME));frames.push(a)}return frames}
export function readWav(bytes){
 fail(Buffer.isBuffer(bytes)&&bytes.length>=44&&bytes.length<=RATE*2*60+4096,'invalid or oversized WAV');
 fail(bytes.toString('ascii',0,4)==='RIFF'&&bytes.toString('ascii',8,12)==='WAVE'&&bytes.readUInt32LE(4)+8===bytes.length,'RIFF size or header invalid');
 let pos=12,fmt=null,data=null;
 while(pos+8<=bytes.length){const id=bytes.toString('ascii',pos,pos+4),size=bytes.readUInt32LE(pos+4),start=pos+8,end=start+size;
  fail(end<=bytes.length&&end+(size%2)<=bytes.length,'truncated WAV chunk');
  if(id==='fmt '){fail(fmt===null&&size>=16,'invalid fmt chunk');fmt={format:bytes.readUInt16LE(start),channels:bytes.readUInt16LE(start+2),rate:bytes.readUInt32LE(start+4),byteRate:bytes.readUInt32LE(start+8),align:bytes.readUInt16LE(start+12),bits:bytes.readUInt16LE(start+14)}}
  if(id==='data'){fail(data===null&&size>0&&size%2===0,'invalid data chunk');data=bytes.subarray(start,end)}
  pos=end+(size%2);
 }
 fail(pos===bytes.length&&fmt&&data,'missing or invalid WAV chunks');
 fail(fmt.format===1&&fmt.channels===1&&fmt.rate===RATE&&fmt.byteRate===RATE*2&&fmt.align===2&&fmt.bits===16,'requires 16kHz mono signed PCM16');
 const pcm=new Int16Array(data.length/2);for(let i=0;i<pcm.length;i++)pcm[i]=data.readInt16LE(i*2);
 return {pcm,rate:RATE,channels:1,durationMs:pcm.length*1000/RATE};
}
export function writeWav(pcm){fail(pcm instanceof Int16Array&&pcm.length>0&&pcm.length<=RATE*60,'invalid PCM');const b=Buffer.alloc(44+pcm.length*2);b.write('RIFF');b.writeUInt32LE(b.length-8,4);b.write('WAVEfmt ',8);b.writeUInt32LE(16,16);b.writeUInt16LE(1,20);b.writeUInt16LE(1,22);b.writeUInt32LE(RATE,24);b.writeUInt32LE(RATE*2,28);b.writeUInt16LE(2,32);b.writeUInt16LE(16,34);b.write('data',36);b.writeUInt32LE(pcm.length*2,40);for(let i=0;i<pcm.length;i++)b.writeInt16LE(pcm[i],44+i*2);return b}
export class VoicePipeline{
 constructor({emit=()=>{},clock=()=>Date.now()}={}){this.emit=emit;this.clock=clock;this.state='MUTED';this.generation=0;this.clear();this.armed=false;this.lastReason='explicit consent required'}
 clear(){this.on=0;this.off=0;this.recorded=0;this.noise=120;this.deadline=null;this.output=null;this.cursor=0;this.lastOutput=null;this.transcript=null;this.language=null;this.response=null;this.inputFrames=[];this.preRoll=[];this.bargeFrames=[]}
 transition(state,reason){this.state=state;this.lastReason=reason;this.emit({state,reason,generation:this.generation,fixture:true,capture:false,playback:false,realSTT:false,realTTS:false});return this.status()}
 status(){return {state:this.state,generation:this.generation,reason:this.lastReason,fixture:true,capture:false,playback:false,realSTT:false,realTTS:false,queuedSamples:this.output?this.output.length-this.cursor:0}}
 start({wakeRequired=false}={}){this.generation++;this.clear();this.armed=true;return this.transition(wakeRequired?'WAIT_WAKE':'LISTENING','explicit fixture opt-in')}
 mute(reason='muted by owner'){this.generation++;this.clear();this.armed=false;return this.transition('MUTED',reason)}
 listen(reason){this.clear();return this.transition(this.armed?'LISTENING':'MUTED',reason)}
 wake(word){fail(typeof word==='string','invalid fixture wake word');if(this.state!=='WAIT_WAKE')return false;
  if(!['ayat','आयत','آیت'].includes(word.normalize('NFKC').trim().toLowerCase()))return false;this.transition('LISTENING','exact fixture wake word');return true}
 fresh(g,state){return this.armed&&g===this.generation&&this.state===state}
 timed(){return this.deadline!==null&&this.clock()>=this.deadline}
 deadlineFor(ms){this.deadline=this.clock()+ms}
 timeout(){if(this.timed()){this.generation++;this.listen('stage timeout; stale callbacks fenced');return true}return false}
 frame(input,reference=null){
  fail(validFrame(input)&&(reference===null||validFrame(reference)),'requires one 20ms PCM16 frame');
  if(this.timeout()||!this.armed||['MUTED','WAIT_WAKE','TRANSCRIBING','THINKING','SYNTHESIZING'].includes(this.state))return this.status();
  const level=rms(input),threshold=Math.max(550,this.noise*3.5);
  if(this.state==='SPEAKING'){
   const ref=reference??this.lastOutput,echo=ref&&rms(ref)>100&&echoCorrelation(input,ref)>=0.92;
   if(!echo&&level>=threshold){this.on++;this.bargeFrames.push(input.slice())}else{this.on=0;this.bargeFrames=[]}
   if(this.on>=ONSET){
    const onsetFrames=this.bargeFrames;this.generation++;this.clear();this.transition('INTERRUPTING','independent fixture energy during playback; old output discarded');this.inputFrames=onsetFrames;this.recorded=onsetFrames.length;return this.transition('RECORDING','new fixture turn after interruption')
   }
   return this.status();
  }
  if(this.state==='LISTENING'){
   this.preRoll.push(input.slice());if(this.preRoll.length>PRE_ROLL)this.preRoll.shift();
   if(level<threshold){this.on=0;this.noise=Math.min(260,0.95*this.noise+0.05*level)}
   else this.on++;
   if(this.on>=ONSET){this.generation++;this.inputFrames=this.preRoll;this.preRoll=[];this.recorded=this.inputFrames.length;this.off=0;this.transition('RECORDING','consecutive energetic PCM frames')}
   return this.status()
  }
  if(this.state==='RECORDING'){
   this.inputFrames.push(input.slice());this.recorded++;this.off=level<threshold?this.off+1:0;
   if(this.off>=OFFSET||this.recorded>=MAX_RECORD_FRAMES){this.deadlineFor(5000);return this.transition('TRANSCRIBING',this.recorded>=MAX_RECORD_FRAMES?'maximum fixture utterance size':'end-of-utterance silence')}
  }
  return this.status()
 }
 // Local-only ephemeral PCM clip. Never returned by the HTTP command or persisted.
 utterancePCM(g){
  if(this.timeout()||!this.fresh(g,'TRANSCRIBING'))return null;
  const clip=new Int16Array(this.inputFrames.length*FRAME);this.inputFrames.forEach((f,i)=>clip.set(f,i*FRAME));return clip
 }
 transcriptReady(g,{text,language,confidence,source}){
  if(this.timeout()||!this.fresh(g,'TRANSCRIBING'))return false;
  fail(source==='FIXTURE_TRANSCRIPT'&&typeof text==='string'&&text.length<=1000&&LANGS.includes(language)&&Number.isFinite(confidence)&&confidence>=0&&confidence<=1,'invalid or nonfixture transcript');
  if(!text.trim()||confidence<0.7){this.generation++;this.listen('empty or low-confidence fixture transcript');return false}
  this.inputFrames=[];this.preRoll=[];this.bargeFrames=[];this.transcript=text;this.language=language;this.deadlineFor(10000);this.transition('THINKING','labelled fixture transcript only');return true
 }
 responseReady(g,{text,language,source}){
  if(this.timeout()||!this.fresh(g,'THINKING'))return false;
  fail(source==='FIXTURE_RESPONSE'&&typeof text==='string'&&text.trim()&&text.length<=1000&&language===this.language,'invalid response or language mismatch');
  this.response=text;this.deadlineFor(10000);this.transition('SYNTHESIZING','deterministic fixture response, no model inference');return true
 }
 audioReady(g,pcm){
  if(this.timeout()||!this.fresh(g,'SYNTHESIZING'))return false;
  fail(pcm instanceof Int16Array&&pcm.length>0&&pcm.length<=MAX_OUTPUT&&rms(pcm)>30,'bad or silent fixture output');
  this.output=pcm.slice();this.cursor=0;this.lastOutput=null;this.on=0;this.deadlineFor(Math.ceil(pcm.length/RATE*1000)+5000);this.transition('SPEAKING','local PCM queued, no physical speaker');return true
 }
 outputFrame(g){
  if(this.timeout()||!this.fresh(g,'SPEAKING'))return null;
  if(this.cursor>=this.output.length){this.listen('fixture playback complete; listening state restored');return null}
  const frame=new Int16Array(FRAME);frame.set(this.output.subarray(this.cursor,this.cursor+FRAME));this.cursor=Math.min(this.output.length,this.cursor+FRAME);this.lastOutput=frame.slice();return frame
 }
 failure(g,kind){fail(['STT_UNAVAILABLE','MODEL_UNAVAILABLE','TTS_UNAVAILABLE','DEVICE_LOST'].includes(kind),'invalid failure');
  if(this.timeout()||!this.armed||g!==this.generation)return false;
  const matching={STT_UNAVAILABLE:['TRANSCRIBING'],MODEL_UNAVAILABLE:['THINKING'],TTS_UNAVAILABLE:['SYNTHESIZING','SPEAKING']};
  if(kind!=='DEVICE_LOST'&&!matching[kind].includes(this.state))return false;
  if(kind==='DEVICE_LOST'){this.mute('DEVICE_LOST; explicit opt-in required');return true}this.generation++;this.listen(kind+'; no invented completion');return true
 }
}
export const VOICE_FIXTURES=Object.freeze({
 hindi:{language:'hi-IN',text:'आज की योजना बताओ',response:'यह केवल स्थानीय परीक्षण उत्तर है।'},
 urdu:{language:'ur-IN',text:'آج کی منصوبہ بندی بتاؤ',response:'یہ صرف مقامی آزمائشی جواب ہے۔'},
 hinglish:{language:'hinglish',text:'Ayat, aaj ka plan batao.',response:'Yeh sirf virtual test reply hai.'},
 english:{language:'en-IN',text:'What is my plan today?',response:'This is a virtual test reply.'}
});
export function voiceScenario(which,language='hindi',emit=()=>{}){
 fail(['normal','barge-in','stt-error','model-error','tts-error','timeout','wake','mute','device-loss'].includes(which)&&Object.hasOwn(VOICE_FIXTURES,language),'unknown voice fixture');
 let now=0;const v=new VoicePipeline({emit,clock:()=>now}),sample=VOICE_FIXTURES[language];
 v.start({wakeRequired:which==='wake'});if(which==='wake'){v.wake('not Ayat');v.wake('Ayat')}
 for(let i=0;i<ONSET;i++)v.frame(tone());for(let i=0;i<OFFSET;i++)v.frame(silence());
 const g=v.generation;
 if(which==='stt-error'){v.failure(g,'STT_UNAVAILABLE');return v.status()}
 if(which==='timeout'){now=5001;v.timeout();return v.status()}
 v.transcriptReady(g,{text:sample.text,language:sample.language,confidence:.95,source:'FIXTURE_TRANSCRIPT'});
 if(which==='model-error'){v.failure(g,'MODEL_UNAVAILABLE');return v.status()}
 v.responseReady(g,{text:sample.response,language:sample.language,source:'FIXTURE_RESPONSE'});
 if(which==='tts-error'){v.failure(g,'TTS_UNAVAILABLE');return v.status()}
 v.audioReady(g,tone(220,3500,12));
 if(which==='device-loss'){v.failure(g,'DEVICE_LOST');return v.status()}
 if(which==='mute'){v.mute();return v.status()}
 if(which==='barge-in'){
  const ref=v.outputFrame(g);for(let i=0;i<ONSET+2;i++)v.frame(ref,ref);
  for(let i=0;i<ONSET;i++)v.frame(tone(530,6000),ref);
  const next=v.generation;for(let i=0;i<OFFSET;i++)v.frame(silence());
  v.transcriptReady(next,{text:sample.text,language:sample.language,confidence:.95,source:'FIXTURE_TRANSCRIPT'});
  v.responseReady(next,{text:sample.response,language:sample.language,source:'FIXTURE_RESPONSE'});v.audioReady(next,tone(220,3500,6));while(v.outputFrame(next)){};return v.status()
 }
 while(v.outputFrame(g)){};return v.status()
}
