import {test} from 'node:test';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
import {capabilitySummary} from '../virtual/capability-packs.mjs';
import {callPythonWorker,validateWorkerBinary} from '../virtual/python-worker.mjs';
import {sanitizeLegacyExport,createEncryptedLegacyMigration,previewEncryptedMigration,planRollback} from '../virtual/legacy-migration.mjs';
import {resolveVoiceRoute,AudioDeviceRecovery,splitSpeechChunks} from '../virtual/voice-routing-policy.mjs';

function findPython(){
 const candidates=[
  process.env.AYAT_PYTHON_BIN,
  'C:\\Users\\tarik\\AppData\\Roaming\\uv\\python\\cpython-3.12-windows-x86_64-none\\python.exe',
  'python3',
  'python',
 ].filter(Boolean);
 for(const c of candidates){
  if(c.includes('\\')||c.includes('/')){if(existsSync(c))return c;continue}
  const r=spawnSync(c,['-c','import os,sys; print(os.path.realpath(sys.executable))'],{encoding:'utf8',timeout:5000,windowsHide:true});
  if(r.status===0&&r.stdout.trim())return r.stdout.trim();
 }
 throw Error('Python 3 executable required for ayat.worker.v1 test');
}

test('Rev31 capability packs preserve single controller and fence on emergency stop',()=>{
 const active=capabilitySummary({emergencyStopped:false});
 assert.equal(active.singleController,true);
 assert.equal(active.legacyMainRunning,false);
 assert.equal(active.offlineLlmInstalled,false);
 assert.equal(active.ollamaRequired,false);
 assert.equal(active.productionAuthorized,false);
 assert.equal(active.productionCases,107);
 assert.ok(active.packs.length>=10);
 const stopped=capabilitySummary({emergencyStopped:true});
 for(const p of stopped.packs){
  if(p.id==='core')assert.equal(p.effectiveState,'ACTIVE_LOCAL_STAGING');
  else assert.equal(p.effectiveState,'FENCED_EMERGENCY_STOP');
 }
});

test('Rev31 live HTTP /api/capabilities requires auth and reflects Stop state',async t=>{
 const engine=new VirtualEngine(':memory:',':memory:');
 const server=virtualServer(engine);
 const url=await listen(server);
 t.after(()=>new Promise(r=>{server.close(()=>{engine.close();r()})}));
 assert.equal((await fetch(url+'/api/capabilities')).status,403);
 const owner=engine.issue('owner');
 const res1=await fetch(url+'/api/capabilities',{headers:{Authorization:'Bearer '+owner}});
 assert.equal(res1.status,200);
 const body1=await res1.json();
 assert.equal(body1.emergencyStopped,false);
 assert.equal(body1.singleController,true);
 const stopRes=await fetch(url+'/api/control/stop',{method:'POST',headers:{Authorization:'Bearer '+owner,'X-AYAT-Request-Id':'stop-rev31-1'}});
 assert.equal(stopRes.status,200);
 const res2=await fetch(url+'/api/capabilities',{headers:{Authorization:'Bearer '+owner}});
 const body2=await res2.json();
 assert.equal(body2.emergencyStopped,true);
});

test('Rev31 authenticated Python worker IPC enforces HMAC, packs and fails closed',async()=>{
 const pythonBin=findPython();
 validateWorkerBinary(pythonBin);
 const cfg={pythonBin};
 const health=await callPythonWorker(cfg,'health');
 assert.equal(health.state,'READY');
 assert.equal(health.legacyMainLoaded,false);
 assert.equal(health.offlineLlm,false);
 const gov=await callPythonWorker(cfg,'resource.evaluate',{freeRamMiB:1024,totalRamMiB:16384,cpuPercent:40});
 assert.equal(gov.mode,'CRITICAL_MEMORY');
 assert.equal(gov.offlineLlmAllowed,false);
 const okStream=await callPythonWorker(cfg,'live_tv.validate_url',{url:'https://cdn.example.org/live.m3u8'});
 assert.equal(okStream.valid,true);
 assert.equal(okStream.rightsVerified,false);
 const badStream=await callPythonWorker(cfg,'live_tv.validate_url',{url:'http://127.0.0.1:8080/internal'});
 assert.equal(badStream.valid,false);
 const ranked=await callPythonWorker(cfg,'life.rank',{quietHours:false,candidates:[{kind:'weather',priority:40},{kind:'hydration',priority:80}]});
 assert.equal(ranked.shouldSuggest,true);
 assert.equal(ranked.suggestion.kind,'hydration');
 const silent=await callPythonWorker(cfg,'life.rank',{quietHours:true,candidates:[{kind:'hydration',priority:99}]});
 assert.equal(silent.shouldSuggest,false);
 const cat=await callPythonWorker(cfg,'connectors.catalog');
 assert.equal(cat.credentialsStored,false);
 assert.equal(cat.liveConnectionsVerified,false);
 assert.ok(cat.connectors.length>=10);
 await assert.rejects(()=>callPythonWorker(cfg,'shell.exec',{cmd:'whoami'}),{code:400});
});

test('Rev31 encrypted legacy migration strips secrets and rolls back deterministically',async()=>{
 const legacy={
  facts:{
   preferred_city:'Balasore',
   gemini_api_key:'should-never-migrate',
   oauth_token:'tok-secret',
   note_with_key:'AIzaSyABCDEFGHIJKLMNOPQRSTUVWXYZ123456',
  },
  notes:[{id:'n1',text:'Assalamu alaikum â€” à¤¨à¤®à¤¸à¥à¤¤à¥‡ â€” Ø§Ø³Ù„Ø§Ù… Ø¹Ù„ÛŒÚ©Ù…'}],
  routines:[{id:'r1',name:'Morning check-in'}],
 };
 const s=sanitizeLegacyExport(legacy);
 assert.equal(s.importedCount,3);
 assert.equal(s.skipped.length,3);
 const pw='Rev31MigrationPass!2026';
 const {envelope,rollbackReceipt}=await createEncryptedLegacyMigration(legacy,pw);
 assert.equal(envelope.format,'AYAT_ENCRYPTED_RECOVERY_1');
 const preview=await previewEncryptedMigration(envelope,pw);
 assert.equal(preview.sourceDigest,rollbackReceipt.sourceDigest);
 assert.equal(preview.snapshot.records.find(r=>r.type==='schedule').enabled,false);
 const existing=[{id:'keep-1',type:'note',text:'Existing Rev30 note'},...preview.snapshot.records];
 const rb=planRollback(existing,rollbackReceipt);
 assert.deepEqual(rb.keep.map(r=>r.id),['keep-1']);
 assert.equal(rb.removedCount,3);
});

test('Rev31 voice routing blocks missing female voice and supports bounded Bluetooth recovery',()=>{
 const blocked=resolveVoiceRoute({locale:'ur-IN',installedFemaleVoices:[{name:'Male Voice',gender:'Male',locale:'ur-IN'}]});
 assert.equal(blocked.state,'BLOCKED_NO_EXACT_FEMALE_VOICE');
 assert.equal(blocked.spoken,false);
 const local=resolveVoiceRoute({locale:'hinglish',installedFemaleVoices:[{name:'Swara',gender:'Female',locale:'hi-IN'}]});
 assert.equal(local.state,'READY_LOCAL_FEMALE_VOICE');
 assert.equal(local.voice,'Swara');
 const cloud=resolveVoiceRoute({locale:'hi-IN',installedFemaleVoices:[],neuralCloudAuthorized:true});
 assert.equal(cloud.state,'READY_AUTHORIZED_NEURAL_CLOUD');
 const textOnly=resolveVoiceRoute({locale:'en-IN',installedFemaleVoices:[],textReplyConsent:true});
 assert.equal(textOnly.state,'TEXT_REPLY_ONLY_CONSENTED');

 let now=0;
 const bt=new AudioDeviceRecovery({maxRetries:2,cooldownMs:500,now:()=>now});
 bt.select('bt-earbuds-1');
 assert.equal(bt.onDisconnect('A2DP_DROP').state,'RECOVERING');
 assert.equal(bt.canRetry(),false);
 now=600;
 assert.equal(bt.canRetry(),true);
 assert.equal(bt.onDisconnect('A2DP_DROP').state,'RECOVERING');
 assert.equal(bt.onDisconnect('A2DP_DROP').state,'BLOCKED_DEVICE_LOST');
 assert.equal(bt.onRecovered().state,'SELECTED');

 const chunks=splitSpeechChunks('Assalamu alaikum! à¤¯à¤¹ à¤à¤• à¤Ÿà¥‡à¤¸à¥à¤Ÿ à¤µà¤¾à¤•à¥à¤¯ à¤¹à¥ˆà¥¤ How are you today Tarik? ðŸ˜Š',30);
 assert.ok(chunks.length>=2);
 for(const c of chunks)assert.ok(!/[\uD800-\uDBFF]$/.test(c));
});
