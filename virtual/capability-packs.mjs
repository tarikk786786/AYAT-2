// Single-authority capability pack registry & permission broker metadata (Rev31).
// All external/legacy donor packs fail closed and never install offline LLMs or Ollama.
export const CAPABILITY_PACKS=Object.freeze([
 Object.freeze({id:'core',label:'Core Controller, Journal & Event Bus',enabledByDefault:true,permission:'owner',offlineLlm:false,state:'ACTIVE_LOCAL_STAGING'}),
 Object.freeze({id:'voice_speech',label:'Indian Female Voice Policy (hi-IN/ur-IN/hinglish/en-IN)',enabledByDefault:false,permission:'owner+voice-consent',offlineLlm:false,state:'OPT_IN_HARDWARE_REQUIRED'}),
 Object.freeze({id:'router_omniroute',label:'Loopback OmniRoute Authorized Free-First Router',enabledByDefault:false,permission:'owner+router-consent',offlineLlm:false,state:'OPT_IN_UNVERIFIED'}),
 Object.freeze({id:'devices_v1',label:'Local Device Status Protocol (ayat.device.v1 Ed25519)',enabledByDefault:true,permission:'owner+device-consent',offlineLlm:false,state:'READY_LOOPBACK_ONLY'}),
 Object.freeze({id:'recovery_crypto',label:'Encrypted Recovery & Legacy Migration (AYAT_ENCRYPTED_RECOVERY_1)',enabledByDefault:true,permission:'owner',offlineLlm:false,state:'READY'}),
 Object.freeze({id:'python_worker_v1',label:'Isolated HMAC-Authenticated Python 3.12 Worker (ayat.worker.v1)',enabledByDefault:false,permission:'owner+worker-consent',offlineLlm:false,state:'OPT_IN_PACK'}),
 Object.freeze({id:'accounts_oauth',label:'OAuth / Gmail / Calendar / Outlook (Donor Schema)',enabledByDefault:false,permission:'owner+oauth-grant',offlineLlm:false,state:'NEEDS_AUTH'}),
 Object.freeze({id:'messaging',label:'WhatsApp Business / Telegram Bot (Donor Schema)',enabledByDefault:false,permission:'owner+explicit-approval',offlineLlm:false,state:'NEEDS_AUTH'}),
 Object.freeze({id:'mcp_local',label:'Trusted Local MCP Discovery & Read-Only Staged Call',enabledByDefault:false,permission:'owner+one-time-approval',offlineLlm:false,state:'DISABLED_BY_DEFAULT'}),
 Object.freeze({id:'media_live_tv',label:'Public IPTV-org / Free-TV URL Validator Pack',enabledByDefault:false,permission:'owner',offlineLlm:false,state:'OPT_IN_PACK'}),
 Object.freeze({id:'system_governor',label:'Resource Governor & Diagnostics Pack',enabledByDefault:false,permission:'owner',offlineLlm:false,state:'OPT_IN_PACK'}),
 Object.freeze({id:'companion_life',label:'Contextual Quiet-Hours / Life Policy Pack',enabledByDefault:false,permission:'owner',offlineLlm:false,state:'OPT_IN_PACK'}),
 Object.freeze({id:'calling_webrtc',label:'WebRTC / LiveKit Calling Pack (Donor Inventory)',enabledByDefault:false,permission:'owner+host-verification',offlineLlm:false,state:'BLOCKED_NEEDS_HOST_AND_SERVICE'}),
 Object.freeze({id:'desktop_automation',label:'Desktop & Knowledge FTS5 Pack (Donor Inventory)',enabledByDefault:false,permission:'owner+explicit-approval',offlineLlm:false,state:'DISABLED_BY_DEFAULT'}),
]);

export function capabilitySummary({emergencyStopped=false}={}){
 return {
  schema:'ayat.capabilities.rev31',
  singleController:true,
  legacyMainRunning:false,
  offlineLlmInstalled:false,
  ollamaRequired:false,
  emergencyStopped:Boolean(emergencyStopped),
  productionAuthorized:false,
  productionCertified:0,
  productionCases:107,
  packs:CAPABILITY_PACKS.map(p=>({...p,effectiveState:emergencyStopped&&p.id!=='core'?'FENCED_EMERGENCY_STOP':p.state}))
 };
}
