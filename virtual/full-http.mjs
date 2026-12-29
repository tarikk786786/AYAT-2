import {createServer} from 'node:http';
import {readFileSync} from 'node:fs';
import {MAX_WAV_BYTES} from './local-voice.mjs';
import {capabilitySummary} from './capability-packs.mjs';
import {expect} from './reference.mjs';
const utf8=new TextDecoder('utf-8',{fatal:true});
const assets={'/':'app.html','/app.css':'app.css','/app.mjs':'app.mjs','/projection.mjs':'projection.mjs','/mic-capture.mjs':'mic-capture.mjs','/capture-worklet.mjs':'capture-worklet.mjs','/voice-conversation.mjs':'voice-conversation.mjs','/recovery-crypto.mjs':'recovery-crypto.mjs'};
const json=(res,status,body)=>{if(res.destroyed||res.writableEnded)return;if(res.req&&!res.req.complete)res.setHeader('Connection','close');res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(JSON.stringify(body))};
// Each body reader has an absolute deadline, independent of data trickle or socket timeout.
async function readBody(req,res,limit,timeoutMs){
 const chunks=[];let size=0;
 const timer=setTimeout(()=>{json(res,408,{error:'request body deadline exceeded'});req.destroy()},timeoutMs);
 try{
  for await(const chunk of req.iterator({destroyOnReturn:false})){
   size+=chunk.length;expect(size<=limit,413,'payload too large');chunks.push(chunk)
  }
  expect(req.complete&&!req.aborted&&!res.destroyed&&!res.writableEnded,409,'request cancelled');
  return Buffer.concat(chunks,size)
 }finally{clearTimeout(timer)}
}
export function virtualServer(engine,{bootstrap=null,jsonReaderLimit=8,bodyTimeoutMs=10000}={}){
 expect(Number.isInteger(jsonReaderLimit)&&jsonReaderLimit>=1&&jsonReaderLimit<=16&&Number.isInteger(bodyTimeoutMs)&&bodyTimeoutMs>=100&&bodyTimeoutMs<=10000,400,'invalid ingress limits');
 let pendingVoiceReaders=0,pendingJsonReaders=0,pendingPublicReaders=0,pendingDeviceReaders=0;
 const server=createServer({requestTimeout:15000,headersTimeout:10000,connectionsCheckingInterval:1000,maxHeaderSize:8192,keepAliveTimeout:2000},async(req,res)=>{
  try{
   const host=req.headers.host??'',token=req.headers.authorization?.match(/^Bearer ([a-f0-9]{64})$/)?.[1];
   if(host!=='127.0.0.1:'+req.socket.localPort)return json(res,403,{error:'exact loopback host required'});
   if(typeof req.url!=='string'||!req.url.startsWith('/')||req.url.startsWith('//')||req.url.includes('\\'))return json(res,400,{error:'origin-form request target required'});
   const url=new URL(req.url,'http://'+host);
   if(req.headers.origin&&req.headers.origin!=='http://'+host)return json(res,403,{error:'origin denied'});
   if(req.method==='GET'&&assets[url.pathname]){
    const file=assets[url.pathname],type=file.endsWith('.html')?'text/html':file.endsWith('.css')?'text/css':'text/javascript';
    res.writeHead(200,{'Content-Type':type+'; charset=utf-8','Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; media-src blob:; img-src blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",'X-Content-Type-Options':'nosniff'});return res.end(readFileSync(new URL(file,import.meta.url)))
   }
   if(req.method==='GET'&&url.pathname==='/api/overview'){
    const stream=url.searchParams.get('stream'),cursor=url.searchParams.get('cursor');
    if(stream!==null||cursor!==null){
     if(!stream||!/^\d+$/.test(cursor??'')||!Number.isSafeInteger(Number(cursor)))return json(res,400,{error:'valid stream and cursor required'});
     return json(res,200,{...engine.overviewIfChanged(token,stream,Number(cursor)),applicationMode:!!bootstrap})
    }
    return json(res,200,{...engine.overview(token),applicationMode:!!bootstrap})
   }
   if(req.method==='GET'&&url.pathname==='/api/workspace/export')return json(res,200,engine.exportWorkspace(token));
   if(req.method==='GET'&&url.pathname==='/api/capabilities'){
    engine.auth(token,['owner','viewer']);
    return json(res,200,capabilitySummary({emergencyStopped:engine.meta('stop')==='1'}));
   }
   if(req.method==='GET'&&url.pathname==='/api/voice/sample'){
    engine.auth(token,['owner']);engine.active();
    const wav=readFileSync(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));
    res.writeHead(200,{'Content-Type':'audio/wav','Content-Length':wav.length,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});return res.end(wav)
   }
   if(req.method==='GET'&&url.pathname==='/api/events'){
    const cursor=url.searchParams.get('cursor');if(cursor===null||!/^\d+$/.test(cursor))return json(res,400,{error:'cursor required'});
    return json(res,200,engine.changes(token,url.searchParams.get('stream'),Number(cursor)));
   }
   // No body, no admission slot: Stop remains available when JSON readers are occupied.
   if(req.method==='POST'&&url.pathname==='/api/control/stop'){
    engine.auth(token,['owner']);
    if(req.headers['transfer-encoding']||Number(req.headers['content-length']??0)!==0)return json(res,400,{error:'empty emergency stop body required'});
    const id=req.headers['x-ayat-request-id'];
    if(typeof id!=='string'||!/^[A-Za-z0-9_-]{1,100}$/.test(id))return json(res,400,{error:'valid request ID required'});
    const result=engine.command(token,id,'stop');
    if(engine.meta('stop')!=='1')return json(res,409,{error:'stale stop request ID; use a new ID'});
    return json(res,200,result)
   }
   if(req.method==='POST'&&url.pathname==='/api/voice/transcribe'){
    engine.auth(token,['owner']);engine.active();
    if(req.headers['x-ayat-audio-fence']!==undefined&&req.headers['x-ayat-audio-fence']!==engine.audioFence('owner'))return json(res,409,{error:'voice turn cancelled; audio fence changed'});
    if(!engine.sttConfig)return json(res,409,{error:'local file STT disabled'});
    if(req.headers['x-ayat-voice-consent']!=='file-stt')return json(res,403,{error:'explicit local file transcription consent required'});
    if(String(req.headers['content-type']).toLowerCase()!=='audio/wav')return json(res,415,{error:'audio/wav required'});
    const id=req.headers['x-ayat-request-id'],language=req.headers['x-ayat-language'];
    if(typeof id!=='string'||!/^[A-Za-z0-9_-]{1,100}$/.test(id)||!['hi-IN','ur-IN','hinglish','en-IN'].includes(language))return json(res,400,{error:'valid request ID and speech locale required'});
    if(Number(req.headers['content-length']??0)>MAX_WAV_BYTES)return json(res,413,{error:'WAV upload too large'});
    if(pendingVoiceReaders>=4)return json(res,429,{error:'too many pending voice readers'});
    const slot=engine.reserveVoiceUpload(token,id);pendingVoiceReaders++;
    const disconnect=new AbortController(),abort=()=>disconnect.abort();
    res.once('close',abort);
    let timeout=setTimeout(()=>{disconnect.abort();req.destroy()},10000);
    try{
     let size=0;const chunks=[];
     for await(const chunk of req){size+=chunk.length;if(size>MAX_WAV_BYTES)return json(res,413,{error:'WAV upload too large'});chunks.push(chunk)}
     clearTimeout(timeout);timeout=null;
     if(disconnect.signal.aborted||engine.voiceUpload!==slot||slot.generation!==engine.sttGeneration||slot.epoch!==engine.meta('epoch'))return json(res,409,{error:'voice upload cancelled'});
     if(!size)return json(res,400,{error:'WAV required'});
     engine.releaseVoiceUpload(slot);
     return json(res,200,await engine.recognizeFile(token,id,language,Buffer.concat(chunks),disconnect.signal))
    }finally{clearTimeout(timeout);res.removeListener('close',abort);engine.releaseVoiceUpload(slot);pendingVoiceReaders--}
   }
   if(req.method==='POST'&&['/api/command','/api/seed','/api/inference','/api/workspace/import','/api/voice/synthesize','/api/browser/frame','/api/mcp/discover','/api/mcp/stage','/api/mcp/confirm','/api/mcp/discard','/api/router/models','/api/router/connect','/api/router/disconnect','/api/session/bootstrap','/api/browser/tabs','/api/browser/configure','/api/browser/disconnect','/api/mcp/configure','/api/mcp/disconnect','/api/voice/voices','/api/device/pair','/api/device/revoke','/api/device/status'].includes(url.pathname)){
    if(String(req.headers['content-type']).split(';')[0].trim().toLowerCase()!=='application/json')return json(res,415,{error:'JSON required'});
    const bootstrapRequest=url.pathname==='/api/session/bootstrap',deviceRequest=url.pathname==='/api/device/status',publicRequest=bootstrapRequest||deviceRequest;
    if(deviceRequest){if(req.headers.authorization||req.headers['x-ayat-device-protocol']!=='ayat.device.v1')return json(res,403,{error:'device protocol required'})}
    else if(bootstrapRequest){if(!bootstrap||req.headers['x-ayat-desktop-launch']!=='one-time')return json(res,403,{error:'desktop launch authorization unavailable'})}
    else engine.auth(token,url.pathname==='/api/command'?['owner','agent']:['owner']);
    if(['/api/device/pair','/api/device/revoke'].includes(url.pathname)&&req.headers['x-ayat-device-consent']!=='local-status-only')return json(res,403,{error:'explicit device scope consent required'});
    const limit=deviceRequest||url.pathname.startsWith('/api/device/')?1024:url.pathname==='/api/workspace/import'?128*1024:16000;
    const speechGeneration=engine.sttGeneration,speechEpoch=engine.meta('epoch'),audioFence=req.headers['x-ayat-audio-fence'];
    if(url.pathname.startsWith('/api/router/')){
     engine.auth(token,['owner']);if(req.headers['x-ayat-router-consent']!=='owner-loopback')return json(res,403,{error:'explicit router setup consent required'});
     if(url.pathname!=='/api/router/disconnect')engine.active()
    }
    if(['/api/browser/tabs','/api/browser/configure','/api/browser/disconnect','/api/mcp/configure','/api/mcp/disconnect'].includes(url.pathname)){
     engine.auth(token,['owner']);if(req.headers['x-ayat-setup-consent']!=='trusted-local')return json(res,403,{error:'explicit trusted local setup consent required'})
    }
    if(url.pathname==='/api/mcp/discover'){
     engine.auth(token,['owner']);engine.active();if(req.headers['x-ayat-mcp-consent']!=='discovery-only')return json(res,403,{error:'explicit discovery consent required'});
    }
    if(['/api/mcp/stage','/api/mcp/confirm','/api/mcp/discard'].includes(url.pathname)){
     engine.auth(token,['owner']);if(req.headers['x-ayat-mcp-consent']!=='one-time-readonly')return json(res,403,{error:'explicit one-time MCP consent required'});
     if(url.pathname!=='/api/mcp/discard')engine.active();
    }
    if(url.pathname==='/api/browser/frame'){
     engine.auth(token,['owner']);engine.active();if(req.headers['x-ayat-preview-consent']!=='read-only-frame')return json(res,403,{error:'explicit browser preview consent required'});
    }
    if(url.pathname==='/api/voice/voices'){
     engine.auth(token,['owner']);engine.active();if(req.headers['x-ayat-voice-consent']!=='voice-list')return json(res,403,{error:'explicit voice inventory consent required'})
    }
    if(url.pathname==='/api/voice/synthesize'){
     engine.auth(token,['owner']);engine.active();if(!engine.ttsConfig)return json(res,409,{error:'local female synthesis disabled'});
     if(req.headers['x-ayat-voice-consent']!=='file-tts')return json(res,403,{error:'explicit speech synthesis consent required'});
    }
    if(url.pathname==='/api/workspace/import')engine.auth(token,['owner']);
    if(Number(req.headers['content-length']??0)>limit)return json(res,413,{error:'payload too large'});
    if(deviceRequest?pendingDeviceReaders>=2:bootstrapRequest?pendingPublicReaders>=2:pendingJsonReaders>=jsonReaderLimit)return json(res,429,{error:'too many pending request bodies'});
    if(deviceRequest)pendingDeviceReaders++;else if(bootstrapRequest)pendingPublicReaders++;else pendingJsonReaders++;
    let bytes;try{bytes=await readBody(req,res,limit,bodyTimeoutMs)}finally{if(deviceRequest)pendingDeviceReaders--;else if(bootstrapRequest)pendingPublicReaders--;else pendingJsonReaders--}
    if(res.destroyed||req.aborted||res.writableEnded)return;
    if(speechEpoch!==engine.meta('epoch'))return json(res,409,{error:'request cancelled; controller epoch changed'});
    if(!publicRequest)engine.auth(token,url.pathname==='/api/command'?['owner','agent']:['owner']);
    let a;try{a=JSON.parse(utf8.decode(bytes))}catch{return json(res,400,{error:'invalid JSON'})}
    if(!a||typeof a!=='object'||Array.isArray(a))return json(res,400,{error:'object required'});
    if(deviceRequest)return json(res,200,engine.deviceStatus(a));
    if(url.pathname==='/api/device/pair')return json(res,200,engine.pairDevice(token,a));
    if(url.pathname==='/api/device/revoke')return json(res,200,engine.revokeDevice(token,a));
    if(['/api/browser/tabs','/api/browser/configure','/api/browser/disconnect','/api/mcp/configure','/api/mcp/disconnect'].includes(url.pathname)){
     if(speechEpoch!==engine.meta('epoch'))return json(res,409,{error:'setup cancelled'});
     if(url.pathname.endsWith('/disconnect')){if(Object.keys(a).length)return json(res,400,{error:'empty disconnect body required'});return json(res,200,url.pathname.startsWith('/api/mcp')?engine.disconnectMcp(token):engine.disconnectBrowser(token))}
     if(url.pathname==='/api/mcp/configure'){if(Object.keys(a).length!==5||!['binary','entry','protocol','tool','trusted'].every(k=>Object.hasOwn(a,k))||typeof a.tool!=='string')return json(res,400,{error:'trusted local MCP configuration required'});return json(res,200,engine.configureMcp(token,a))}
     if(url.pathname==='/api/browser/configure'){if(Object.keys(a).length!==2||!Object.hasOwn(a,'port')||!Object.hasOwn(a,'target'))return json(res,400,{error:'only numeric port and selected tab ID allowed'});return json(res,200,engine.configureBrowser(token,a.port,a.target))}
     if(Object.keys(a).length!==1||!Object.hasOwn(a,'port'))return json(res,400,{error:'only numeric browser port allowed'});
     const disconnect=new AbortController(),abort=()=>disconnect.abort();res.once('close',abort);
     try{return json(res,200,await engine.previewTabs(token,a.port,disconnect.signal))}finally{res.removeListener('close',abort)}
    }
    if(url.pathname==='/api/session/bootstrap'){
     if(!bootstrap||req.headers['x-ayat-desktop-launch']!=='one-time'||Object.keys(a).length!==1||typeof a.code!=='string')return json(res,403,{error:'desktop launch authorization unavailable'});
     const owner=bootstrap.consume(a.code);if(!owner)return json(res,403,{error:'desktop launch code expired or already used'});return json(res,200,{ownerToken:owner})
    }
    if(url.pathname.startsWith('/api/router/')){
     if(url.pathname==='/api/router/disconnect'){if(Object.keys(a).length)return json(res,400,{error:'empty disconnect body required'});return json(res,200,engine.disconnectRouter(token))}
     if(speechEpoch!==engine.meta('epoch')||speechGeneration!==engine.sttGeneration)return json(res,409,{error:'router setup cancelled'});
     if(url.pathname==='/api/router/connect'){
      if(Object.keys(a).length!==3||!Object.hasOwn(a,'id')||!Object.hasOwn(a,'model')||!Object.hasOwn(a,'approved'))return json(res,400,{error:'catalog ID, model and explicit approval required'});
      return json(res,200,engine.connectRouter(token,a.id,a.model,a.approved))
     }
     if(Object.keys(a).length!==2||!Object.hasOwn(a,'port')||!Object.hasOwn(a,'key'))return json(res,400,{error:'only loopback port and router client key allowed'});
     const disconnect=new AbortController(),abort=()=>disconnect.abort();res.once('close',abort);
     try{return json(res,200,await engine.routerModels(token,a.port,a.key,disconnect.signal))}finally{res.removeListener('close',abort)}
    }
    if(url.pathname==='/api/workspace/import'){
     if(req.headers['x-ayat-recovery-fence']!==undefined&&req.headers['x-ayat-recovery-fence']!==engine.audioFence('owner'))return json(res,409,{error:'recovery cancelled; controller fence changed'});
     if(Object.keys(a).some(k=>!['id','snapshot'].includes(k)))return json(res,400,{error:'only request ID and recovery snapshot allowed'});
     return json(res,200,engine.command(token,a.id,'workspaceImport',{snapshot:a.snapshot}))
    }
    if(url.pathname==='/api/mcp/discover'){
     if(Object.keys(a).length!==1||typeof a.id!=='string')return json(res,400,{error:'only a discovery request ID allowed'});
     if(speechEpoch!==engine.meta('epoch'))return json(res,409,{error:'MCP discovery cancelled'});
     const disconnect=new AbortController(),abort=()=>disconnect.abort();res.once('close',abort);
     try{return json(res,200,await engine.inspectMcp(token,a.id,disconnect.signal))}finally{res.removeListener('close',abort)}
    }
    if(['/api/mcp/stage','/api/mcp/confirm','/api/mcp/discard'].includes(url.pathname)){
     if(speechEpoch!==engine.meta('epoch'))return json(res,409,{error:'MCP approval cancelled'});
     if(url.pathname==='/api/mcp/stage'){
      if(Object.keys(a).length!==2||!Object.hasOwn(a,'tool')||!Object.hasOwn(a,'args'))return json(res,400,{error:'only tool and arguments allowed'});
      return json(res,200,engine.stageMcp(token,a.tool,a.args))
     }
     if(url.pathname==='/api/mcp/discard'){
      if(Object.keys(a).length!==1||typeof a.id!=='string')return json(res,400,{error:'only approval ID allowed'});
      return json(res,200,engine.discardMcp(token,a.id))
     }
     if(Object.keys(a).length!==2||typeof a.id!=='string'||typeof a.hash!=='string')return json(res,400,{error:'only approval ID and exact hash allowed'});
     const disconnect=new AbortController(),abort=()=>disconnect.abort();res.once('close',abort);
     try{return json(res,200,await engine.confirmMcp(token,a.id,a.hash,disconnect.signal))}finally{res.removeListener('close',abort)}
    }
    if(url.pathname==='/api/browser/frame'){
     if(Object.keys(a).length!==1||!Number.isSafeInteger(a.epoch))return json(res,400,{error:'only current browser lease epoch allowed'});
     const disconnect=new AbortController(),abort=()=>disconnect.abort();res.once('close',abort);
     try{const out=await engine.browserFrame(token,a.epoch,disconnect.signal);
      if(res.destroyed||res.writableEnded)return;
      res.writeHead(200,{'Content-Type':'image/jpeg','Content-Length':out.bytes.length,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});return res.end(out.bytes)
     }finally{res.removeListener('close',abort)}
    }
    if(url.pathname==='/api/voice/voices'){
     if(Object.keys(a).length)return json(res,400,{error:'empty voice inventory body required'});
     if(speechGeneration!==engine.sttGeneration||speechEpoch!==engine.meta('epoch'))return json(res,409,{error:'voice inventory cancelled'});
     const disconnect=new AbortController(),abort=()=>disconnect.abort();res.once('close',abort);
     try{return json(res,200,await engine.voiceInventory(token,disconnect.signal))}finally{res.removeListener('close',abort)}
    }
    if(url.pathname==='/api/voice/synthesize'){
     if(Object.keys(a).some(k=>!['id','text','locale','voiceName'].includes(k)))return json(res,400,{error:'only ID, text and exact locale allowed'});
     if(speechGeneration!==engine.sttGeneration||speechEpoch!==engine.meta('epoch')||(audioFence!==undefined&&audioFence!==engine.audioFence('owner')))return json(res,409,{error:'speech synthesis cancelled'});
     const disconnect=new AbortController(),abort=()=>disconnect.abort();res.once('close',abort);
     try{
      const out=await engine.speakFile(token,a.id,a.text,a.locale,disconnect.signal,a.voiceName);
      if(res.destroyed||res.writableEnded)return;
      res.writeHead(200,{'Content-Type':'audio/wav','Content-Length':out.wav.length,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-AYAT-Voice-Locale':out.locale,'X-AYAT-Voice-Gender':out.gender});return res.end(out.wav)
     }finally{res.removeListener('close',abort)}
    }
    if(url.pathname==='/api/inference'){
     engine.auth(token,['owner']);
     if(speechEpoch!==engine.meta('epoch'))return json(res,409,{error:'text request cancelled; controller epoch changed'});
     if(Object.keys(a).some(k=>!['id','text'].includes(k)))return json(res,400,{error:'only request ID and text allowed'});
     const disconnect=new AbortController(),abort=()=>disconnect.abort();res.once('close',abort);
     try{return json(res,200,await engine.ask(token,a.id,a.text,disconnect.signal,audioFence))}
     finally{res.removeListener('close',abort)}
    }
    if(url.pathname==='/api/command')return json(res,200,engine.command(token,a.id,a.op,a.args));
    return json(res,200,engine.seed(token));
   }
   return json(res,404,{error:'unknown route'})
  }catch(e){const code=Number.isInteger(e.code)&&e.code>=400&&e.code<=599?e.code:500;return json(res,code,{error:code===500?'virtual internal error':e.message})}
 });
 // Do not send 100 Continue before authorization or allocate a body reader for an Expect request.
 server.on('checkContinue',(req,res)=>{res.setHeader('Connection','close');json(res,417,{error:'Expect not supported; submit a bounded request'})});
 return server
}
export async function listen(server){await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve)});return 'http://127.0.0.1:'+server.address().port}
