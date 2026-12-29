// Actual Chromium UI + real CDP screenshot integration smoke test. Run only
// with a trusted test browser binary and temporary local-only profiles.
// Model responses are explicitly a local protocol fixture, not a real provider.
import {spawn} from 'node:child_process';
import {mkdtempSync,rmSync,writeFileSync,copyFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {createServer} from 'node:http';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
import {createDeviceClient} from '../virtual/device-client.mjs';
import {bootstrapGrant} from '../virtual/desktop-launch.mjs';
import {voiceConfig} from '../virtual/local-voice.mjs';
import {synthesisConfig} from '../virtual/local-synthesis.mjs';
const [binary,output,decoder,weights,syntheticWav,mode,vadModel]=process.argv.slice(2),mediaOnly=decoder==='--media-only',mediaWav=mediaOnly?weights:syntheticWav,conversationProbe=mode==='--conversation-probe',speech=!mediaOnly&&decoder&&weights&&syntheticWav?voiceConfig(resolve(decoder),resolve(weights),{vadModel:vadModel?resolve(vadModel):null}):null;if(!binary){console.error('Usage: node installer/probe-browser.mjs CHROME_HEADLESS_SHELL [SCREENSHOT_DIRECTORY]');process.exit(1)}
const dir=mkdtempSync(join(tmpdir(),'ayat-chrome-local-'));let e,server,chrome,fixture,ws,seq=0,micResult=null,conversationResult=null,synthesisCalls=0;const pending=new Map(),errors=[],requests=[];
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const wait=async(fn,label,timeout=15000)=>{const until=Date.now()+timeout;while(Date.now()<until){try{const x=await fn();if(x)return x}catch{}await sleep(100)}throw Error('Timed out: '+label)};
function dev(method,params={}){return new Promise((ok,no)=>{const id=++seq,t=setTimeout(()=>{pending.delete(id);no(Error('CDP test command timeout'))},8000);pending.set(id,{ok:v=>{clearTimeout(t);ok(v)},no:v=>{clearTimeout(t);no(v)}});ws.send(JSON.stringify({id,method,params}))})}
async function ev(expression){const r=await dev('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error('Browser evaluation failed');return r.result.value}
const click=name=>ev(`(()=>{const b=[...document.querySelectorAll('button')].find(x=>x.textContent.trim()===${JSON.stringify(name)}&&!x.disabled);if(!b)return false;b.click();return true})()`);
const nav=name=>ev(`(()=>{const b=[...document.querySelectorAll('#nav button')].find(x=>x.textContent.trim().endsWith(${JSON.stringify(name)}));if(!b)return false;b.click();return true})()`);
const set=(label,value)=>ev(`(()=>{const x=document.querySelector('[aria-label='+CSS.escape(${JSON.stringify(label)})+']');if(!x)return false;if(x.type==='checkbox')x.checked=${JSON.stringify(value)};else x.value=${JSON.stringify(value)};x.dispatchEvent(new Event(x.tagName==='SELECT'||x.type==='checkbox'?'change':'input',{bubbles:true}));return true})()`);
const bodyHas=value=>ev(`document.body.innerText.includes(${JSON.stringify(value)})`);
async function save(name){if(!output)return;const x=await dev('Page.captureScreenshot',{format:'png',fromSurface:true});writeFileSync(join(output,name),Buffer.from(x.data,'base64'))}
const metrics=()=>ev('({width:innerWidth,height:innerHeight,scrollWidth:document.documentElement.scrollWidth,bodyWidth:document.body.scrollWidth})');
try{
 const key='local-browser-fixture-key',alias='fixture/free-test-model';
 fixture=createServer(async(q,r)=>{
  if(q.url==='/preview'){r.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});r.end('<!doctype html><title>AYAT preview fixture</title><body style="background:#123b50;color:white;font-family:sans-serif"><h1>Live browser preview</h1><p>Non-sensitive local diagnostic page</p></body>');return}
  if(q.headers.authorization!=='Bearer '+key){r.writeHead(403);r.end();return}
  r.setHeader('Content-Type','application/json');
  if(q.url==='/v1/models'){r.end(JSON.stringify({data:[{id:alias}]}));return}
  let raw='';for await(const c of q)raw+=c;requests.push(JSON.parse(raw).messages[1].content);
  r.end(JSON.stringify({model:alias,choices:[{finish_reason:'stop',message:{role:'assistant',content:'AYAT real browser smoke response (router fixture).'}}]}))
 });const fixtureURL=await listen(fixture);
 const ttsConfig=conversationProbe&&speech?synthesisConfig(process.execPath):null;
 const ttsFixture=ttsConfig?async(_command,args)=>{
  const arg=k=>args[args.indexOf(k)+1];
  if(args.some(x=>x.endsWith('windows-sapi-voices.ps1'))){writeFileSync(arg('-OutputFile'),JSON.stringify([{name:'AYAT English test fixture',locale:'en-IN',gender:'Female'}]));return}
  if(arg('-Locale')!=='en-IN')throw Error('Unexpected test voice locale');synthesisCalls++;
  // Test-only WAV is not proof of native Windows synthesis, female identity or naturalness.
  copyFileSync(resolve(syntheticWav),arg('-OutputFile'));writeFileSync(arg('-MetadataFile'),JSON.stringify({name:'AYAT English test fixture',culture:'en-IN',gender:'Female'}));
 }:undefined;
 e=new VirtualEngine(':memory:',':memory:',Date.now,null,speech,undefined,ttsConfig,ttsFixture);const owner=e.issue(),grant=bootstrapGrant(owner);
 server=virtualServer(e,{bootstrap:grant});const url=await listen(server);
 chrome=spawn(resolve(binary),['--headless','--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--user-data-dir='+join(dir,'profile'),'--window-size=1440,900','--disable-background-networking','--disable-gpu','--no-first-run',...(mediaWav?['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+resolve(mediaWav)]:[]),'about:blank'],{stdio:['ignore','ignore','pipe'],shell:false});
 let startup='';chrome.stderr.on('data',b=>{if(startup.length<512000)startup+=b.toString()});
 const browserPort=await wait(()=>Number(startup.match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)\//)?.[1])||false,'actual Chromium launch');
 const base='http://127.0.0.1:'+browserPort;const page=await(await fetch(base+'/json/new?'+encodeURIComponent(url+'/#launch='+grant.code),{method:'PUT'})).json(),preview=await(await fetch(base+'/json/new?'+encodeURIComponent(fixtureURL+'/preview'),{method:'PUT'})).json();
 ws=new WebSocket(page.webSocketDebuggerUrl);await new Promise((ok,no)=>{ws.addEventListener('open',ok,{once:true});ws.addEventListener('error',no,{once:true})});
 ws.addEventListener('message',event=>{const x=JSON.parse(event.data);if(x.id){const p=pending.get(x.id);if(p){pending.delete(x.id);x.error?p.no(Error(x.error.message)):p.ok(x.result)}}else if(x.method==='Runtime.exceptionThrown')errors.push('page exception')});
 await dev('Runtime.enable');await dev('Page.enable');await dev('Page.bringToFront');
 const browserVersion=await dev('Browser.getVersion');
 await wait(()=>ev('document.body?.dataset.appConnected==="true"'),'automatic owner bootstrap');
 await wait(()=>ev('document.querySelector("#reactor")?.dataset.mode==="ready"&&getComputedStyle(document.querySelector(".ring-a")).animationName==="reactor-a"'),'reactor ready motion');
 await dev('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
 await wait(()=>ev('getComputedStyle(document.querySelector(".ring-a")).animationName==="none"'),'reactor reduced motion');
 await dev('Emulation.setEmulatedMedia',{features:[]});
 if(!await nav('Control'))throw Error('Control navigation missing');
 const adapter=createDeviceClient();
 await wait(()=>set('Local adapter label','Browser smoke adapter'),'adapter label');
 await wait(()=>set('Local adapter public key',adapter.publicKey),'adapter public key');
 await click('Pair local read-only adapter');
 const deviceGrant=await wait(()=>ev(`document.querySelector('[aria-label="Local device pairing grant"]')?.value`),'pairing grant');
 const proof=await fetch(url+'/api/device/status',{method:'POST',headers:{'Content-Type':'application/json','X-AYAT-Device-Protocol':'ayat.device.v1'},body:JSON.stringify(adapter.status(JSON.parse(deviceGrant),1))});
 if(!proof.ok||(await proof.json()).state!=='LOCAL_STAGING_READY')throw Error('Local adapter signature failed');
 await wait(()=>bodyHas('KEY_VERIFIED'),'actual browser key verification state');await save('ayat-real-device-hub.png');
 await click('Revoke local adapter');await wait(()=>bodyHas('No active local adapter sessions.'),'local adapter revocation');

 // Real Chromium WebCrypto and UI with synthetic, non-sensitive personal content.
 e.command(owner,'rev30-browser-note','saveNote',{objectId:'rev30-browser-note',text:'Synthetic recovery probe हिंदी اردو'});
 await nav('Nexus');await wait(()=>bodyHas('Synthetic recovery probe'),'recovery note displayed');
 const recoveryPass='browser-only synthetic recovery phrase 2026';
 await set('Recovery passphrase',recoveryPass);await click('Create encrypted recovery');
 const envelope=await wait(()=>ev(`document.querySelector('[aria-label="Encrypted recovery export"]')?.value`),'encrypted recovery export');
 if(!envelope.includes('AYAT_ENCRYPTED_RECOVERY_1')||envelope.includes('Synthetic recovery probe')||envelope.includes(recoveryPass))throw Error('Encrypted recovery disclosure');
 await save('ayat-real-encrypted-recovery.png');
 await set('Paste encrypted recovery',envelope);await set('Recovery passphrase',recoveryPass);await click('Restore encrypted as new records');
 await wait(()=>e.objects(owner).filter(o=>o.type==='note'&&o.body.text==='Synthetic recovery probe हिंदी اردو').length===2,'encrypted recovery restored');
 await nav('Control');
 await wait(()=>set('Local router port',String(fixture.address().port)),'router port');await wait(()=>set('Router client key',key),'router key');
 await click('Discover router models');await wait(()=>set('Router model',alias),'discovered model');await set('Approve online forwarding and zero-cost route',true);await click('Connect selected model');
 await wait(()=>bodyHas('Test connected model'),'router connected');await click('Test connected model');
 await wait(()=>bodyHas('AYAT real browser smoke response'),'actual browser -> router fixture response');
 const desktop=await metrics();desktop.composerBottom=await ev('Math.round(document.querySelector(".composer").getBoundingClientRect().bottom)');if(desktop.composerBottom>desktop.height)throw Error('Primary composer below desktop fold');if(desktop.scrollWidth>desktop.width+2||desktop.bodyWidth>desktop.width+2)throw Error('Desktop page horizontal overflow');
 await save('ayat-real-core.png');
 if(mediaWav){
  const timerReceiver=await ev(`(()=>{try{const x={schedule:setTimeout,unschedule:clearTimeout};x.unschedule(x.schedule(()=>{},100));return 'OK'}catch(e){return e.name+': '+e.message}})()`);
  console.error('Native timer receiver probe: '+timerReceiver);
  const admission=await ev(`(async()=>{try{const s=await navigator.mediaDevices.getUserMedia({audio:true,video:false});const t=s.getAudioTracks()[0];const settings=t?.getSettings();s.getTracks().forEach(t=>t.stop());return {ok:!!t,sampleRate:settings?.sampleRate,channels:settings?.channelCount}}catch(e){return {ok:false,error:e.name}}})()`);
  console.error('Test-device admission: '+JSON.stringify(admission));
  if(!admission.ok)throw Error('File-backed Chromium test microphone unavailable: '+admission.error);
  // The injected file is test-only, never switch a real user's microphone permission automatically.
  await wait(()=>click('Start microphone meter'),'start actual microphone meter');
  await wait(()=>bodyHas('MEASURING ·'),'native browser microphone meter');
  await wait(()=>ev('document.querySelector("#reactor")?.dataset.mode==="listen"'),'reactor real meter state');
  await click('Mute microphone');await wait(()=>bodyHas('MUTED ·'),'microphone meter mute');
  await wait(()=>set('Speech language','en-IN'),'choose English speech');
  await wait(()=>click('Record microphone clip'),'record through actual browser MediaStream');
  await wait(()=>bodyHas('RECORDING ·'),'AudioWorklet capture started',25000);
  await sleep(3100);await click('Finish recording');
  await wait(()=>click('Play recorded clip'),'start real recorded-clip browser audio');
  await wait(()=>bodyHas('Local clip playback: PLAYBACK_STARTED'),'native browser audio playback');await click('Stop recorded clip');
  if(speech){
  await wait(()=>click('Transcribe selected WAV'),'send explicitly consented browser recording');
  await wait(()=>ev(`!!document.querySelector('[aria-label="Review speech transcript"]')?.value?.trim()`),'actual decoder transcript review',45000);
  const chars=await ev(`document.querySelector('[aria-label="Review speech transcript"]').value.length`);
  if(requests.length!==1)throw Error('Microphone input automatically reached model');
  micResult={state:'ACTUAL_BROWSER_FILE_BACKED_VIRTUAL_MIC_TO_REAL_STT',transcriptCharacters:chars,physicalDevice:false,nativePlaybackStarted:true,nativeMeterStartedAndMuted:true,notForwardedBeforeReview:true};
  }else{
   if(requests.length!==1)throw Error('Microphone input automatically reached model');
   if(!await ev(`[...document.querySelectorAll('button')].some(x=>x.textContent==='Transcribe selected WAV'&&x.disabled)`))throw Error('Speech decoder should be disabled');
   micResult={state:'ACTUAL_BROWSER_FILE_BACKED_MIC_AND_PLAYBACK',physicalDevice:false,decoderConfigured:false,nativePlaybackStarted:true,nativeMeterStartedAndMuted:true,notForwardedBeforeReview:true}
  }
  await click('Discard voice input');
  if(conversationProbe){
   await click('Refresh microphone devices');
   await wait(()=>set('Conversation language','en-IN'),'conversation language');await wait(()=>click('Check installed female voices'),'test-only voice inventory');await wait(()=>bodyHas('Matching female voice found'),'exact locale inventory');
   await wait(()=>click('Start local conversation (consent)'),'start real browser conversation');
   await wait(()=>bodyHas('LISTENING ·'),'first microphone turn');
   // File-backed test input includes trailing silence. Both turns should finish without a Finish click.
   await wait(()=>bodyHas('SPEAKING ·'),'first STT -> router -> fixture WAV actual playback',45000);
   await wait(()=>ev('document.querySelector("#reactor")?.dataset.mode==="speak"&&document.querySelector("#reactor")?.dataset.level==="0"'),'reactor playback state without invented speaker amplitude');
   await click('Interrupt / speak again');await wait(()=>bodyHas('LISTENING ·'),'manual interrupt resumes actual microphone',20000);
   await wait(()=>bodyHas('SPEAKING ·'),'second STT -> router -> fixture WAV actual playback',45000);
   await wait(()=>bodyHas('LISTENING ·'),'native playback ended and automatically relistened',15000);
   await click('Stop conversation');await wait(()=>bodyHas('STOPPED ·'),'stop cleared active conversation');
   if(requests.length!==3||synthesisCalls!==2)throw Error('Unexpected conversation fixture request count');
   conversationResult={state:'TWO_REAL_BROWSER_MIC_AND_WHISPER_TURNS',recognition:'actual Whisper with file-backed microphone',model:'local protocol fixture',synthesis:'fixture WAV; no Windows or physical female synthesis verified',actualBrowserPlayback:true,automaticTurnEndpoint:true,manualInterrupt:true,automaticRelisten:true,explicitStop:true,modelTurns:requests.length-1,synthesisCalls};
  }
 }
 await nav('Canvas');await wait(()=>set('Browser CDP port',String(browserPort)),'preview port');
 await click('Find isolated browser tabs');await wait(()=>set('Preview tab',preview.id),'isolated target');await click('Connect selected browser tab');
 await wait(()=>click('Take control'),'browser lease');await wait(()=>click('Start browser preview'),'actual CDP preview action');
 await wait(()=>ev('!!document.querySelector("#workPreview img")?.naturalWidth&&!!document.querySelector("#livePreview img")?.naturalWidth'),'real images decoded in both panels');
 const image=await ev('({workspace:[document.querySelector("#workPreview img").naturalWidth,document.querySelector("#workPreview img").naturalHeight],pulse:[document.querySelector("#livePreview img").naturalWidth,document.querySelector("#livePreview img").naturalHeight]})');
 await save('ayat-real-preview.png');
 await click('Disconnect browser adapter');await wait(()=>ev('!document.querySelector("#workPreview img")&&!document.querySelector("#livePreview img")'),'preview privacy clearing');
 await nav('Core');await dev('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});await sleep(300);
 const mobile=await metrics();mobile.composerTop=await ev('Math.round(document.querySelector(".composer").getBoundingClientRect().top)');if(mobile.composerTop>mobile.height-100)throw Error('Primary composer not visible in narrow view');await save('ayat-real-narrow.png');
 if(mobile.scrollWidth>mobile.width+2||mobile.bodyWidth>mobile.width+2)throw Error('Narrow page horizontal overflow: '+JSON.stringify(mobile));
 if(errors.length)throw Error('JavaScript exceptions in actual browser');
 console.log(JSON.stringify({state:'ACTUAL_CHROMIUM_UI_AND_LIVE_CDP_CAPTURE',browser:browserVersion.product,temporaryProfile:true,reactorMotion:true,reactorReducedMotion:true,vadConfigured:!!speech?.vadModel,ownerBootstrap:true,actualDeviceKeyProofAndRevocation:true,actualEncryptedRecoveryRoundTrip:true,routerProtocolFixture:true,routerRequests:requests.length,desktop,mobile,image,privacyClear:true,microphone:micResult,conversation:conversationResult,jsExceptions:errors.length,productionCertified:false},null,2))
}catch(err){
 console.error('Browser diagnostic blocked: '+err.message);
 if(ws?.readyState===WebSocket.OPEN){try{
  const state=await ev(`(()=>{const item=[...document.querySelectorAll('.item')].find(x=>x.firstElementChild?.textContent==='Local speech file');return {secure:isSecureContext,mediaDevices:!!navigator.mediaDevices,worklet:typeof AudioWorkletNode,voiceStatus:item?.innerText.match(/(?:BLOCKED_OR_DENIED|BLOCKED_CAPTURE|RECORDING|PERMISSION_PENDING|CLIP_READY|IDLE|NO_VALID_CLIP|DEVICE_LOST)/g)??[]}})()`);
  console.error('Local browser state: '+JSON.stringify(state))
 }catch{}}
 process.exitCode=1
}
finally{
 try{ws?.close()}catch{}
 if(chrome){if(chrome.exitCode===null){chrome.kill('SIGTERM');await Promise.race([new Promise(r=>chrome.once('exit',r)),sleep(3000)])}}
 if(server){server.closeAllConnections();await new Promise(r=>server.close(r))}if(fixture){fixture.closeAllConnections();await new Promise(r=>fixture.close(r))}
 e?.close();rmSync(dir,{recursive:true,force:true})
}
