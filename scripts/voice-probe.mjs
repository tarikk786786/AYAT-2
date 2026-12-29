// Optional actual file-based diagnostic. No microphone, speaker, network, downloaded model or arbitrary shell.
import {spawnSync} from 'node:child_process';
import {mkdtempSync,rmSync,writeFileSync,readFileSync,mkdirSync,copyFileSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {performance} from 'node:perf_hooks';
import {readWav,writeWav,rms,splitFrames,VoicePipeline,silence,voiceScenario,FRAME_MS} from '../virtual/voice-pipeline.mjs';
const root=fileURLToPath(new URL('../',import.meta.url)),out=join(root,'docs','gate','verification'),dir=mkdtempSync(join(tmpdir(),'ayat-voice-probe-'));
const text='Hello Tarik. This is an offline female voice diagnostic. You can interrupt this test sentence.';
const report={scope:'actual local speech file synthesis and PCM analysis, no physical playback or microphone',voiceId:'slt',language:'English US diagnostic only',inputText:text,realMicrophone:false,realPlayback:false,realAIModel:false,realWakeWord:false,tts:{state:'BLOCKED'},stt:{state:'BLOCKED'},pcm:{state:'BLOCKED'}};
function ff(args){return spawnSync('ffmpeg',['-nostdin','-hide_banner','-loglevel','error',...args],{cwd:dir,encoding:'utf8',timeout:20000,maxBuffer:2*1024*1024,windowsHide:true})}
const round=x=>Number(x.toFixed(2));
try{
 mkdirSync(out,{recursive:true});writeFileSync(join(dir,'utterance.txt'),text);
 const start=performance.now(),tts=ff(['-f','lavfi','-i','flite=textfile=utterance.txt:voice=slt','-ar','16000','-ac','1','-c:a','pcm_s16le','sample.wav']);
 report.tts={state:tts.status===0?'SYNTHESIZED_FILE':'BLOCKED',exit:tts.status,error:(tts.stderr||tts.error?.message||'').trim().slice(0,400),synthesisMs:round(performance.now()-start)};
 if(tts.status!==0)throw Error('local FFmpeg/Flite unavailable');
 const bytes=readFileSync(join(dir,'sample.wav')),wav=readWav(bytes),frames=splitFrames(wav.pcm);let peak=0,clipped=0;for(const v of wav.pcm){peak=Math.max(peak,Math.abs(v));if(Math.abs(v)>=32767)clipped++}
 const transitions=[];let frameIndex=0;const v=new VoicePipeline({emit:e=>transitions.push({frame:frameIndex,state:e.state,reason:e.reason})});v.start();
 for(const frame of frames){v.frame(frame);frameIndex++}for(let i=0;i<40;i++){v.frame(silence());frameIndex++}
 const firstSpeech=transitions.find(e=>e.state==='RECORDING'),end=transitions.find(e=>e.state==='TRANSCRIBING'),lastEnergetic=frames.findLastIndex(f=>rms(f)>=550);
 const clip=v.utterancePCM(v.generation);if(clip?.length)writeFileSync(join(dir,'segmented.wav'),writeWav(clip));
 report.pcm={segmentedSamples:clip?.length??0,segmentedDurationMs:clip?round(clip.length/16):0,state:firstSpeech&&end&&clip?.length?'ENERGY_GATE_SEGMENTED':'BLOCKED',sampleRate:wav.rate,channels:wav.channels,durationMs:round(wav.durationMs),samples:wav.pcm.length,bytes:bytes.length,rms:round(rms(wav.pcm)),peak,clippedSamples:clipped,frameCount:frames.length,onsetMs:firstSpeech?firstSpeech.frame*FRAME_MS:null,endpointMs:end?end.frame*FRAME_MS:null,lastEnergeticFrameMs:lastEnergetic*FRAME_MS,endpointBeforeLastEnergetic:!!end&&end.frame<lastEnergetic,transitions};
 copyFileSync(join(dir,'sample.wav'),join(out,'voice-slt-diagnostic.wav'));
 const asr=ff(['-i','segmented.wav','-af','asr,ametadata=mode=print:file=recognition.txt','-f','null','-']);
 const raw=existsSync(join(dir,'recognition.txt'))?readFileSync(join(dir,'recognition.txt'),'utf8'):'',lines=raw.split(/\r?\n/).filter(x=>x.startsWith('lavfi.asr.text=')).map(x=>x.slice('lavfi.asr.text='.length).trim()).filter(Boolean);
 report.stt={state:asr.status===0&&lines.length?'TRANSCRIPT_OBSERVED_NOT_ACCURACY_CERTIFIED':'BLOCKED_NO_TRANSCRIPT',exit:asr.status,error:(asr.stderr||asr.error?.message||'').trim().slice(0,400),transcript:lines.join(' ')||null};
 const durations=[];for(let i=0;i<200;i++){const a=performance.now();voiceScenario(i%2?'barge-in':'normal','hindi');durations.push(performance.now()-a)}durations.sort((a,b)=>a-b);
 report.fixtureBenchmark={cycles:200,medianComputeMs:round(durations[99]),p95ComputeMs:round(durations[189]),bargeInFrames:3,bargeInPCMTimeMs:60,note:'virtual computation and frame duration, not measured physical latency'};
}catch(e){report.error=e.message}
finally{rmSync(dir,{recursive:true,force:true});writeFileSync(join(out,'voice-probe.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));if(report.tts.state!=='SYNTHESIZED_FILE'||report.pcm.state!=='ENERGY_GATE_SEGMENTED'||report.pcm.endpointBeforeLastEnergetic)process.exitCode=1;else if(report.stt.state==='BLOCKED_NO_TRANSCRIPT')process.exitCode=2}
