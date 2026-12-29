// Real file-to-text acceptance diagnostic through AYAT's actual HTTP controller.
// Explicit trusted decoder + model + matching synthetic WAV. No microphone,
// credentials, model generation, external service, transcript retention or fake runner.
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
import {voiceConfig} from '../virtual/local-voice.mjs';
import {phrases,retainedEnglishReference,wordError,localFile} from '../host/probes.mjs';
import {MAX_WAV_BYTES} from '../virtual/local-voice.mjs';
const [decoder,model,audio,locale='en-IN',vadModel]=process.argv.slice(2);
if(!decoder||!model||!audio||!Object.hasOwn(phrases,locale)){console.error('Usage: node installer/probe-real-stt.mjs DECODER MODEL MATCHING_SYNTHETIC_WAV LOCALE [VAD_MODEL]');process.exit(1)}
const config=voiceConfig(resolve(decoder),resolve(model),{vadModel:vadModel?resolve(vadModel):null}),file=localFile(resolve(audio),{extension:'.wav',maxBytes:MAX_WAV_BYTES});
const dir=mkdtempSync(join(tmpdir(),'ayat-real-stt-'));let e,server;
try{
 e=new VirtualEngine(join(dir,'journal.db'),join(dir,'effects.db'),Date.now,null,config);
 server=virtualServer(e);const url=await listen(server),owner=e.issue(),viewer=e.issue('viewer');
 const bytes=readFileSync(file),send=(token,consent='file-stt')=>fetch(url+'/api/voice/transcribe',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'audio/wav','X-AYAT-Voice-Consent':consent,'X-AYAT-Language':locale,'X-AYAT-Request-ID':'real-stt-probe','X-AYAT-Audio-Fence':e.audioFence('owner')},body:bytes});
 const denied=await send(viewer);if(denied.status!==403)throw Error('Viewer speech admission failed');
 const missing=await send(owner,'no-consent');if(missing.status!==403)throw Error('Missing consent was not denied');
 const start=performance.now(),response=await send(owner),x=await response.json();
 if(!response.ok||x.state!=='TRANSCRIPT_REVIEW_REQUIRED'||typeof x.text!=='string'||!x.text.trim())throw Error('Real STT endpoint failed: '+response.status+' '+(x.error??'invalid response'));
 const retained=bytes.equals(readFileSync(new URL("../fixtures/voice/english_slt_diagnostic.wav",import.meta.url)));
 const metrics=retained&&locale!=="en-IN"?null:wordError(retained?retainedEnglishReference:phrases[locale],x.text);
 const overview=e.overview(owner);
 if(JSON.stringify(overview).includes(x.text))throw Error('Recognized transcript unexpectedly persisted in workspace projection');
 console.log(JSON.stringify({state:'REAL_DECODER_HTTP_TRANSCRIPT_OBSERVED',platform:process.platform,locale,elapsedMs:Math.round(performance.now()-start),metrics,vadConfigured:!!config.vadModel,viewerDenied:true,consentRequired:true,transcriptRetained:false,physicalMic:false,productionCertified:false},null,2))
}catch(err){console.error('Blocked: '+err.message);process.exitCode=1}
finally{if(server){server.closeAllConnections();await new Promise(r=>server.close(r))}e?.close();rmSync(dir,{recursive:true,force:true})}
