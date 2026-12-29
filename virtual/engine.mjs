// Rev13 virtual-only engine. All effects target disconnected fixture data.
import {DatabaseSync} from 'node:sqlite';
import {randomUUID} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {Lab,expect,digest} from './reference.mjs';
import {voiceScenario} from './voice-pipeline.mjs';
import {calculate,parseLocal} from './local-tools.mjs';
import {infer,inferenceConfig,validatePrompt} from './local-inference.mjs';
import {routerConfig,discoverRouter,routerInfer} from './online-router.mjs';
import {mcpConfig,discoverMcp,callMcp,callArguments} from './local-mcp.mjs';
import {browserConfig,captureBrowser,listPreviewTabs} from './local-browser.mjs';
import {synthesisConfig,synthesize,listFemaleVoices} from './local-synthesis.mjs';
import {voiceConfig,transcribe} from './local-voice.mjs';
import {DeviceHub,hiddenDeviceHub} from './device-hub.mjs';
import {recoveryDocument,validateRecovery} from './workspace-recovery.mjs';
export const workflows=JSON.parse(readFileSync(new URL('../catalog/rev10-workflows.json',import.meta.url),'utf8')).workflows;
const types=['note','goal','artifact','schedule','connector','device','candidate','workflow','task','chat','reminder'];
const typeEvent={note:'memory.changed',goal:'goal.changed',artifact:'artifact.verified',schedule:'automation.state',connector:'connector.changed',device:'device.changed',candidate:'incident.changed',workflow:'automation.state',task:'task.changed',chat:'gateway.session',reminder:'automation.state'};
const validId=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,100}$/.test(v);
const str=(v,n=1000)=>typeof v==='string'&&v.trim().length>0&&v.length<=n;
const decode=v=>JSON.parse(v);
export class VirtualEngine extends Lab{
 constructor(path=':memory:',providerPath=':memory:',clock=()=>Date.now(),config=null,voice=null,voiceRunner=undefined,synthesis=null,synthesisRunner=undefined,browserAdapter=null,browserRunner=undefined,mcpAdapter=null){
  const checked=config?inferenceConfig(config.port,config.model,{timeoutMs:config.timeoutMs}):null;
  const speech=voice?voiceConfig(voice.binary,voice.model,{timeoutMs:voice.timeoutMs,vadModel:voice.vadModel??null}):null;
  const tts=synthesis?synthesisConfig(synthesis.binary,{timeoutMs:synthesis.timeoutMs}):null;
  const browserChecked=browserAdapter?browserConfig(browserAdapter.port,browserAdapter.target,{timeoutMs:browserAdapter.timeoutMs}):null;
  const mcpChecked=mcpAdapter?mcpConfig(mcpAdapter.binary,mcpAdapter.entry,mcpAdapter.protocol,{timeoutMs:mcpAdapter.timeoutMs,readOnlyTool:mcpAdapter.readOnlyTool}):null;
  super(path,clock);this.deviceHub=new DeviceHub(clock,(state,id)=>this.emit('pair.changed',{kind:'LOCAL_KEY_PROOF_V1',state,adapterId:id,productionCertified:false}));this.mcpAdapter=mcpChecked;this.mcpJob=null;this.mcpStage=null;this.mcpIds=new Set();this.mcpState=mcpChecked?'CONFIGURED_UNVERIFIED':'DISABLED';this.browserAdapter=browserChecked;this.browserRunner=browserRunner;this.frameJob=null;this.frameLast=-Infinity;this.frameObservedEpoch=null;this.ttsConfig=tts;this.ttsRunner=synthesisRunner;this.ttsState=tts?'CONFIGURED_UNVERIFIED':'DISABLED';this.ttsJob=null;this.ttsIds=new Set();this.sttConfig=speech;this.sttRunner=voiceRunner;this.sttState=speech?'CONFIGURED_UNVERIFIED':'DISABLED';this.sttJob=null;this.voiceUpload=null;this.sttGeneration=0;this.sttIds=new Set();this.inferenceConfig=checked;this.inferenceState=checked?'CONFIGURED_UNVERIFIED':'DISABLED';this.inferenceJob=null;this.inferenceIds=new Set();this.routerJob=null;this.routerStage=null;this.routerExpiry=null;this.routerPrincipal=null;this.closed=false;this.provider=new DatabaseSync(providerPath);
  this.provider.exec('PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY,hash TEXT NOT NULL,receipt TEXT NOT NULL)');
  this.db.exec('CREATE TABLE IF NOT EXISTS objects(type TEXT NOT NULL,id TEXT NOT NULL,version INTEGER NOT NULL,body TEXT NOT NULL,PRIMARY KEY(type,id)); CREATE TABLE IF NOT EXISTS tombstones(type TEXT NOT NULL,id TEXT NOT NULL,version INTEGER NOT NULL,PRIMARY KEY(type,id));');
  // Persist only the privacy fence; ephemeral lease ownership/epoch rotates on restart.
  this.db.prepare("INSERT OR IGNORE INTO meta VALUES('browserPrivacy','0')").run();
  if(this.meta('browserPrivacy')==='1'){this.browser.privacy=true;this.browser.holder='blocked'}
  // Voice fixture is deliberately muted after every process start; never restore a capture lease.
  this.db.prepare("INSERT OR IGNORE INTO meta VALUES('voiceFixtureState','MUTED')").run();
  if(this.meta('voiceFixtureState')!=='MUTED')this.tx(()=>{this.setMeta('voiceFixtureState','MUTED');this.emit('voice.state',{state:'MUTED',reason:'restart cleared fixture consent',fixture:true,capture:false,playback:false,realSTT:false,realTTS:false})});
  // Staging text requests are never replayed after a crash. Record the interrupted prior run.
  const priorInference=this.db.prepare("SELECT payload FROM events WHERE type='route.changed' AND json_extract(payload,'$.kind')='LOCAL_TEXT_STAGING' ORDER BY n DESC LIMIT 1").get();
  if(priorInference&&decode(priorInference.payload).state==='LOCAL_INFERENCE_RUNNING')this.emit('route.changed',{state:'CANCELLED_RESTART',kind:'LOCAL_TEXT_STAGING',modelIdentityVerified:false,productionCertified:false});
  const priorSpeech=this.db.prepare("SELECT payload FROM events WHERE type='voice.state' AND json_extract(payload,'$.kind')='LOCAL_FILE_STT' ORDER BY n DESC LIMIT 1").get();
  if(priorSpeech&&decode(priorSpeech.payload).state==='LOCAL_STT_RUNNING')this.emit('voice.state',{kind:'LOCAL_FILE_STT',state:'CANCELLED_RESTART',productionCertified:false});
  const priorTts=this.db.prepare("SELECT payload FROM events WHERE type='voice.state' AND json_extract(payload,'$.kind')='LOCAL_FILE_TTS' ORDER BY n DESC LIMIT 1").get();
  if(priorTts&&decode(priorTts.payload).state==='LOCAL_TTS_RUNNING')this.emit('voice.state',{kind:'LOCAL_FILE_TTS',state:'CANCELLED_RESTART',productionCertified:false});
  const priorMcp=this.db.prepare("SELECT payload FROM events WHERE type='connector.changed' AND json_extract(payload,'$.kind')='LOCAL_MCP_DISCOVERY' ORDER BY n DESC LIMIT 1").get();
  if(priorMcp&&['MCP_DISCOVERY_RUNNING','MCP_CALL_RUNNING'].includes(decode(priorMcp.payload).state))this.emit('connector.changed',{kind:'LOCAL_MCP_DISCOVERY',state:'CANCELLED_RESTART',productionCertified:false});
  // Any prepared dispatch surviving a crash is ambiguous, never automatically retried.
  this.tx(()=>{for(const e of this.db.prepare("SELECT id FROM effects WHERE state='DISPATCHED'").all()){this.db.prepare("UPDATE effects SET state='UNKNOWN' WHERE id=?").run(e.id);this.emit('effect.changed',{effectId:e.id,state:'UNKNOWN',reason:'restart reconciliation required'});this.effectTask(e.id,'UNKNOWN')}});
 }
 close(){this.closed=true;this.deviceHub.clear();this.voiceUpload=null;this.clearRouterStage();this.routerJob?.controller.abort();if(this.inferenceConfig?.mode==='online-router')this.inferenceConfig=null;this.mcpJob?.controller.abort();this.frameJob?.controller.abort();this.ttsJob?.controller.abort();this.sttJob?.controller.abort();this.inferenceJob?.controller.abort();this.provider.close();super.close()}
 revoke(token){const p=this.tokens.get(token);if(p?.role==='owner')this.deviceHub.revokeOwner(p.id);if(p&&(this.routerStage?.principal===p.id||this.routerJob?.principal===p.id||this.routerPrincipal===p.id))this.clearRouter('CANCELLED_REVOKED');if(p&&this.inferenceJob?.principal===p.id)this.cancelInference('CANCELLED_REVOKED');if(p&&(this.sttJob?.principal===p.id||this.voiceUpload?.principal===p.id))this.cancelStt('CANCELLED_REVOKED');if(p&&this.ttsJob?.principal===p.id)this.cancelTts('CANCELLED_REVOKED');if(p&&this.frameJob?.principal===p.id)this.cancelFrame();if(p&&(this.mcpJob?.principal===p.id||this.mcpStage?.principal===p.id))this.cancelMcp('CANCELLED_REVOKED');super.revoke(token)}
 computeState(role='owner'){
  if(role!=='owner')return 'OWNER_ONLY';
  return this.voiceUpload?'VOICE_UPLOAD':this.sttJob?'RECOGNIZING':this.inferenceJob?'THINKING':this.ttsJob?'VOICE_OUTPUT_OR_INVENTORY':this.mcpJob?'MCP_WORK':this.routerJob?'ROUTER_DISCOVERY':'IDLE'
 }
 computeBusy(){return this.computeState()!=='IDLE'}
 reserveVoiceUpload(token,id){
  const p=this.auth(token,['owner']);this.active();expect(!this.computeBusy(),409,'one local compute job at a time');
  const slot={principal:p.id,id,epoch:this.meta('epoch'),generation:this.sttGeneration};this.voiceUpload=slot;return slot
 }
 releaseVoiceUpload(slot){if(this.voiceUpload!==slot)return false;this.voiceUpload=null;return true}
 mcpStatus(role){return role==='owner'?{enabled:!!this.mcpAdapter,state:this.mcpState,protocol:this.mcpAdapter?.protocol??null,readOnlyTool:this.mcpAdapter?.readOnlyTool??null,productionCertified:false}:{enabled:false,state:'OWNER_ONLY',productionCertified:false}}
 mcpEvent(state){this.mcpState=state;if(!this.closed)this.emit('connector.changed',{kind:'LOCAL_MCP_DISCOVERY',state,productionCertified:false})}
 cancelMcp(state='CANCELLED'){this.mcpStage=null;if(!this.mcpJob||this.mcpJob.controller.signal.aborted)return false;this.mcpJob.controller.abort();this.mcpEvent(state);return true}
 async inspectMcp(token,id,clientSignal){
  const p=this.auth(token,['owner']);this.active();expect(this.mcpAdapter,409,'local MCP discovery disabled');
  expect(validId(id)&&!this.mcpIds.has(id)&&this.mcpIds.size<4096,409,'invalid or duplicate MCP request ID');
  expect(!this.computeBusy()&&!clientSignal?.aborted,409,'one local compute job at a time');
  this.mcpIds.add(id);const job={principal:p.id,controller:new AbortController(),epoch:Number(this.meta('epoch'))};this.mcpJob=job;
  const cancel=()=>{if(this.mcpJob===job)this.cancelMcp('CANCELLED_CLIENT')};clientSignal?.addEventListener('abort',cancel,{once:true});
  try{this.mcpEvent('MCP_DISCOVERY_RUNNING');const out=await discoverMcp(this.mcpAdapter,job.controller.signal);
   expect(!this.closed&&!job.controller.signal.aborted&&this.meta('stop')==='0'&&Number(this.meta('epoch'))===job.epoch,409,'MCP discovery cancelled');
   this.auth(token,['owner']);this.mcpEvent(out.state);return out
  }catch(e){if(!this.closed&&!job.controller.signal.aborted)this.mcpEvent(e.code===504?'MCP_DISCOVERY_TIMEOUT':'MCP_DISCOVERY_BLOCKED');throw e}
  finally{clientSignal?.removeEventListener('abort',cancel);if(this.mcpJob===job)this.mcpJob=null}
 }
 stageMcp(token,tool,args){
  const p=this.auth(token,['owner']);this.active();expect(!this.browser.privacy,409,'private mode blocks MCP calls');
  expect(typeof tool==='string'&&this.mcpAdapter?.readOnlyTool===tool,403,'tool not explicitly allowlisted');
  expect(!this.computeBusy(),409,'one local compute job at a time');
  const clean=callArguments(args),id=randomUUID(),epoch=this.meta('epoch'),expires=this.clock()+30000;
  const hash=digest({id,epoch,tool,args:clean,expires});
  this.mcpStage={principal:p.id,id,hash,tool,args:clean,epoch,expires};
  return {id,hash,tool,args:clean,expires,productionCertified:false}
 }
 discardMcp(token,id){
  const p=this.auth(token,['owner']);
  if(this.mcpStage?.principal===p.id&&this.mcpStage.id===id)this.mcpStage=null;
  return {state:'DISCARDED'}
 }
 async confirmMcp(token,id,hash,clientSignal){
  const p=this.auth(token,['owner']);this.active();const a=this.mcpStage;
  expect(!this.browser.privacy&&a&&a.principal===p.id&&a.id===id&&a.hash===hash&&a.expires>this.clock()&&a.epoch===this.meta('epoch'),409,'missing, stale or mismatched one-time MCP approval');
  expect(!this.computeBusy()&&!clientSignal?.aborted,409,'one local compute job at a time');
  this.mcpStage=null;const job={principal:p.id,controller:new AbortController(),epoch:a.epoch};this.mcpJob=job;
  const cancel=()=>{if(this.mcpJob===job)this.cancelMcp('CANCELLED_CLIENT')};clientSignal?.addEventListener('abort',cancel,{once:true});
  try{
   this.mcpEvent('MCP_CALL_RUNNING');const out=await callMcp(this.mcpAdapter,job.controller.signal,a.tool,a.args);
   expect(!this.closed&&!job.controller.signal.aborted&&this.meta('stop')==='0'&&this.meta('epoch')===job.epoch&&!this.browser.privacy,409,'MCP call cancelled; outcome may be unknown');
   this.auth(token,['owner']);this.mcpEvent(out.state);return out
  }catch(e){if(!this.closed&&!job.controller.signal.aborted)this.mcpEvent(e.code===504?'MCP_CALL_TIMEOUT_UNKNOWN':'MCP_CALL_BLOCKED_OR_UNKNOWN');throw e}
  finally{clientSignal?.removeEventListener('abort',cancel);if(this.mcpJob===job)this.mcpJob=null}
 }
 configureMcp(token,body){
  this.auth(token,['owner']);this.active();expect(!this.browser.privacy,409,'private mode blocks MCP configuration');
  expect(!this.mcpJob,409,'MCP operation in progress');
  expect(body.trusted===true,403,'Confirm trusted local executable and entry file.');
  const cfg=mcpConfig(body.binary,body.entry,body.protocol,{readOnlyTool:body.tool||null});
  this.cancelMcp();this.mcpAdapter=cfg;this.mcpEvent('CONFIGURED_UNVERIFIED');return this.mcpStatus('owner')
 }
 disconnectMcp(token){
  this.auth(token,['owner']);this.cancelMcp('CANCELLED_DISCONNECT');this.mcpAdapter=null;this.mcpEvent('DISABLED');return this.mcpStatus('owner')
 }
 async previewTabs(token,port,signal){
  this.auth(token,['owner']);this.active();expect(!this.browser.privacy,409,'private mode blocks browser discovery');const epoch=this.browser.epoch,stop=this.meta('epoch');
  const tabs=await listPreviewTabs(port,signal);
  this.auth(token,['owner']);expect(!this.closed&&!signal?.aborted&&!this.browser.privacy&&epoch===this.browser.epoch&&stop===this.meta('epoch')&&this.meta('stop')==='0',409,'tab discovery cancelled');return {tabs}
 }
 configureBrowser(token,port,target){
  const p=this.auth(token,['owner']);this.active();expect(!this.browser.privacy,409,'private mode blocks browser configuration');
  const cfg=browserConfig(port,target);this.cancelFrame();this.browserAdapter=cfg;this.browser.epoch++;this.browser.holder='agent';this.browser.expires=0;this.frameLast=-Infinity;this.emit('browser.changed',{kind:'LOCAL_BROWSER_PREVIEW',state:'CONFIGURED_UNVERIFIED',productionCertified:false});return this.browserStatus(p)
 }
 disconnectBrowser(token){
  const p=this.auth(token,['owner']);this.cancelFrame();this.browserAdapter=null;this.browser.epoch++;this.browser.holder=this.browser.privacy?'blocked':'agent';this.browser.expires=0;this.emit('browser.changed',{kind:'LOCAL_BROWSER_PREVIEW',state:'DISABLED',productionCertified:false});return this.browserStatus(p)
 }
 browserStatus(principal){
  if(principal.role!=='owner')return {enabled:false,eligible:false,epoch:0};
  return {enabled:!!this.browserAdapter,eligible:!!this.browserAdapter&&this.meta('stop')==='0'&&!this.browser.privacy&&this.browser.holder===principal.id&&this.browser.expires>this.clock(),epoch:this.browser.epoch,expiresAt:this.browser.holder===principal.id?this.browser.expires:0}
 }
 cancelFrame(){this.frameJob?.controller.abort()}
 async browserFrame(token,epoch,clientSignal){
  const p=this.auth(token,['owner']);this.active();const status=this.browserStatus(p);
  expect(status.enabled&&status.eligible&&epoch===status.epoch,409,'browser preview requires a current non-private owner lease');
  expect(!this.frameJob&&this.clock()-this.frameLast>=750,409,'browser preview busy or rate limited');
  expect(!clientSignal?.aborted,409,'browser preview cancelled');
  this.frameLast=this.clock();const job={principal:p.id,controller:new AbortController(),epoch};this.frameJob=job;
  const cancel=()=>job.controller.abort();clientSignal?.addEventListener('abort',cancel,{once:true});
  try{
   const out=await captureBrowser(this.browserAdapter,job.controller.signal,this.browserRunner);
   expect(!job.controller.signal.aborted&&!this.closed,409,'browser preview cancelled');const now=this.browserStatus(this.auth(token,['owner']));
   expect(now.eligible&&now.epoch===epoch,409,'browser preview lease expired or changed');if(this.frameObservedEpoch!==epoch){this.frameObservedEpoch=epoch;this.emit('browser.changed',{kind:'LOCAL_BROWSER_PREVIEW',state:'FRAME_RECEIVED',width:out.width,height:out.height,productionCertified:false})}return out
  }finally{clientSignal?.removeEventListener('abort',cancel);if(this.frameJob===job)this.frameJob=null}
 }
 ttsStatus(role){return role==='owner'?{state:this.ttsState,enabled:!!this.ttsConfig,productionCertified:false}:{state:'OWNER_ONLY',enabled:false,productionCertified:false}}
 ttsEvent(state){this.ttsState=state;if(!this.closed)this.emit('voice.state',{kind:'LOCAL_FILE_TTS',state,productionCertified:false,capture:false,playback:false})}
 cancelTts(state='CANCELLED'){
  if(!this.ttsJob||this.ttsJob.controller.signal.aborted)return false;
  this.ttsJob.controller.abort();this.ttsEvent(state);return true
 }
 async voiceInventory(token,clientSignal){
  const p=this.auth(token,['owner']);this.active();expect(this.ttsConfig,409,'Windows female voices not configured');
  expect(!this.computeBusy()&&!clientSignal?.aborted,409,'one local compute job at a time');
  const job={principal:p.id,controller:new AbortController(),epoch:this.meta('epoch')};this.ttsJob=job;const cancel=()=>job.controller.abort();clientSignal?.addEventListener('abort',cancel,{once:true});
  try{const voices=await listFemaleVoices(this.ttsConfig,job.controller.signal,this.ttsRunner);this.auth(token,['owner']);expect(!this.closed&&!job.controller.signal.aborted&&this.meta('epoch')===job.epoch&&this.meta('stop')==='0',409,'voice inventory cancelled');return {voices,productionCertified:false}}
  finally{clientSignal?.removeEventListener('abort',cancel);if(this.ttsJob===job)this.ttsJob=null}
 }
 async speakFile(token,id,text,locale,clientSignal,voiceName){
  const p=this.auth(token,['owner']);this.active();
  expect(this.ttsConfig,409,'local female synthesis not enabled');
  expect(validId(id),400,'invalid synthesis request ID');
  expect(!clientSignal?.aborted,409,'speech synthesis cancelled');
  expect(!this.computeBusy(),409,'one local compute job at a time');
  expect(!this.ttsIds.has(id)&&this.ttsIds.size<4096,409,'duplicate synthesis request or session limit reached');
  this.ttsIds.add(id);const job={principal:p.id,controller:new AbortController(),epoch:Number(this.meta('epoch'))};this.ttsJob=job;
  const cancel=()=>{if(this.ttsJob===job)this.cancelTts('CANCELLED_CLIENT')};clientSignal?.addEventListener('abort',cancel,{once:true});
  try{
   this.ttsEvent('LOCAL_TTS_RUNNING');const out=await synthesize(this.ttsConfig,text,locale,job.controller.signal,this.ttsRunner,voiceName);
   expect(!job.controller.signal.aborted&&!this.closed&&this.meta('stop')==='0'&&Number(this.meta('epoch'))===job.epoch,409,'speech synthesis cancelled');
   this.auth(token,['owner']);this.ttsEvent('LOCAL_WAV_GENERATED_UNVERIFIED');return out
  }catch(e){if(!this.closed&&!job.controller.signal.aborted)this.ttsEvent(e.code===504?'LOCAL_TTS_TIMEOUT':'LOCAL_TTS_BLOCKED');throw e}
  finally{clientSignal?.removeEventListener('abort',cancel);if(this.ttsJob===job)this.ttsJob=null}
 }
 sttStatus(role){return role==='owner'?{state:this.sttState,enabled:!!this.sttConfig,vad:this.sttConfig?.vadModel?"SILERO_DECODER_CONFIGURED_UNVERIFIED":"ENERGY_ONLY",productionCertified:false}:{state:'OWNER_ONLY',enabled:false,productionCertified:false}}
 sttEvent(state){this.sttState=state;if(!this.closed)this.emit('voice.state',{kind:'LOCAL_FILE_STT',state,productionCertified:false,capture:false,playback:false,accuracyVerified:false})}
 cancelStt(state='CANCELLED',{invalidate=true}={}){
  // A dropped individual HTTP request is already fenced by its job identity and
  // AbortSignal. Only owner-wide cancellation invalidates other future turns.
  if(invalidate){this.sttGeneration++;this.voiceUpload=null}
  if(!this.sttJob||this.sttJob.controller.signal.aborted)return false;
  this.sttJob.controller.abort();this.sttEvent(state);return true
 }
 async recognizeFile(token,id,language,bytes,clientSignal){
  const p=this.auth(token,['owner']);this.active();
  expect(this.sttConfig,409,'local file STT not enabled; start with explicit owner option');
  expect(validId(id),400,'invalid voice request ID');
  expect(!clientSignal?.aborted,409,'voice request cancelled');
  expect(!this.computeBusy(),409,'one local compute job at a time');
  expect(!this.sttIds.has(id)&&this.sttIds.size<4096,409,'duplicate voice request or session limit reached');
  this.sttIds.add(id);
  const job={principal:p.id,controller:new AbortController(),epoch:Number(this.meta('epoch'))};this.sttJob=job;
  const cancel=()=>{if(this.sttJob===job)this.cancelStt('CANCELLED_CLIENT',{invalidate:false})};
  clientSignal?.addEventListener('abort',cancel,{once:true});
  try{
   this.sttEvent('LOCAL_STT_RUNNING');
   const out=await transcribe(this.sttConfig,bytes,language,job.controller.signal,this.sttRunner);
   expect(!job.controller.signal.aborted&&!this.closed&&this.meta('stop')==='0'&&Number(this.meta('epoch'))===job.epoch,409,'voice request cancelled');
   this.auth(token,['owner']);this.sttEvent('TRANSCRIPT_REVIEW_REQUIRED');return out
  }catch(e){if(!this.closed&&!job.controller.signal.aborted)this.sttEvent(e.code===504?'LOCAL_STT_TIMEOUT':'LOCAL_STT_BLOCKED');throw e}
  finally{clientSignal?.removeEventListener('abort',cancel);if(this.sttJob===job)this.sttJob=null}
 }
 clearRouterStage(){if(this.routerExpiry!==null){clearTimeout(this.routerExpiry);this.routerExpiry=null}this.routerStage=null}
 clearRouter(reason='ROUTER_DISCONNECTED'){
  this.clearRouterStage();this.routerJob?.controller.abort();
  if(this.inferenceConfig?.mode==='online-router'){
   this.cancelInference(reason);this.cancelStt(reason);this.cancelTts(reason);this.inferenceConfig=null;this.routerPrincipal=null;this.inferenceEvent(reason)
  }
 }
 async routerModels(token,port,key,clientSignal){
  const p=this.auth(token,['owner']);this.active();
  expect(!this.computeBusy()&&!clientSignal?.aborted,409,'Wait for current work to finish.');
  expect(this.inferenceConfig?.mode!=='online-router',409,'Disconnect the current online router first.');
  const cfg=routerConfig(port,key);this.clearRouterStage();
  const job={principal:p.id,controller:new AbortController(),epoch:this.meta('epoch'),fence:this.audioFence('owner')};this.routerJob=job;
  const cancel=()=>job.controller.abort();clientSignal?.addEventListener('abort',cancel,{once:true});
  try{
   const models=await discoverRouter(cfg,job.controller.signal);
   expect(!this.closed&&!job.controller.signal.aborted&&this.meta('stop')==='0'&&this.meta('epoch')===job.epoch&&this.audioFence('owner')===job.fence,409,'Router discovery cancelled.');
   this.auth(token,['owner']);const id=randomUUID(),expires=this.clock()+120000;
   this.routerStage={id,expires,principal:p.id,fence:job.fence,models,config:cfg};
   this.routerExpiry=setTimeout(()=>{if(this.routerStage?.id===id)this.clearRouterStage()},120000);this.routerExpiry.unref?.();
   return {id,expires,models,state:'CATALOG_RECEIVED_UNVERIFIED',productionCertified:false}
  }finally{clientSignal?.removeEventListener('abort',cancel);if(this.routerJob===job)this.routerJob=null}
 }
 connectRouter(token,id,model,approved){
  const p=this.auth(token,['owner']);this.active();const a=this.routerStage;
  expect(approved===true,403,'Confirm provider forwarding and zero-cost routing first.');
  expect(a&&a.id===id&&a.principal===p.id&&a.expires>this.clock()&&a.fence===this.audioFence('owner')&&a.models.includes(model),409,'Select an exact model from a current router catalog.');
  expect(!this.computeBusy(),409,'Wait for current work to finish.');
  this.inferenceConfig=Object.freeze({...a.config,model});this.routerPrincipal=p.id;this.clearRouterStage();this.cancelStt('ROUTE_CHANGED');this.inferenceEvent('ROUTER_CONFIGURED_UNVERIFIED');
  return this.inferenceStatus('owner')
 }
 disconnectRouter(token){this.auth(token,['owner']);this.clearRouter();return this.inferenceStatus('owner')}
 inferenceStatus(role){return role==='owner'?{state:this.inferenceState,enabled:!!this.inferenceConfig,modelAlias:this.inferenceConfig?.model??null,mode:this.inferenceConfig?.mode??(this.inferenceConfig?'local-offline':'disabled'),productionCertified:false,modelIdentityVerified:false}:{state:'OWNER_ONLY',enabled:false,productionCertified:false}}
 inferenceEvent(state){this.inferenceState=state;if(!this.closed)this.emit('route.changed',{state,kind:'LOCAL_TEXT_STAGING',routeMode:this.inferenceConfig?.mode??'local-or-disabled',modelIdentityVerified:false,productionCertified:false})}
 cancelInference(state='CANCELLED'){
  if(!this.inferenceJob||this.inferenceJob.controller.signal.aborted)return false;
  this.inferenceJob.controller.abort();this.inferenceEvent(state);return true
 }
 async ask(token,id,text,clientSignal,audioFence){
  const p=this.auth(token,['owner']);this.active();
  expect(this.inferenceConfig,409,'local text inference not enabled; start with explicit owner option');
  expect(audioFence===undefined||audioFence===this.audioFence(p.role),409,'voice turn cancelled; audio fence changed');
  expect(validId(id),400,'invalid inference request ID');text=validatePrompt(text);
  expect(!clientSignal?.aborted,409,'local inference cancelled');
  expect(!this.computeBusy(),409,'one local compute job at a time');
  expect(!this.inferenceIds.has(id),409,'duplicate inference request; use a new ID for explicit retry');
  expect(this.inferenceIds.size<4096,409,'local inference session limit reached; restart for new session');
  this.inferenceIds.add(id);
  const job={principal:p.id,controller:new AbortController(),epoch:Number(this.meta('epoch')),audioFence};
  this.inferenceJob=job;
  const cancel=()=>{if(this.inferenceJob===job)this.cancelInference('CANCELLED_CLIENT')};
  clientSignal?.addEventListener('abort',cancel,{once:true});
  try{
   this.inferenceEvent('LOCAL_INFERENCE_RUNNING');
   const config=this.inferenceConfig;const out=await (config.mode==='online-router'?routerInfer(config,text,job.controller.signal):infer(config,text,job.controller.signal));
   expect(!job.controller.signal.aborted&&!this.closed&&this.meta('stop')==='0'&&Number(this.meta('epoch'))===job.epoch,409,'local inference cancelled');
   this.auth(token,['owner']);expect(job.audioFence===undefined||job.audioFence===this.audioFence('owner'),409,'voice turn cancelled; audio fence changed');this.inferenceEvent('LOCAL_TEXT_RECEIVED_UNVERIFIED');return {state:'LOCAL_TEXT_RECEIVED_UNVERIFIED',...out}
  }catch(e){
   if(!this.closed&&!job.controller.signal.aborted)this.inferenceEvent(e.code===504?'LOCAL_INFERENCE_TIMEOUT':'LOCAL_INFERENCE_BLOCKED');
   throw e
  }finally{clientSignal?.removeEventListener('abort',cancel);if(this.inferenceJob===job)this.inferenceJob=null}
 }
 exportWorkspace(token){
  this.auth(token,['owner']);
  const rows=this.db.prepare("SELECT type,body FROM objects WHERE type IN ('note','goal','artifact') ORDER BY type,id LIMIT 101").all();
  return recoveryDocument(rows.map(r=>({type:r.type,text:decode(r.body).text})),this.clock())
 }
 object(type,id){const r=this.db.prepare('SELECT * FROM objects WHERE type=? AND id=?').get(type,id);return r?{type,id,version:r.version,body:decode(r.body)}:null}
 objects(token){let p=this.auth(token,['owner','viewer']);return this.db.prepare('SELECT * FROM objects ORDER BY type,id').all().filter(x=>p.role==='owner'||['workflow','task','device','candidate'].includes(x.type)).map(r=>({type:r.type,id:r.id,version:r.version,body:p.role==='viewer'?{state:decode(r.body).state}:decode(r.body)}))}
 put(type,id,body,expectedVersion){
  expect(types.includes(type)&&validId(id)&&body&&typeof body==='object'&&!Array.isArray(body),400,'invalid object');
  expect(!this.db.prepare('SELECT id FROM tombstones WHERE type=? AND id=?').get(type,id),409,'deleted object ID cannot be reused');const old=this.object(type,id),v=old?.version??0;expect(expectedVersion===v,409,'stale object version');
  const raw=JSON.stringify(body);expect(raw.length<=10000,400,'oversized object');this.db.prepare('INSERT INTO objects VALUES(?,?,?,?) ON CONFLICT(type,id) DO UPDATE SET version=excluded.version,body=excluded.body').run(type,id,v+1,raw);
  this.emit(typeEvent[type],{objectId:id,objectType:type,version:v+1,state:body.state??'VIRTUAL_SAVED',summary:body.title??type},{visibility:['workflow','task','device','candidate'].includes(type)?'paired':'owner'});
  return {id,type,version:v+1,state:body.state??'VIRTUAL_SAVED'};
 }
 effectTask(effectId,state){for(const r of this.db.prepare("SELECT id,version,body FROM objects WHERE type='task'").all()){const body=decode(r.body);if(body.effectId===effectId)this.put('task',r.id,{...body,state},r.version)}}
 automationSetting(){const r=this.db.prepare("SELECT v,version FROM settings WHERE k='automation.global_pause'").get();return {paused:r?decode(r.v):false,version:r?.version??0}}
 automationActive(){this.active();expect(!this.automationSetting().paused,409,'automation paused')}
 linkedTask(effectId){return this.db.prepare("SELECT id,version,body FROM objects WHERE type='task'").all().map(r=>({...r,body:decode(r.body)})).find(r=>r.body.effectId===effectId)}
 command(token,id,op,args={}){
  this.auth(token,['owner','agent']);
  expect(validId(id),400,'invalid command ID');
  expect(args&&typeof args==='object'&&!Array.isArray(args)&&typeof op==='string',400,'invalid command request');
  if(['propose','approve','dispatch','reconcile'].includes(op))expect(validId(args.effectId),400,'invalid effect ID');
  if(['deleteNote','cancelSchedule','cancelReminder'].includes(op))expect(validId(args.objectId),400,'invalid object ID');
  if(op==='localCommand'&&parseLocal(args.text).action!=='remind'){
   // Pure reads are not replay-cached: deletion must not resurrect a stale cached note response.
   const p=this.auth(token,['owner']);this.active();
   expect(!this.db.prepare('SELECT id FROM commands WHERE id=?').get(id),409,'command ID already used by a durable mutation');
   return this.apply(p,op,args)
  }
  if(op==='dispatch')return this.dispatchIndependent(token,id,args);
  const result=super.command(token,id,op,args);if(['take','release','privacy','stop'].includes(op))this.cancelFrame();if(op==='stop'&&this.meta('stop')==='1'){this.deviceHub.clear();this.cancelInference('CANCELLED_STOP');this.cancelStt('CANCELLED_STOP');this.cancelTts('CANCELLED_STOP');this.cancelMcp('CANCELLED_STOP');this.clearRouter('CANCELLED_STOP')}if(op==='privacy'&&this.browser.privacy)this.cancelMcp('CANCELLED_PRIVACY');if(op==='voiceMute'){this.clearRouterStage();this.routerJob?.controller.abort();this.cancelStt('CANCELLED_MUTED');this.cancelTts('CANCELLED_MUTED');if(this.inferenceJob?.audioFence!==undefined)this.cancelInference('CANCELLED_MUTED')}return result
 }
 apply(p,op,a){
  const owner=()=>expect(p.role==='owner',403,'owner required');
  if(op==='voiceFixture'){
   owner();this.active();expect(typeof a.scenario==='string'&&typeof a.language==='string',400,'fixture scenario and language required');const fixtureRunId=randomUUID();const result=voiceScenario(a.scenario,a.language,e=>this.emit('voice.state',{...e,fixtureRunId,scenario:a.scenario,language:a.language}));
   this.setMeta('voiceFixtureState',result.state);return {...result,fixtureRunId,scenario:a.scenario,language:a.language}
  }
  if(op==='voiceMute'){
   owner();this.setMeta('voiceFixtureState','MUTED');this.emit('voice.state',{state:'MUTED',reason:'owner muted fixture',fixture:true,capture:false,playback:false,realSTT:false,realTTS:false});return {state:'MUTED'}
  }
  if(op==='stop'){
   const result=super.apply(p,op,a);this.setMeta('voiceFixtureState','MUTED');this.emit('voice.state',{state:'MUTED',reason:'global Stop',fixture:true,capture:false,playback:false,realSTT:false,realTTS:false});return result
  }
  if(op==='reconcile'){
   owner();const e=this.readEffect(a.effectId);expect(['UNKNOWN','DISPATCHED'].includes(e.state),409,'not ambiguous');
   const r=this.provider.prepare('SELECT * FROM receipts WHERE id=?').get(e.id);
   if(!r||r.hash!==e.hash){
    if(e.state==='DISPATCHED'){
     this.db.prepare("UPDATE effects SET state='UNKNOWN' WHERE id=?").run(e.id);
     this.emit('effect.changed',{effectId:e.id,state:'UNKNOWN',reason:'no matching authoritative fixture receipt; no retry'});
     this.effectTask(e.id,'UNKNOWN');return {state:'UNKNOWN'};
    }
    expect(false,409,'no matching authoritative fixture receipt; no retry');
   }
   const receipt=decode(r.receipt);
   this.db.prepare("UPDATE effects SET state='VERIFIED',receipt=? WHERE id=?").run(r.receipt,e.id);
   this.emit('effect.receipt',{effectId:e.id,state:'VERIFIED',receipt});this.effectTask(e.id,'VIRTUAL_VERIFIED');return {state:'VERIFIED',receipt}
  }
  if(op==='workspaceImport'){
   owner();this.active();expect(Object.keys(a).length===1&&Object.hasOwn(a,'snapshot'),400,'recovery snapshot required');
   const records=validateRecovery(a.snapshot);expect(records.length>0,400,'nothing to restore');
   const ids=[];for(const r of records){
    const id='restored-'+randomUUID();this.put(r.type,id,{title:r.type==='note'?'Recovered local note':r.type==='goal'?'Recovered local goal':'Recovered local artifact',text:r.text,state:'LOCAL_RECOVERED'},0);ids.push(id)
   }
   return {state:'LOCAL_RECOVERY_IMPORTED',count:ids.length,ids}
  }
  if(op==='localCommand'){
   owner();this.active();const p=parseLocal(a.text);
   if(p.action==='calc')return {state:'LOCAL_RESULT',answer:String(calculate(p.expression)),model:false};
   if(p.action==='help')return {state:'LOCAL_RESULT',answer:'/calc arithmetic • /find note text • /remind minutes text • /reminders • /status • /ask text (optional owner-configured local inference)',model:false};
   if(p.action==='status')return {state:'LOCAL_RESULT',answer:'Local workspace ready. External models and connectors blocked; optional local text route '+this.inferenceState+'. Automations '+(this.automationSetting().paused?'paused':'enabled when configured')+'.',model:false};
   if(p.action==='find'){
    const q=p.query.normalize('NFKC').toLocaleLowerCase();
    const matches=this.db.prepare("SELECT body FROM objects WHERE type='note' ORDER BY id").all().map(x=>decode(x.body).text).filter(x=>typeof x==='string'&&x.normalize('NFKC').toLocaleLowerCase().includes(q)).slice(0,10);
    return {state:'LOCAL_RESULT',answer:matches.length?matches.map(x=>x.slice(0,300)).join('\n'):'No matching local notes.',matches:matches.length,model:false}
   }
   if(p.action==='reminders'){
    const records=this.db.prepare("SELECT body FROM objects WHERE type='reminder' ORDER BY id").all().map(x=>decode(x.body)).slice(0,20);
    return {state:'LOCAL_RESULT',answer:records.length?records.map(x=>x.state+' · '+x.text+' · '+new Date(x.nextAt).toISOString()).join('\n'):'No local reminders.',model:false}
   }
   if(p.action==='remind'){
    this.automationActive();expect(validId(a.objectId),400,'invalid reminder ID');
    const n=this.db.prepare("SELECT COUNT(*) AS n FROM objects WHERE type='reminder' AND json_extract(body,'$.state')='LOCAL_SCHEDULED'").get().n;
    expect(n<100,409,'100 active-reminder limit');
    const nextAt=this.clock()+p.minutes*60000;
    const r=this.put('reminder',a.objectId,{title:'Local reminder',text:p.text,nextAt,state:'LOCAL_SCHEDULED'},0);
    return {...r,answer:'Local reminder scheduled for '+new Date(nextAt).toISOString()+'. Requires AYAT running; overdue reminders appear after resume.',model:false}
   }
  }
  if(op==='cancelReminder'){
   owner();const r=this.object('reminder',a.objectId);expect(r&&r.version===a.expectedVersion&&r.body.state==='LOCAL_SCHEDULED',409,'reminder missing, stale or not scheduled');
   return this.put('reminder',r.id,{...r.body,state:'LOCAL_CANCELLED'},r.version)
  }
  if(op==='chat'){
   owner();this.active();expect(str(a.text)&&validId(a.objectId),400,'invalid chat');
   const text=a.text.trim(),low=text.toLowerCase();
   const answer=low.includes('weather')||low.includes('news')?'Virtual mode: no current external source is connected. Open Radar for the labelled sample feed.':low.includes('email')||low.includes('whatsapp')?'Virtual mode: open Control or create a workflow proposal. No message will be sent externally.':low.includes('remember')?'Use Nexus to save a local fixture note. No real model recall is running.':'Assalamu Alaikum, Tarik. This is a deterministic virtual response. I can help exercise the task, memory, automation and control interfaces without real providers.';
   const r=this.put('chat',a.objectId,{title:'Virtual conversation',input:text,answer,state:'FIXTURE_REPLY'},0);return {...r,answer}
  }
  if(op==='saveNote'||op==='saveGoal'||op==='makeArtifact'){
   owner();this.active();expect(validId(a.objectId)&&str(a.text,4000),400,'invalid content');
   const type=op==='saveNote'?'note':op==='saveGoal'?'goal':'artifact';
   return this.put(type,a.objectId,{title:type==='note'?'Private fixture note':type==='goal'?'Learning goal':'Local virtual artifact',text:a.text,state:'VIRTUAL_SAVED'},a.expectedVersion??0)
  }
  if(op==='deleteNote'){
   owner();this.active();let r=this.object('note',a.objectId);expect(r&&r.version===a.expectedVersion,409,'note missing or stale');
   this.db.prepare('INSERT INTO tombstones VALUES(?,?,?)').run('note',r.id,r.version+1);this.db.prepare('DELETE FROM objects WHERE type=? AND id=?').run('note',r.id);this.emit('memory.changed',{objectId:r.id,state:'DELETED',version:r.version+1});return {state:'DELETED'}
  }
  if(op==='connector'){
   owner();this.active();expect(['gmail','whatsapp','instagram','calendar','github','mcp'].includes(a.name),400,'unsupported connector');
   const o=this.object('connector',a.name);
   expect(['simulate-connect','disconnect'].includes(a.action),400,'bad connector action');
   return this.put('connector',a.name,{title:a.name,state:a.action==='disconnect'?'DISCONNECTED':'VIRTUAL_PAIRED',realState:'NOT_CONNECTED'},o?.version??0)
  }
  if(op==='device'){
   owner();this.active();expect(['phone','tv','watch','camera','microphone'].includes(a.name),400,'unsupported device');
   const o=this.object('device',a.name);expect(['simulate-pair','disconnect'].includes(a.action),400,'bad device action');
   return this.put('device',a.name,{title:a.name,state:a.action==='disconnect'?'UNPAIRED':'VIRTUAL_PAIRED',realState:'NO_DEVICE_ACCESS'},o?.version??0)
  }
  if(op==='scheduleWorkflow'){
   owner();this.automationActive();const w=workflows.find(x=>x.id===a.workflowId);
   expect(w&&validId(a.objectId)&&Number.isSafeInteger(a.nextAt)&&a.nextAt>=this.clock()&&a.nextAt<=this.clock()+86400000&&Number.isSafeInteger(a.intervalMs??0)&&(a.intervalMs===0||a.intervalMs===undefined||a.intervalMs>=1000&&a.intervalMs<=86400000),400,'invalid virtual schedule');
   expect(this.object('workflow',w.id)?.body.enabled,409,'workflow disabled');
   return this.put('schedule',a.objectId,{title:w.name,workflowId:w.id,nextAt:a.nextAt,intervalMs:a.intervalMs??0,state:'VIRTUAL_SCHEDULED'},a.expectedVersion??0)
  }
  if(op==='cancelSchedule'){
   owner();const r=this.object('schedule',a.objectId);expect(r&&r.version===a.expectedVersion,409,'stale schedule');
   return this.put('schedule',r.id,{...r.body,state:'CANCELLED'},r.version)
  }
  if(op==='workflowToggle'){
   owner();this.active();const w=workflows.find(x=>x.id===a.workflowId);expect(w&&typeof a.enabled==='boolean',400,'invalid workflow');const o=this.object('workflow',w.id);
   const result=this.put('workflow',w.id,{title:w.name,state:a.enabled?'VIRTUAL_ENABLED':'DISABLED',enabled:a.enabled},a.expectedVersion??(o?.version??0));
   if(!a.enabled){
    for(const t of this.db.prepare("SELECT id,version,body FROM objects WHERE type='task'").all()){
     const b=decode(t.body);if(b.workflow!==w.id||!b.effectId)continue;
     const e=this.readEffect(b.effectId);if(!['PROPOSED','APPROVED'].includes(e.state))continue;
     this.db.prepare("UPDATE effects SET state='CANCELLED',approval=NULL WHERE id=?").run(e.id);
     this.emit('effect.changed',{effectId:e.id,state:'CANCELLED',reason:'linked workflow disabled'});
     this.effectTask(e.id,'CANCELLED');
    }
   }
   return result
  }
  if(op==='workflowRun'){
   owner();this.automationActive();const w=workflows.find(x=>x.id===a.workflowId);expect(w&&validId(a.taskId),400,'invalid workflow');
   expect(this.object('workflow',w.id)?.body.enabled,409,'workflow disabled');
   // Precondition check before any durable state; every write becomes explicit proposal.
   let state='VIRTUAL_COMPLETED',effectId=null,detail='Local fixture only';
   if(w.effect==='EXTERNAL_WRITE'){
    effectId='effect-'+a.taskId;expect(validId(effectId),400,'external fixture task ID too long');
    const r=super.apply(p,'propose',{effectId,capability:'fixture.mail',target:'test@example.invalid',body:'Virtual '+w.name,cost:0});
    state='AWAITING_APPROVAL';detail='Fixture proposal '+r.hash.slice(0,12)
   }else if(w.effect==='PROTECTED_CHANGE'){state='STAGED_ONLY';detail='Production update is not allowed'}
   else if(w.effect==='STOP'){state='NEEDS_EXPLICIT_STOP';detail='Use owner Stop control'}
   else if(w.gate==='M07'){state='SOURCE_UNAVAILABLE';detail='No real local feed queried'}
   const r=this.put('task',a.taskId,{title:w.name,workflow:w.id,state,effectId,detail},0);return r
  }
  if(op==='doctor'){
   owner();this.active();expect(validId(a.objectId),400,'invalid incident');
   return this.put('candidate',a.objectId,{title:'Virtual diagnostic candidate',state:'STAGED_ONLY',detail:'No production code changed; Windows and upstream policy acceptance required'},0)
  }
  if(op==='approve'){
   const result=super.apply(p,op,a);this.effectTask(a.effectId,'APPROVED');return result
  }
  if(['take','release','privacy'].includes(op)){
   const result=super.apply(p,op,a);this.setMeta('browserPrivacy',this.browser.privacy?'1':'0');return result
  }
  return super.apply(p,op,a)
 }
 tick(){
  if(this.meta('stop')!=='0'||this.automationSetting().paused)return [];
  return this.tx(()=>{
   const result=[],now=this.clock();
   // Real local reminders transactionally transition exactly once. No external delivery.
   const due=this.db.prepare("SELECT id,version,body FROM objects WHERE type='reminder' AND json_extract(body,'$.state')='LOCAL_SCHEDULED' AND json_extract(body,'$.nextAt')<=? ORDER BY json_extract(body,'$.nextAt'),id LIMIT 20").all(now);
   for(const r of due){const b=decode(r.body);this.put('reminder',r.id,{...b,state:'LOCAL_DUE',firedAt:now},r.version)}

   const pending=this.db.prepare("SELECT id,version,body FROM objects WHERE type='schedule' ORDER BY id").all().map(r=>({...r,body:decode(r.body)})).filter(r=>r.body.state==='VIRTUAL_SCHEDULED'&&r.body.nextAt<=now).slice(0,20);
   for(const r of pending){
    const b=r.body,w=this.object('workflow',b.workflowId);
    if(!w?.body.enabled){this.put('schedule',r.id,{...b,state:'BLOCKED_DISABLED_WORKFLOW'},r.version);continue}
    const taskId='scheduled-'+digest({id:r.id,due:b.nextAt}).slice(0,32);
    if(!this.object('task',taskId))result.push(this.apply({role:'owner',id:'virtual-scheduler'},'workflowRun',{workflowId:b.workflowId,taskId}));
    const next=b.intervalMs?b.nextAt+(Math.floor((now-b.nextAt)/b.intervalMs)+1)*b.intervalMs:null;
    this.put('schedule',r.id,{...b,state:next===null?'VIRTUAL_COMPLETED':'VIRTUAL_SCHEDULED',nextAt:next,lastTaskId:taskId},r.version)
   }
   return result
  })
 }
 dispatchIndependent(token,id,a){
  const p=this.auth(token,['owner','agent']);expect(validId(id)&&validId(a.effectId),400,'invalid dispatch');
  expect(a.failpoint===undefined||['afterPrepare','afterProvider'].includes(a.failpoint),400,'invalid fault');
  const h=digest({op:'dispatch',args:a}),prev=this.db.prepare('SELECT * FROM commands WHERE id=?').get(id);
  if(prev){expect(prev.principal===p.id&&prev.hash===h,409,'command conflict');return decode(prev.result)}
  const e=this.tx(()=>{this.active();const x=this.readEffect(a.effectId);
   const task=this.linkedTask(x.id);if(task){this.automationActive();expect(this.object('workflow',task.body.workflow)?.body.enabled,409,'linked workflow disabled')}
   expect(x.state==='APPROVED'&&x.approval?.hash===x.hash&&x.approval.expires>=this.clock()&&x.epoch===Number(this.meta('epoch')),409,'not dispatchable');
   this.db.prepare("UPDATE effects SET state='DISPATCHED' WHERE id=?").run(x.id);
   this.emit('effect.changed',{effectId:x.id,state:'DISPATCHED'});this.effectTask(x.id,'VIRTUAL_DISPATCHED');return x});
  if(a.failpoint==='afterPrepare')throw Object.assign(Error('Injected crash after durable dispatch intent'),{code:503});
  // Separate DB transaction representing disconnected fake provider commit.
  const receipt={fixture:true,providerRef:'virtual:'+e.id,confirmedAt:this.clock()};
  this.provider.prepare('INSERT INTO receipts VALUES(?,?,?)').run(e.id,e.hash,JSON.stringify(receipt));
  if(a.failpoint==='afterProvider')throw Object.assign(Error('Injected crash after independent fixture provider commit'),{code:503});
  return this.tx(()=>{
   this.db.prepare("UPDATE effects SET state='VERIFIED',receipt=? WHERE id=?").run(JSON.stringify(receipt),e.id);
   this.emit('effect.receipt',{effectId:e.id,state:'VERIFIED',receipt});this.effectTask(e.id,'VIRTUAL_VERIFIED');
   const result={state:'VERIFIED',receipt};this.db.prepare('INSERT INTO commands VALUES(?,?,?,?)').run(id,p.id,h,JSON.stringify(result));return result;
  })
 }
 pairDevice(token,a){const p=this.auth(token,['owner']);this.active();return this.deviceHub.pair(p.id,a)}
 revokeDevice(token,a){const p=this.auth(token,['owner']);return this.deviceHub.revoke(p.id,a)}
 deviceStatus(a){this.active();return this.deviceHub.status(a)}
 deviceView(p){return p.role==='owner'?this.deviceHub.view(p.id):hiddenDeviceHub()}
 audioFence(role){return this.meta('epoch')+':'+(role==='owner'?this.sttGeneration:0)}
 overviewIfChanged(token,stream,cursor){
  const principal=this.auth(token,['owner','viewer']),current=this.streamId(principal);
  const n=this.db.prepare("SELECT COUNT(*) AS n FROM events WHERE (?='owner' OR visibility='paired')").get(principal.role).n;
  if(stream===current&&cursor===n)return {unchanged:true,stream:current,highWater:n,fixture:true,stopped:this.meta('stop')!=='0',audioFence:this.audioFence(principal.role),compute:this.computeState(principal.role),deviceHub:this.deviceView(principal),liveBrowser:this.browserStatus(principal)};
  return this.overview(token)
 }
 overview(token){const snap=this.snapshot(token),automation=this.automationSetting(),role=this.auth(token,['owner','viewer']).role;
  const effects=role==='owner'?this.db.prepare('SELECT id,args,hash,state,approval,receipt FROM effects ORDER BY id').all().map(e=>({id:e.id,args:decode(e.args),hash:e.hash,state:e.state,expiresAt:e.approval?decode(e.approval).expires:null,receipt:e.receipt?decode(e.receipt):null})):[];const appearance={theme:'dark',themeVersion:0,reducedMotion:false,motionVersion:0};
  if(role==='owner')for(const r of this.db.prepare("SELECT k,v,version FROM settings WHERE k IN ('appearance.theme','appearance.reduced_motion')").all()){
   if(r.k==='appearance.theme'){appearance.theme=decode(r.v);appearance.themeVersion=r.version}else{appearance.reducedMotion=decode(r.v);appearance.motionVersion=r.version}
  }
  return {...snap,appearance,audioFence:this.audioFence(role),compute:this.computeState(role),deviceHub:this.deviceView(this.auth(token,['owner','viewer'])),liveBrowser:this.browserStatus(this.auth(token,['owner','viewer'])),localMcp:this.mcpStatus(role),inference:this.inferenceStatus(role),fileSpeech:this.sttStatus(role),femaleSpeech:this.ttsStatus(role),stopped:this.meta('stop')!=='0',voice:{state:this.meta('voiceFixtureState'),capture:false,playback:false,realSTT:false,realTTS:false,fixture:true},effects,automationPaused:automation.paused,automationVersion:automation.version,objects:this.objects(token),workflowCatalog:workflows.map(w=>({id:w.id,name:w.name,gate:w.gate,effect:w.effect})),role:this.auth(token,['owner','viewer']).role,mode:'VIRTUAL_ONLY'}}
}
