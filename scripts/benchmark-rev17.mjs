// Bounded local PCM benchmark only; not a microphone, model or Windows benchmark.
import {performance} from 'node:perf_hooks';
import {encodePCM} from '../virtual/mic-capture.mjs';
import {readWav} from '../virtual/voice-pipeline.mjs';
const rate=48000,seconds=15;
const samples=Float32Array.from({length:rate*seconds},(_,n)=>.2*Math.sin(n*Math.PI*2*440/rate));
const timings=[],before=process.memoryUsage().rss;let peak=before;
for(let i=0;i<10;i++){const start=performance.now();const bytes=encodePCM([samples],rate);const result=readWav(Buffer.from(bytes));if(result.pcm.length!==240000)throw Error('invalid conversion');timings.push(performance.now()-start);peak=Math.max(peak,process.memoryUsage().rss)}
timings.sort((a,b)=>a-b);
console.log(JSON.stringify({scope:'synthetic in-process full 15-second 48 kHz to 16 kHz WAV encode+parse only',platform:process.platform,node:process.version,iterations:timings.length,medianMs:timings[5],maxMs:timings[9],rssBeforeMiB:before/1048576,sampledMaxRssMiB:peak/1048576,productionPerformanceCertified:false},null,2))
