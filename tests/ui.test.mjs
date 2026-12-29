import {encryptRecovery,decryptRecovery,MAX_ENVELOPE_CHARS} from '../virtual/recovery-crypto.mjs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
import {writeFile,copyFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {browserConfig} from '../virtual/local-browser.mjs';
import {mcpConfig} from '../virtual/local-mcp.mjs';
import {voiceConfig} from '../virtual/local-voice.mjs';
import {synthesisConfig} from '../virtual/local-synthesis.mjs';
import {webcrypto} from 'node:crypto';
import {createServer} from 'node:http';
import {inferenceConfig} from '../virtual/local-inference.mjs';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
import {VoiceConversation} from '../virtual/voice-conversation.mjs';
import {LocalCapture} from '../virtual/mic-capture.mjs';
import {Projection,previewBlocks,MicDiagnostic,SamplePlayback} from '../virtual/projection.mjs';
class Elem{
 constructor(tag){this.tagName=tag;this.children=[];this.attrs={};this.className='';this.value='';this.disabled=false;this._text='';this.classList={contains:k=>this.className.split(' ').includes(k),toggle:k=>{const x=new Set(this.className.split(' ').filter(Boolean));const v=!x.has(k);v?x.add(k):x.delete(k);this.className=[...x].join(' ');return v}}}
 append(...a){this.children.push(...a)}replaceChildren(...a){this.children=a;this._text=''}
 get textContent(){return this._text+this.children.map(c=>c.textContent).join(' ')}
 set textContent(s){this._text=String(s);this.children=[]}
 setAttribute(k,v){this.attrs[k]=String(v)}
 async click(){if(!this.disabled)return await this.onclick?.()}
}
const tree=(e)=>[e,...e.children.flatMap(tree)];
test('UI mock DOM + real HTTP: six routes, virtual command, note, connector, mini, viewer privacy',async t=>{
 const l=new VirtualEngine(),owner=l.issue(),viewer=l.issue('viewer'),server=virtualServer(l),url=await listen(server);t.after(()=>new Promise(resolve=>server.close(()=>{l.close();resolve()})));
 const html=readFileSync(new URL('../virtual/app.html',import.meta.url),'utf8'),source=readFileSync(new URL('../virtual/app.mjs',import.meta.url),'utf8').replace(/^import .*?;\n/gm,'');
 const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]),nodes=new Map(ids.map(id=>[id,new Elem('div')]));
 assert.equal(new Set(ids).size,ids.length);const document={body:new Elem('body'),getElementById:id=>{assert.ok(nodes.has(id),id+' missing');return nodes.get(id)},createElement:tag=>new Elem(tag),createTextNode:s=>{let n=new Elem('#text');n.textContent=s;return n}};
 const context=vm.createContext({document,encryptRecovery,decryptRecovery,MAX_ENVELOPE_CHARS,VoiceConversation,LocalCapture,Projection,previewBlocks,MicDiagnostic,SamplePlayback,crypto:webcrypto,AbortController,AbortSignal,setTimeout,clearTimeout,fetch:(path,opt)=>fetch(url+path,opt),setInterval:()=>1,clearInterval:()=>{},console});
 new vm.Script(source).runInContext(context);const $=id=>nodes.get(id);
 const clickText=async(e,name)=>{let b=tree(e).find(n=>n.tagName==='button'&&n.textContent===name);assert.ok(b,name+' button missing');assert.equal(b.disabled,false,name+' disabled');await b.click()};
 const nav=async(name)=>{let b=tree($('nav')).find(n=>n.tagName==='button'&&n.textContent.trim().endsWith(name));assert.ok(b,name);await b.click();assert.equal($('surfaceTitle').textContent,name)}
 $('token').value=owner;await $('connect').click();assert.match($('connection').textContent,/FIXTURE CONNECTED/);
 await $('seed').click();
 for(const name of ['Core','Canvas','Pulse','Radar','Nexus','Control'])await nav(name);
 await nav('Core');let a=tree($('surface')).find(n=>n.tagName==='textarea');a.value='news';a.oninput();await clickText($('surface'),'Send');assert.match($('surface').textContent,/no current external source/);
 await nav('Nexus');a=tree($('surface')).find(n=>n.tagName==='textarea');a.value='private fixture memory';await clickText($('surface'),'Save note');assert.match($('surface').textContent,/private fixture memory/);
 await nav('Control');await clickText($('surface'),'Simulate connect');assert.ok(l.object('connector','gmail'));
 await $('mini').click();assert.ok(document.body.classList.contains('compact'));await $('mini').click();
 $('token').value=viewer;await $('connect').click();assert.ok(!JSON.stringify(vm.runInContext('overview',context)).includes('private fixture memory'));await nav('Nexus');assert.ok(!$('surface').textContent.includes('private fixture memory'));let save=tree($('surface')).find(n=>n.tagName==='button'&&n.textContent==='Save note');assert.equal(save.disabled,true);
 await $('disconnect').click();assert.equal($('detail').textContent,'Disconnected; private data cleared.');
});

async function mounted(t,config=null,voice=null,voiceRunner=undefined,tts=null,ttsRunner=undefined,media={},browser=null,browserRunner=undefined,mcp=null,application=false){
 const l=new VirtualEngine(':memory:',':memory:',()=>Date.now(),config,voice,voiceRunner,tts,ttsRunner,browser,browserRunner,mcp),owner=l.issue(),viewer=l.issue('viewer'),server=virtualServer(l,{bootstrap:application?{consume:()=>null}:null}),url=await listen(server);
 t.after(()=>new Promise(resolve=>server.close(()=>{l.close();resolve()})));
 const html=readFileSync(new URL('../virtual/app.html',import.meta.url),'utf8'),source=readFileSync(new URL('../virtual/app.mjs',import.meta.url),'utf8').replace(/^import .*?;\n/gm,'');
 const nodes=new Map([...html.matchAll(/\bid="([^"]+)"/g)].map(m=>[m[1],new Elem('div')]));
 const document={body:new Elem('body'),getElementById:id=>nodes.get(id),createElement:tag=>new Elem(tag),createTextNode:s=>{let n=new Elem('#text');n.textContent=s;return n}};
 const context=vm.createContext({document,encryptRecovery,decryptRecovery,MAX_ENVELOPE_CHARS,VoiceConversation,LocalCapture,Projection,previewBlocks,MicDiagnostic,SamplePlayback,crypto:webcrypto,AbortController,AbortSignal,setTimeout,clearTimeout,fetch:(path,opt)=>fetch(url+path,opt),setInterval:()=>1,clearInterval:()=>{},console,...media});
 new vm.Script(source).runInContext(context);const $=id=>nodes.get(id);
 const find=(e,label)=>tree(e).find(n=>n.tagName==='button'&&n.textContent===label);
 const click=async label=>{const b=find($('surface'),label);assert.ok(b,label+' missing');assert.equal(b.disabled,false,label+' disabled');await b.click()};
 const nav=async name=>{const b=tree($('nav')).find(n=>n.tagName==='button'&&n.textContent.trim().endsWith(name));assert.ok(b);await b.click()};
 const connect=async token=>{$('token').value=token;await $('connect').click()};
 const refresh=()=>vm.runInContext('refresh()',context);
 const text=()=>tree($('surface')).find(n=>n.tagName==='textarea');
 const c=(id,op,args={})=>l.command(owner,id,op,args);
 await connect(owner);return {l,owner,viewer,$,find,click,nav,connect,refresh,text,c,evaluate:source=>vm.runInContext(source,context)};
}
test('R11 UI drafts survive new background events and are cleared on role switch',async t=>{
 const f=await mounted(t);await f.nav('Nexus');let a=f.text();a.value='unsaved Hindi हिंदी';a.oninput?.();
 f.c('event','doctor',{objectId:'diag'});await f.refresh();assert.equal(f.text().value,'unsaved Hindi हिंदी');
 await f.nav('Canvas');await f.click('App preview');a=f.text();a.value='unsaved artifact';a.oninput?.();
 f.c('event2','doctor',{objectId:'diag2'});await f.refresh();assert.equal(f.text().value,'unsaved artifact');
 await f.nav('Nexus');assert.equal(f.text().value,'unsaved Hindi हिंदी');
 await f.connect(f.viewer);assert.equal(f.text().value,'');await f.nav('Canvas');await f.click('App preview');assert.equal(f.text().value,'');
});
test('R12 UI pause control is owner-only, reflects durable state and disables workflow execution',async t=>{
 const f=await mounted(t);f.c('on','workflowToggle',{workflowId:'W07',enabled:true,expectedVersion:0});await f.refresh();await f.nav('Control');
 await f.click('Pause automations');assert.equal(f.l.overview(f.owner).automationPaused,true);
 const run=tree(f.$('surface')).filter(n=>n.tagName==='button'&&n.textContent==='Run fixture');assert.ok(run.length);assert.ok(run.every(n=>n.disabled));
 await f.click('Resume automations');assert.equal(f.l.overview(f.owner).automationPaused,false);
 await f.connect(f.viewer);assert.equal(f.find(f.$('surface'),'Pause automations').disabled,true);
});
test('R13 UI shows exact fixture effect details and can reconcile ambiguous result; viewer never sees effect content',async t=>{
 const f=await mounted(t);const proposal=f.c('p','propose',{effectId:'e',capability:'fixture.mail',target:'test@example.invalid',body:'private fixture message',cost:0});
 await f.refresh();await f.nav('Control');assert.match(f.$('surface').textContent,/test@example.invalid/);assert.match(f.$('surface').textContent,/private fixture message/);assert.match(f.$('surface').textContent,new RegExp(proposal.hash));
 await f.click('Approve exact sample');
 assert.throws(()=>f.c('d','dispatch',{effectId:'e',failpoint:'afterProvider'}),{code:503});await f.refresh();
 await f.click('Reconcile fixture');assert.equal(f.l.readEffect('e').state,'VERIFIED');
 await f.connect(f.viewer);assert.ok(!f.$('surface').textContent.includes('private fixture message'));assert.ok(!JSON.stringify(f.l.overview(f.viewer)).includes('private fixture message'));
});
test('V26 UI voice controls drive actual local journal, display mute and disable viewer writes',async t=>{
 const f=await mounted(t);await f.nav('Core');await f.click('Test Hindi fixture');assert.equal(f.l.overview(f.owner).voice.state,'LISTENING');
 await f.click('Test Urdu fixture');await f.click('Test Hinglish fixture');await f.click('Test English fixture');await f.click('Test barge-in');
 assert.ok(f.l.snapshot(f.owner).events.some(e=>e.type==='voice.state'&&e.payload.state==='INTERRUPTING'));
 await f.click('Test wake word');await f.click('Test STT failure');await f.click('Test model failure');await f.click('Test TTS failure');await f.click('Test stage timeout');await f.click('Test device loss');assert.equal(f.l.overview(f.owner).voice.state,'MUTED');await f.click('Mute voice fixture');assert.equal(f.l.overview(f.owner).voice.state,'MUTED');assert.match(f.$('surface').textContent,/MUTED/);
 await f.connect(f.viewer);assert.equal(f.find(f.$('surface'),'Test Hindi fixture').disabled,true);assert.equal(f.find(f.$('surface'),'Mute voice fixture').disabled,true)
});
test('new local workspace UI executes actual arithmetic and scheduled reminder through HTTP',async t=>{
 const f=await mounted(t);await f.nav('Core');let a=f.text();a.value='/calc (12+3)*4';a.oninput();await f.click('Send');assert.match(f.$('surface').textContent,/60/);
 a=f.text();a.value='/remind 1 test tea';a.oninput();await f.click('Send');assert.match(f.$('surface').textContent,/LOCAL_SCHEDULED.*test tea/);await f.click('Cancel reminder');assert.match(f.$('surface').textContent,/LOCAL_CANCELLED/);
 await f.connect(f.viewer);assert.ok(!f.$('surface').textContent.includes('test tea'));assert.equal(f.find(f.$('surface'),'Start microphone meter').disabled,true);assert.equal(f.find(f.$('surface'),'Play English test sample').disabled,true);
});
test('new live preview updates safe text immediately and persists artifact server-side',async t=>{
 const f=await mounted(t);await f.nav('Canvas');await f.click('App preview');const a=f.text();a.value='# Test heading\n- one\n<script>not executable</script>';a.oninput();
 const p=tree(f.$('surface')).find(n=>n.className==='document-preview');assert.ok(p);assert.ok(p.children.some(n=>n.tagName==='h1'&&n.textContent==='Test heading'));assert.ok(p.children.some(n=>n.tagName==='p'&&n.textContent==='<script>not executable</script>'));assert.ok(!tree(p).some(n=>n.tagName==='script'));
 await f.click('Create local virtual artifact');assert.ok(f.l.objects(f.owner).some(x=>x.type==='artifact'&&x.body.text.includes('Test heading')));
});
test('appearance setting actually changes theme and motion attributes and clears on viewer switch',async t=>{
 const f=await mounted(t);await f.nav('Control');await f.click('Switch to light theme');await f.click('Reduce motion');const x=f.l.overview(f.owner).appearance;assert.equal(x.theme,'light');assert.equal(x.reducedMotion,true);assert.match(f.$('surface').textContent,/light theme · reduced motion/);
 await f.connect(f.viewer);assert.equal(f.l.overview(f.viewer).appearance.theme,'dark');assert.equal(f.find(f.$('surface'),'Switch to light theme').disabled,true);
});
test('UI recovery export and restore through actual HTTP creates copies and clears owner data on viewer switch',async t=>{
 const f=await mounted(t);f.c('note','saveNote',{objectId:'n',text:'unique recovery sample'});await f.refresh();await f.nav('Nexus');await f.click('Generate recovery JSON');let x=tree(f.$('surface')).find(n=>n.attrs['aria-label']==='Recovery export JSON');assert.ok(x.value.includes('unique recovery sample'));let input=tree(f.$('surface')).find(n=>n.attrs['aria-label']==='Paste recovery JSON');input.value=x.value;input.oninput();await f.click('Restore as new records');assert.equal(f.l.objects(f.owner).filter(o=>o.type==='note').length,2);await f.connect(f.viewer);assert.ok(!tree(f.$('surface')).some(n=>n.attrs['aria-label']==='Recovery export JSON'));assert.ok(!f.$('surface').textContent.includes('unique recovery sample'));
});
test('UI explicit /ask receives marked local endpoint response and viewer sees no private reply',async t=>{
 let requests=0;const s=createServer((q,r)=>{requests++;r.writeHead(200,{'Content-Type':'application/json'});r.end(JSON.stringify({model:'ayat-local',choices:[{finish_reason:'stop',message:{role:'assistant',content:'synthetic local transport response'}}]}))});await listen(s);t.after(()=>new Promise(r=>{s.closeAllConnections();s.close(r)}));
 const f=await mounted(t,inferenceConfig(s.address().port,'ayat-local'));await f.nav('Core');const a=f.text();a.value='/ask hello';a.oninput();await f.click('Send');assert.equal(requests,1);assert.match(f.$('surface').textContent,/synthetic local transport response/);assert.match(f.$('surface').textContent,/model identity unverified/);await f.connect(f.viewer);assert.ok(!f.$('surface').textContent.includes('synthetic local transport response'));
});
test('UI pending local response is cancelled on role switch and cannot leak into viewer',async t=>{
 let arrived=false,closed=false;const s=createServer((q,r)=>{arrived=true;r.on('close',()=>closed=true)});await listen(s);t.after(()=>new Promise(r=>{s.closeAllConnections();s.close(r)}));
 const f=await mounted(t,inferenceConfig(s.address().port,'ayat-local'));await f.nav('Core');let a=f.text();a.value='/ask private request';a.oninput();const pending=f.click('Send');for(let i=0;i<100&&!arrived;i++)await new Promise(r=>setTimeout(r,5));assert.equal(arrived,true);await f.connect(f.viewer);await pending;for(let i=0;i<100&&!closed;i++)await new Promise(r=>setTimeout(r,5));assert.equal(closed,true);assert.ok(!f.$('surface').textContent.includes('private request'));assert.equal(f.find(f.$('surface'),'Send').disabled,true);
});

test('speech file UI explicitly selects WAV, reviews and corrects text, then sends only reviewed text via real HTTP',async t=>{
 const weight=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));const model=createServer(async(q,r)=>{let b='';for await(const c of q)b+=c;const x=JSON.parse(b);calls++;assert.equal(x.messages[1].content,'corrected Ayat Hindi');r.writeHead(200,{'Content-Type':'application/json'});r.end(JSON.stringify({model:'speech-test',choices:[{finish_reason:'stop',message:{role:'assistant',content:'fixture reply'}}]}))});let calls=0;await listen(model);t.after(()=>new Promise(r=>{model.closeAllConnections();model.close(r)}));
 const f=await mounted(t,inferenceConfig(model.address().port,'speech-test'),voiceConfig(process.execPath,weight),async(_,args)=>writeFile(args.at(-1)+'.txt','private गलत transcript'));
 const field=()=>tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Select local speech WAV');
 const file=new Blob([readFileSync(weight)],{type:'audio/wav'});Object.defineProperty(file,'name',{value:'test.wav'});field().files=[file];field().onchange();
 await f.click('Transcribe selected WAV');assert.equal(calls,0);
 const edit=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Review speech transcript');assert.equal(edit.value,'private गलत transcript');edit.value='corrected Ayat Hindi';edit.oninput();
 await f.click('Send reviewed text to local model');assert.equal(calls,1);assert.match(f.$('surface').textContent,/fixture reply/);assert.ok(!JSON.stringify(f.l.overview(f.owner)).includes('private गलत transcript'));await f.connect(f.viewer);assert.equal(f.find(f.$('surface'),'Transcribe selected WAV').disabled,true);
});
test('speech file UI clears selected file, transcript and stale callbacks when leaving Core or switching user',async t=>{
 const weight=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));const f=await mounted(t,null,voiceConfig(process.execPath,weight),async(_,args)=>writeFile(args.at(-1)+'.txt','private transcript'));
 const select=()=>{const field=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Select local speech WAV');const file=new Blob([readFileSync(weight)],{type:'audio/wav'});Object.defineProperty(file,'name',{value:'test.wav'});field.files=[file];field.onchange()};
 select();await f.click('Transcribe selected WAV');assert.equal(tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Review speech transcript').value,'private transcript');
 await f.nav('Pulse');await f.nav('Core');assert.equal(tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Review speech transcript'),undefined);select();await f.connect(f.viewer);assert.equal(f.find(f.$('surface'),'Transcribe selected WAV').disabled,true);
});
test('female local voice UI playback fixture selects exact locale, plays bounded WAV and releases URL on mini screen',async t=>{
 const weight=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));let play=0,pause=0,drop=0,calls=0;
 class Audio{constructor(url){assert.equal(url,'blob:test')}play(){play++;return Promise.resolve()}pause(){pause++}removeAttribute(){}load(){}}
 const media={Audio,URL:{createObjectURL:blob=>{assert.ok(blob.size>44);return 'blob:test'},revokeObjectURL:()=>drop++}};
 const f=await mounted(t,null,null,undefined,synthesisConfig(process.execPath),async(_,a)=>{calls++;assert.equal(a[a.indexOf('-Locale')+1],'hi-IN');assert.equal(readFileSync(a[a.indexOf('-TextFile')+1],'utf8'),'Hindi speech test');await copyFile(weight,a[a.indexOf('-OutputFile')+1]);await writeFile(a[a.indexOf('-MetadataFile')+1],JSON.stringify({gender:'Female',culture:'hi-IN'}))},media);
 const edit=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Speech output text');edit.value='Hindi speech test';edit.oninput();await f.click('Speak selected text');assert.equal(play,1);assert.equal(calls,1);assert.match(f.$('surface').textContent,/PLAYBACK_STARTED/);
 await f.$('mini').click();assert.equal(pause,1);assert.equal(drop,1);assert.equal(tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Speech output text').value,'');
});
test('remote Stop then Resume between polls still clears old local voice transcript and input',async t=>{
 const weight=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url)),f=await mounted(t,null,voiceConfig(process.execPath,weight),async(_,a)=>writeFile(a.at(-1)+'.txt','stale review'));
 const field=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Select local speech WAV');const file=new Blob([readFileSync(weight)],{type:'audio/wav'});Object.defineProperty(file,'name',{value:'test.wav'});field.files=[file];field.onchange();
 await f.click('Transcribe selected WAV');assert.equal(tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Review speech transcript').value,'stale review');
 const second=f.l.issue();f.l.command(second,'stop2','stop');f.l.command(second,'resume2','resume');await f.refresh();
 assert.equal(tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Review speech transcript'),undefined);
});
test('remote voice mute between polls releases prepared browser speaker playback',async t=>{
 const weight=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));let stopped=0,revoked=0;
 class Audio{play(){return Promise.resolve()}pause(){stopped++}removeAttribute(){}load(){}}
 const f=await mounted(t,null,null,undefined,synthesisConfig(process.execPath),async(_,a)=>{await copyFile(weight,a[a.indexOf('-OutputFile')+1]);await writeFile(a[a.indexOf('-MetadataFile')+1],JSON.stringify({gender:'Female',culture:'hi-IN'}))},{Audio,URL:{createObjectURL:()=> 'blob:remote-mute',revokeObjectURL:()=>revoked++}});
 const edit=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Speech output text');edit.value='test';edit.oninput();await f.click('Speak selected text');assert.match(f.$('surface').textContent,/PLAYBACK_STARTED/);
 f.l.command(f.l.issue(),'remote-mute','voiceMute');await f.refresh();assert.equal(stopped,1);assert.equal(revoked,1);
});

test('recorded browser mic clip remains local until explicit transcribe click then review through HTTP',async t=>{
 const weight=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));let node,decode=0,stops=0;
 const track={stop(){stops++}},stream={getTracks:()=>[track],getAudioTracks:()=>[track]};
 class AudioContext{constructor(){this.sampleRate=48000;this.audioWorklet={addModule:async p=>assert.equal(p,'/capture-worklet.mjs')};this.destination={}}async resume(){}createMediaStreamSource(){return {connect(){},disconnect(){}}}close(){}}
 class AudioWorkletNode{constructor(){node=this;this.port={close(){}}}connect(){}disconnect(){}}
 const media={navigator:{mediaDevices:{getUserMedia:async opt=>{assert.equal(opt.video,false);return stream}}},AudioContext,AudioWorkletNode,Blob};
 const f=await mounted(t,null,voiceConfig(process.execPath,weight),async(_,a)=>{decode++;await writeFile(a.at(-1)+'.txt','recorded fixture review')},null,undefined,media);
 await f.click('Record microphone clip');for(let i=0;i<15;i++)node.port.onmessage({data:Float32Array.from({length:1024},(_,n)=>.25*Math.sin(n*.12))});await f.click('Finish recording');assert.equal(stops,1);assert.equal(decode,0);
 await f.click('Transcribe selected WAV');assert.equal(decode,1);assert.equal(tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Review speech transcript').value,'recorded fixture review');
});
test('local MCP UI lists only discovered metadata and clears private list on navigation and viewer scope',async t=>{
 const entry=fileURLToPath(new URL('./fixtures/mcp-discovery-server.mjs',import.meta.url));const f=await mounted(t,null,null,undefined,null,undefined,{},null,undefined,mcpConfig(process.execPath,entry,'2026-07-28'));
 await f.nav('Canvas');await f.click('API / MCP');await f.click('Discover local MCP tools');assert.match(f.$('surface').textContent,/fixture.first · not invoked/);await f.click('Browser');await f.click('API / MCP');assert.ok(!f.$('surface').textContent.includes('fixture.first'));await f.connect(f.viewer);assert.equal(f.find(f.$('surface'),'Discover local MCP tools').disabled,true);
});
function previewMedia(){
 const jpg=readFileSync(new URL('../fixtures/browser/frame-test.jpg',import.meta.url));let drops=0,created=0;
 class Socket{
  listeners={};constructor(){queueMicrotask(()=>this.emit('open',{}))}
  addEventListener(k,f){(this.listeners[k]??=[]).push(f)}emit(k,x){for(const f of this.listeners[k]??[])f(x)}
  send(s){const q=JSON.parse(s);queueMicrotask(()=>this.emit('message',{data:JSON.stringify({id:q.id,result:q.id===1?{cssVisualViewport:{pageX:0,pageY:0,clientWidth:100,clientHeight:100}}:{data:jpg.toString('base64')}})}))}
  close(){}
 }
 const media={URL:{createObjectURL:()=>{created++;return 'blob:preview'},revokeObjectURL:()=>drops++}};
 return {media,runner:()=>new Socket(),get drops(){return drops},get created(){return created}}
}
test('browser preview UI shows returned pixels in Pulse and mini screen then remote privacy clears object URL',async t=>{
 const m=previewMedia(),f=await mounted(t,null,null,undefined,null,undefined,m.media,browserConfig(8080,'owner'),m.runner);await f.nav('Canvas');await f.click('Take control');await f.click('Start browser preview');assert.equal(m.created,1);assert.ok(tree(f.$('livePreview')).some(x=>x.tagName==='img'&&x.src==='blob:preview'));assert.ok(tree(f.$('workPreview')).some(x=>x.tagName==='img'&&x.src==='blob:preview'));
 await f.$('mini').click();assert.ok(tree(f.$('livePreview')).some(x=>x.tagName==='img'));f.l.command(f.owner,'remotePrivacy','privacy',{enabled:true});await f.refresh();assert.equal(m.drops,1);assert.ok(!tree(f.$('livePreview')).some(x=>x.tagName==='img'));assert.ok(!tree(f.$('workPreview')).some(x=>x.tagName==='img'));
});
test('browser preview UI updates expired lease on unchanged journal poll and disables stale Start control',async t=>{
 const m=previewMedia(),f=await mounted(t,null,null,undefined,null,undefined,m.media,browserConfig(8080,'owner'),m.runner);await f.nav('Canvas');await f.click('Take control');assert.equal(f.find(f.$('surface'),'Start browser preview').disabled,false);
 f.l.browser.expires=Date.now()-1;await f.refresh();assert.equal(f.find(f.$('surface'),'Start browser preview').disabled,true);
});
test('Rev18 MCP UI shows exact staged arguments, owner confirmation, unverified result and clears on navigation',async t=>{
 const entry=fileURLToPath(new URL('./fixtures/mcp-readonly-server.mjs',import.meta.url));
 const f=await mounted(t,null,null,undefined,null,undefined,{},null,undefined,mcpConfig(process.execPath,entry,'2026-07-28',{readOnlyTool:'fixture.sum'}));
 await f.nav('Canvas');await f.click('API / MCP');const a=f.text();a.value='{"a":7,"b":8}';a.oninput();
 await f.click('Review read-only call');assert.match(f.$('surface').textContent,/Review the exact arguments/);assert.match(f.$('surface').textContent,/"a": 7/);
 await f.click('Confirm exact read-only call');assert.match(f.$('surface').textContent,/unverified text/);assert.match(f.$('surface').textContent,/15/);
 await f.click('Browser');await f.click('API / MCP');assert.equal(f.text().value,'{}');assert.ok(!f.$('surface').textContent.includes('unverified text'));
 await f.connect(f.viewer);assert.equal(f.find(f.$('surface'),'Review read-only call'),undefined)
});

test('Rev19 independent microphone recording and local playback with no local STT configured',async t=>{
 let node,stops=0,plays=0,pauses=0,drops=0;
 const track={stop(){stops++}},stream={getTracks:()=>[track],getAudioTracks:()=>[track]};
 class AudioContext{constructor(){this.sampleRate=48000;this.audioWorklet={addModule:async()=>{}};this.destination={}}async resume(){}createMediaStreamSource(){return {connect(){},disconnect(){}}}close(){}}
 class AudioWorkletNode{constructor(){node=this;this.port={close(){}}}connect(){}disconnect(){}}
 class Audio{play(){plays++;return Promise.resolve()}pause(){pauses++}removeAttribute(){}load(){}}
 const f=await mounted(t,null,null,undefined,null,undefined,{navigator:{mediaDevices:{getUserMedia:async()=>stream}},AudioContext,AudioWorkletNode,Blob,Audio,URL:{createObjectURL:()=> 'blob:recorded',revokeObjectURL:()=>drops++}});
 await f.click('Record microphone clip');for(let i=0;i<15;i++)node.port.onmessage({data:Float32Array.from({length:1024},(_,n)=>.25*Math.sin(n*.12))});await f.click('Finish recording');
 assert.equal(stops,1);assert.equal(f.find(f.$('surface'),'Transcribe selected WAV').disabled,true);
 await f.click('Play recorded clip');assert.equal(plays,1);await f.$('mini').click();assert.equal(pauses,1);assert.equal(drops,1);
 await f.connect(f.viewer);assert.equal(f.find(f.$('surface'),'Record microphone clip').disabled,true);
});

test('Rev20 integrated voice conversation through local HTTP and mock physical devices, interrupt then role fence',async t=>{
 const wav=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));
 let requests=0,decodes=0,voices=0,recordings=0,stops=0,plays=0,pauses=0,node,audio;
 const model=createServer(async(q,r)=>{let data='';for await(const c of q)data+=c;const x=JSON.parse(data);requests++;assert.match(x.messages[1].content,/fixture spoken input/);r.writeHead(200,{'Content-Type':'application/json'});r.end(JSON.stringify({model:'voice-test',choices:[{finish_reason:'stop',message:{role:'assistant',content:'fixture spoken answer'}}]}))});
 await listen(model);t.after(()=>new Promise(r=>{model.closeAllConnections();model.close(r)}));
 class AudioContext{constructor(){this.sampleRate=48000;this.audioWorklet={addModule:async()=>{}};this.destination={}}async resume(){}createMediaStreamSource(){return {connect(){},disconnect(){}}}close(){}}
 class AudioWorkletNode{constructor(){node=this;this.port={close(){}}}connect(){}disconnect(){}}
 class Audio{constructor(){audio=this}play(){plays++;return Promise.resolve()}pause(){pauses++}removeAttribute(){}load(){}}
 const media={navigator:{mediaDevices:{getUserMedia:async()=>{recordings++;const track={stop(){stops++}};return {getTracks:()=>[track],getAudioTracks:()=>[track]}}}},AudioContext,AudioWorkletNode,Blob,Audio,URL:{createObjectURL:()=> 'blob:conversation',revokeObjectURL(){}}};
 const f=await mounted(t,inferenceConfig(model.address().port,'voice-test'),voiceConfig(process.execPath,wav),async(_,a)=>{decodes++;await writeFile(a.at(-1)+'.txt','fixture spoken input')},synthesisConfig(process.execPath),async(_,a)=>{voices++;await copyFile(wav,a[a.indexOf('-OutputFile')+1]);await writeFile(a[a.indexOf('-MetadataFile')+1],JSON.stringify({gender:'Female',culture:'hi-IN'}))},media);
 const until=async check=>{for(let i=0;i<100&&!check();i++)await new Promise(r=>setTimeout(r,5));assert.ok(check())};
 await f.click('Start local conversation (consent)');await until(()=>f.find(f.$('surface'),'Finish voice turn'));assert.equal(recordings,1);
 for(let i=0;i<15;i++)node.port.onmessage({data:Float32Array.from({length:1024},(_,n)=>.25*Math.sin(n*.12))});
 await f.click('Finish voice turn');await until(()=>plays===1&&f.$('surface').textContent.includes('SPEAKING'));assert.deepEqual([decodes,requests,voices,recordings,stops],[1,1,1,1,1]);assert.match(f.$('surface').textContent,/fixture spoken answer/);
 const late=audio.onended;await f.click('Interrupt / speak again');await until(()=>recordings===2&&f.find(f.$('surface'),'Finish voice turn'));assert.equal(pauses,1);late();assert.equal(recordings,2);
 await f.connect(f.viewer);assert.equal(stops,2);assert.equal(f.find(f.$('surface'),'Start local conversation (consent)').disabled,true);assert.ok(!f.$('surface').textContent.includes('fixture spoken input'));
});

test('Rev21 voice-only configuration preserves reviewed speech while conversational model remains explicitly disabled',async t=>{
 const wav=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));
 let sttCalls=0;
 const f=await mounted(t,null,voiceConfig(process.execPath,wav),async(_,a)=>{sttCalls++;await writeFile(a.at(-1)+'.txt','voice-only fixture')},synthesisConfig(process.execPath),async()=>{throw Error('not invoked')});
 assert.equal(f.find(f.$('surface'),'Start local conversation (consent)').disabled,true);
 assert.equal(f.find(f.$('surface'),'Record microphone clip').disabled,false);
 assert.match(f.$('surface').textContent,/no LLM is installed or started by voice setup/);
 const field=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Select local speech WAV');
 const file=new Blob([readFileSync(wav)],{type:'audio/wav'});Object.defineProperty(file,'name',{value:'test.wav'});field.files=[file];field.onchange();
 await f.click('Transcribe selected WAV');assert.equal(sttCalls,1);
 assert.equal(tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Review speech transcript').value,'voice-only fixture');
 assert.equal(f.find(f.$('surface'),'Send reviewed text to local model').disabled,true);
 assert.equal(f.l.overview(f.owner).inference.enabled,false);
});
test('Rev22 real HTTP voice conversation remote mute cancels thinking and no speech or microphone restart occurs before polling',async t=>{
 const wav=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));
 let arrived=false,modelReply,recordings=0,voices=0,plays=0,node;
 const model=createServer((q,r)=>{q.resume();q.on('end',()=>{arrived=true;modelReply=r})});await listen(model);t.after(()=>new Promise(r=>{model.closeAllConnections();model.close(r)}));
 class AudioContext{constructor(){this.sampleRate=48000;this.audioWorklet={addModule:async()=>{}};this.destination={}}async resume(){}createMediaStreamSource(){return {connect(){},disconnect(){}}}close(){}}
 class AudioWorkletNode{constructor(){node=this;this.port={close(){}}}connect(){}disconnect(){}}
 class Audio{play(){plays++;return Promise.resolve()}pause(){}removeAttribute(){}load(){}}
 const media={navigator:{mediaDevices:{getUserMedia:async()=>{recordings++;const track={stop(){}};return {getTracks:()=>[track],getAudioTracks:()=>[track]}}}},AudioContext,AudioWorkletNode,Blob,Audio,URL:{createObjectURL:()=> 'blob:conversation',revokeObjectURL(){}}};
 const f=await mounted(t,inferenceConfig(model.address().port,'voice-test'),voiceConfig(process.execPath,wav),async(_,a)=>writeFile(a.at(-1)+'.txt','stale voice request'),synthesisConfig(process.execPath),async()=>{voices++},media);
 const until=async check=>{for(let i=0;i<200&&!check();i++)await new Promise(r=>setTimeout(r,5));assert.ok(check())};
 await f.click('Start local conversation (consent)');await until(()=>f.find(f.$('surface'),'Finish voice turn'));
 for(let i=0;i<15;i++)node.port.onmessage({data:Float32Array.from({length:1024},(_,n)=>.25*Math.sin(n*.12))});
 await f.click('Finish voice turn');await until(()=>arrived);
 f.l.command(f.owner,'mute','voiceMute');modelReply.writeHead(200,{'Content-Type':'application/json'});modelReply.end(JSON.stringify({model:'voice-test',choices:[{finish_reason:'stop',message:{role:'assistant',content:'stale voice response'}}]}));
 await until(()=>!!f.find(f.$('surface'),'Start local conversation (consent)'));assert.match(f.$('surface').textContent,/BLOCKED/);assert.equal(voices,0);assert.equal(plays,0);assert.equal(recordings,1);assert.ok(!f.$('surface').textContent.includes('stale voice response'));await f.refresh();
});
test('Rev23 Control model setup discovers exact router model then ordinary Core chat uses online transport',async t=>{
 const key='router-test-only',alias='free/provider-model:free';let calls=0,received;
 const model=createServer(async(q,r)=>{assert.equal(q.headers.authorization,'Bearer '+key);r.setHeader('Content-Type','application/json');
  if(q.url==='/v1/models'){r.end(JSON.stringify({data:[{id:alias}]}));return}
  let raw='';for await(const c of q)raw+=c;received=JSON.parse(raw);calls++;r.end(JSON.stringify({model:alias,choices:[{finish_reason:'stop',message:{role:'assistant',content:'Actual router transport fixture answer'}}]}))
 });await listen(model);t.after(()=>new Promise(r=>{model.closeAllConnections();model.close(r)}));
 const f=await mounted(t);await f.nav('Control');const field=label=>tree(f.$('surface')).find(x=>x.attrs['aria-label']===label);
 field('Local router port').value=String(model.address().port);field('Local router port').oninput();field('Router client key').value=key;await f.click('Discover router models');
 const select=field('Router model');assert.ok(select);select.value=alias;select.onchange();let b=f.find(f.$('surface'),'Connect selected model');assert.equal(b.disabled,true);
 const c=field('Approve online forwarding and zero-cost route');c.checked=true;c.onchange();await f.click('Connect selected model');
 assert.equal(f.l.overview(f.owner).inference.mode,'online-router');assert.equal(calls,0);await f.nav('Core');const a=field('Virtual message');a.value='Ayat, aaj ka plan?';a.oninput();await f.click('Send');
 assert.equal(calls,1);assert.equal(received.messages[1].content,'Ayat, aaj ka plan?');assert.match(f.$('surface').textContent,/Actual router transport fixture answer/);assert.equal(f.l.objects(f.owner).filter(x=>x.type==='chat').length,0);
 await f.nav('Control');await f.click('Disconnect online router');assert.equal(f.l.overview(f.owner).inference.enabled,false);await f.nav('Core');assert.ok(!f.$('surface').textContent.includes('Actual router transport fixture answer'));await f.connect(f.viewer);await f.nav('Control');assert.equal(f.find(f.$('surface'),'Discover router models'),undefined)
});
test('Rev23 UI enumerates installed female voice fixture and explicitly selects exact name for playback',async t=>{
 const wav=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));let selected,played=0;
 const media={Blob,Audio:class{play(){played++;return Promise.resolve()}pause(){}removeAttribute(){}load(){}},URL:{createObjectURL:()=> 'blob:voice',revokeObjectURL(){}}};
 const f=await mounted(t,null,null,undefined,synthesisConfig(process.execPath),async(_,a)=>{
  if(a.some(x=>x.endsWith('windows-sapi-voices.ps1'))){await writeFile(a[a.indexOf('-OutputFile')+1],JSON.stringify([{name:'Fixture Female India',locale:'hi-IN',gender:'Female'}]));return}
  selected=a[a.indexOf('-VoiceName')+1];await copyFile(wav,a[a.indexOf('-OutputFile')+1]);await writeFile(a[a.indexOf('-MetadataFile')+1],JSON.stringify({name:selected,gender:'Female',culture:'hi-IN'}))
 },media);
 const field=label=>tree(f.$('surface')).find(x=>x.attrs['aria-label']===label);
 await f.click('List installed female voices');const list=field('Installed female voice');assert.ok(list.children.some(c=>c.value==='Fixture Female India'));
 list.value='Fixture Female India';list.onchange();const edit=field('Speech output text');edit.value='नमस्ते';edit.oninput();await f.click('Speak selected text');assert.equal(selected,'Fixture Female India');assert.equal(played,1);await f.click('Stop spoken output');
});
test('Rev23 online selected router connects microphone STT to text-only completion and female playback then manual interrupt',async t=>{
 const wav=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url)),alias='free/voice-model',key='test-online-voice-key';let node,records=0,requests=0,voices=0,plays=0,pauses=0,audio;
 const model=createServer(async(q,r)=>{assert.equal(q.headers.authorization,'Bearer '+key);r.setHeader('Content-Type','application/json');if(q.url==='/v1/models'){r.end(JSON.stringify({data:[{id:alias}]}));return}let raw='';for await(const c of q)raw+=c;const req=JSON.parse(raw);assert.match(req.messages[1].content,/नमस्ते Tarik/);assert.equal(req.tools,undefined);requests++;r.end(JSON.stringify({model:alias,choices:[{finish_reason:'stop',message:{role:'assistant',content:'Namaste, online fixture'}}]}))});await listen(model);t.after(()=>new Promise(r=>{model.closeAllConnections();model.close(r)}));
 class AudioContext{constructor(){this.sampleRate=48000;this.audioWorklet={addModule:async()=>{}};this.destination={}}async resume(){}createMediaStreamSource(){return {connect(){},disconnect(){}}}close(){}}
 class AudioWorkletNode{constructor(){node=this;this.port={close(){}}}connect(){}disconnect(){}}
 class Audio{constructor(){audio=this}play(){plays++;return Promise.resolve()}pause(){pauses++}removeAttribute(){}load(){}}
 const media={navigator:{mediaDevices:{getUserMedia:async()=>{records++;const track={stop(){}};return {getTracks:()=>[track],getAudioTracks:()=>[track]}}}},AudioContext,AudioWorkletNode,Blob,Audio,URL:{createObjectURL:()=> 'blob:voice-online',revokeObjectURL(){}}};
 const f=await mounted(t,null,voiceConfig(process.execPath,wav),async(_,a)=>writeFile(a.at(-1)+'.txt','नमस्ते Tarik'),synthesisConfig(process.execPath),async(_,a)=>{voices++;await copyFile(wav,a[a.indexOf('-OutputFile')+1]);await writeFile(a[a.indexOf('-MetadataFile')+1],JSON.stringify({gender:'Female',culture:'hi-IN'}))},media);
 const x=await f.l.routerModels(f.owner,model.address().port,key);f.l.connectRouter(f.owner,x.id,alias,true);await f.refresh();assert.match(f.$('surface').textContent,/forward it to your configured provider/);
 const until=async check=>{for(let i=0;i<200&&!check();i++)await new Promise(r=>setTimeout(r,5));assert.ok(check())};
 await f.click('Start local conversation (consent)');await until(()=>f.find(f.$('surface'),'Finish voice turn'));
 for(let i=0;i<16;i++)node.port.onmessage({data:Float32Array.from({length:1024},(_,n)=>.25*Math.sin(n*.12))});await f.click('Finish voice turn');await until(()=>plays===1&&f.$('surface').textContent.includes('SPEAKING'));assert.deepEqual([requests,voices,records],[1,1,1]);
 const stale=audio.onended;await f.click('Interrupt / speak again');await until(()=>records===2&&f.find(f.$('surface'),'Finish voice turn'));stale();assert.equal(records,2);assert.equal(pauses,1);await f.click('Stop conversation')
});
test('Rev23 browser UI finds page tab, connects, shows actual returned JPEG fixture in workspace and Pulse',async t=>{
 const m=previewMedia(),catalog=createServer((q,r)=>{assert.equal(q.url,'/json/list');r.setHeader('Content-Type','application/json');r.end(JSON.stringify([{type:'page',id:'TAB_LOCAL',title:'Test workspace'}]))});
 await listen(catalog);t.after(()=>new Promise(r=>{catalog.closeAllConnections();catalog.close(r)}));
 const f=await mounted(t,null,null,undefined,null,undefined,m.media,null,m.runner);await f.nav('Canvas');
 const field=label=>tree(f.$('surface')).find(x=>x.attrs['aria-label']===label);const port=field('Browser CDP port');port.value=String(catalog.address().port);port.oninput();await f.click('Find isolated browser tabs');const select=field('Preview tab');select.value='TAB_LOCAL';select.onchange();await f.click('Connect selected browser tab');
 await f.click('Take control');await f.click('Start browser preview');assert.ok(tree(f.$('livePreview')).some(x=>x.tagName==='img'));assert.ok(tree(f.$('workPreview')).some(x=>x.tagName==='img'));await f.click('Disconnect browser adapter');assert.equal(f.l.overview(f.owner).liveBrowser.enabled,false);assert.equal(m.drops,1)
});
test('Rev23 desktop app with no model never silently substitutes fixture chat; local commands still work',async t=>{
 const f=await mounted(t,null,null,undefined,null,undefined,{},null,undefined,null,true);
 const a=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Virtual message');a.value='How are you?';a.oninput();await f.click('Send');
 assert.match(f.$('message').textContent,/No online AI model connected/);assert.equal(f.l.objects(f.owner).filter(x=>x.type==='chat').length,0);
 const next=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Virtual message');next.value='/calc 5*8';next.oninput();await f.click('Send');assert.match(f.$('surface').textContent,/40/)
});
test('Rev24 application setup exposes only an exact numeric loopback router dashboard and disables invalid port links',async t=>{
 const f=await mounted(t,null,null,undefined,null,undefined,{},null,undefined,null,true);
 await f.nav('Control');
 const link=tree(f.$('surface')).find(x=>x.tagName==='a'&&x.textContent==='Open local router dashboard');
 assert.equal(link.attrs.href,'http://127.0.0.1:20128/');assert.equal(link.attrs.rel,'noopener noreferrer');
 const field=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Local router port');field.value='12345';field.oninput();assert.equal(link.attrs.href,'http://127.0.0.1:12345/');
 field.value='http://outside.example';field.oninput();assert.equal(link.attrs.href,'#');assert.equal(link.attrs['aria-disabled'],'true');
 await f.connect(f.viewer);await f.nav('Control');assert.equal(tree(f.$('surface')).find(x=>x.tagName==='a'&&x.textContent==='Open local router dashboard'),undefined);
});
test('Rev24 connected model has an explicit non-private online health test through the same selected route',async t=>{
 const alias='fixture/free',key='test-router-health-key';let prompts=[];
 const model=createServer(async(q,r)=>{r.setHeader('Content-Type','application/json');if(q.url==='/v1/models'){r.end(JSON.stringify({data:[{id:alias}]}));return}
 let raw='';for await(const c of q)raw+=c;const body=JSON.parse(raw);prompts.push(body.messages[1].content);r.end(JSON.stringify({model:alias,choices:[{finish_reason:'stop',message:{role:'assistant',content:'AYAT connection OK.'}}]}))});
 await listen(model);t.after(()=>new Promise(r=>{model.closeAllConnections();model.close(r)}));
 const f=await mounted(t,null,null,undefined,null,undefined,{},null,undefined,null,true),stage=await f.l.routerModels(f.owner,model.address().port,key);
 f.l.connectRouter(f.owner,stage.id,alias,true);await f.refresh();await f.nav('Control');assert.deepEqual(prompts,[]);
 await f.click('Test connected model');assert.deepEqual(prompts,['Please reply with AYAT connection OK.']);assert.match(f.$('surface').textContent,/AYAT connection OK/);
});

test('Rev25 explicit microphone device selection is shared by meter and capture without silent fallback',async t=>{
 let constraints=[],stops=0;class AudioContext{constructor(){this.sampleRate=48000;this.audioWorklet={addModule:async()=>{}};this.destination={}}async resume(){}createMediaStreamSource(){return {connect(){},disconnect(){}}}createAnalyser(){return {fftSize:1024,getFloatTimeDomainData(){}}}close(){}}
 class AudioWorkletNode{constructor(){this.port={close(){}}}connect(){}disconnect(){}}
 const media={navigator:{mediaDevices:{enumerateDevices:async()=>[{kind:'audioinput',deviceId:'usb-mic',label:'USB microphone'},{kind:'audiooutput',deviceId:'spk',label:'Speaker'}],getUserMedia:async c=>{constraints.push(c);const track={stop(){stops++}};return {getTracks:()=>[track],getAudioTracks:()=>[track]}}}},AudioContext,AudioWorkletNode};
 const f=await mounted(t,null,null,undefined,null,undefined,media);
 await f.click('Refresh microphone devices');const selector=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Microphone input');assert.match(selector.textContent,/USB microphone/);assert.doesNotMatch(selector.textContent,/Speaker/);selector.value='usb-mic';selector.onchange();
 await f.click('Start microphone meter');await f.click('Mute microphone');await f.click('Record microphone clip');await f.click('Discard recording');assert.equal(constraints.length,2);assert.ok(constraints.every(c=>c.audio.deviceId.exact==='usb-mic'));assert.equal(stops,2);
 await f.connect(f.viewer);assert.ok(!f.$('surface').textContent.includes('USB microphone'));assert.equal(f.find(f.$('surface'),'Refresh microphone devices').disabled,true)
});
test('Rev25 female voice preflight blocks known missing locale but keeps explicit text-only voice turn available',async t=>{
 const wav=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url)),model=createServer((q,r)=>r.end('{}'));await listen(model);t.after(()=>new Promise(r=>{model.closeAllConnections();model.close(r)}));
 const f=await mounted(t,inferenceConfig(model.address().port,'voice-test'),voiceConfig(process.execPath,wav),async()=>{},synthesisConfig(process.execPath),async(_,a)=>{assert.ok(a.some(x=>x.endsWith('windows-sapi-voices.ps1')));await writeFile(a[a.indexOf('-OutputFile')+1],JSON.stringify([{name:'Fixture Female Hindi',locale:'hi-IN',gender:'Female'}]))});
 await f.click('Check installed female voices');let select=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Conversation language');select.value='ur-IN';select.onchange();assert.match(f.$('surface').textContent,/No matching female voice installed/);assert.equal(f.find(f.$('surface'),'Start local conversation (consent)').disabled,true);assert.equal(f.find(f.$('surface'),'Start listening with text replies (consent)').disabled,false);
 select=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Conversation language');select.value='hi-IN';select.onchange();assert.equal(f.find(f.$('surface'),'Start local conversation (consent)').disabled,false)
});

test('Rev25 speaker output selection routes diagnostic playback and blocks unavailable sink instead of playing default',async t=>{
 let selected=[],played=0,blocked=false;class Audio{async setSinkId(id){selected.push(id);if(blocked)throw Object.assign(Error('private speaker name'),{name:'NotFoundError'})}async play(){played++}pause(){}removeAttribute(){}load(){}}
 const media={navigator:{mediaDevices:{enumerateDevices:async()=>[{kind:'audiooutput',deviceId:'bt-headphones',label:'Bluetooth headphones'}]}},Audio,URL:{createObjectURL:()=> 'blob:test-sink',revokeObjectURL(){}}};const f=await mounted(t,null,null,undefined,null,undefined,media);
 await f.click('Refresh microphone devices');const select=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Speaker output');assert.match(select.textContent,/Bluetooth headphones/);select.value='bt-headphones';select.onchange();await f.click('Play English test sample');assert.deepEqual(selected,['bt-headphones']);assert.equal(played,1);await f.click('Stop sample');blocked=true;await f.click('Play English test sample');assert.equal(played,1);assert.match(f.$('surface').textContent,/SPEAKER_OUTPUT_UNAVAILABLE/);assert.ok(!f.$('surface').textContent.includes('private speaker name'))
});

test('Rev25 conversation card tests explicitly chosen female voice without opening microphone or sending text to model',async t=>{
 const wav=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));let selected,played=0,opens=0;class Audio{async play(){played++}pause(){}removeAttribute(){}load(){}}
 const media={navigator:{mediaDevices:{getUserMedia:async()=>{opens++;throw Error('not needed')}}},Audio,URL:{createObjectURL:()=> 'blob:voice-test',revokeObjectURL(){}}};
 const f=await mounted(t,null,null,undefined,synthesisConfig(process.execPath),async(_,a)=>{if(a.some(x=>x.endsWith('windows-sapi-voices.ps1'))){await writeFile(a[a.indexOf('-OutputFile')+1],JSON.stringify([{name:'Selected Hindi Female',locale:'hi-IN',gender:'Female'}]));return}selected=a[a.indexOf('-VoiceName')+1];await copyFile(wav,a[a.indexOf('-OutputFile')+1]);await writeFile(a[a.indexOf('-MetadataFile')+1],JSON.stringify({gender:'Female',culture:'hi-IN',name:selected}))},media);
 await f.click('Check installed female voices');let sel=tree(f.$('surface')).find(x=>x.attrs['aria-label']==='Conversation female voice');sel.value='Selected Hindi Female';sel.onchange();await f.click('Test selected female voice');assert.equal(selected,'Selected Hindi Female');assert.equal(opens,0);assert.equal(played,1);assert.match(f.$('surface').textContent,/Voice test: PLAYBACK_STARTED/);await f.click('Stop spoken output')
});

test('Rev26 UI reports live owner-only controller pipeline even without a journal event',async t=>{
 const f=await mounted(t);
 assert.match(f.$('companionStatus').textContent,/Pipeline IDLE/);
 const before=f.l.overview(f.owner),slot=f.l.reserveVoiceUpload(f.owner,'test-upload');
 const delta=f.l.overviewIfChanged(f.owner,before.stream,before.highWater);
 assert.equal(delta.unchanged,true);assert.equal(delta.compute,'VOICE_UPLOAD');
 await f.refresh();assert.match(f.$('companionStatus').textContent,/Pipeline VOICE UPLOAD/);
 await f.connect(f.viewer);assert.match(f.$('companionStatus').textContent,/Pipeline OWNER ONLY/);
 assert.equal(f.l.overview(f.viewer).compute,'OWNER_ONLY');
 f.l.releaseVoiceUpload(slot);await f.connect(f.owner);
 assert.match(f.$('companionStatus').textContent,/Pipeline IDLE/);
});

test('Rev27 real HTTP recognition interruption settles before listening and the next voice turn succeeds',async t=>{
 const wav=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url));
 let decodes=0,requests=0,recordings=0,node,entered=false,aborted=false,release;
 const hold=new Promise(r=>release=r);t.after(()=>release());
 const model=createServer(async(q,r)=>{let data='';for await(const c of q)data+=c;requests++;assert.match(JSON.parse(data).messages[1].content,/fresh speech/);r.writeHead(200,{'Content-Type':'application/json'});r.end(JSON.stringify({model:'voice-test',choices:[{finish_reason:'stop',message:{role:'assistant',content:'fresh answer'}}]}))});
 await listen(model);t.after(()=>new Promise(r=>{model.closeAllConnections();model.close(r)}));
 class AudioContext{constructor(){this.sampleRate=48000;this.audioWorklet={addModule:async()=>{}};this.destination={}}async resume(){}createMediaStreamSource(){return {connect(){},disconnect(){}}}close(){}}
 class AudioWorkletNode{constructor(){node=this;this.port={close(){}}}connect(){}disconnect(){}}
 const media={navigator:{mediaDevices:{getUserMedia:async()=>{recordings++;const track={stop(){}};return {getTracks:()=>[track],getAudioTracks:()=>[track]}}}},AudioContext,AudioWorkletNode,Blob};
 const f=await mounted(t,inferenceConfig(model.address().port,'voice-test'),voiceConfig(process.execPath,wav),async(_,a,{signal})=>{
  if(++decodes===1){entered=true;await new Promise(r=>signal.addEventListener('abort',r,{once:true}));aborted=true;await hold;throw Object.assign(Error('cancelled fixture'),{code:409})}
  await writeFile(a.at(-1)+'.txt','fresh speech')
 },null,undefined,media);
 const until=async check=>{for(let i=0;i<600&&!check();i++)await new Promise(r=>setTimeout(r,5));assert.ok(check())};
 const utter=async()=>{await until(()=>f.find(f.$('surface'),'Finish voice turn'));for(let i=0;i<15;i++)node.port.onmessage({data:Float32Array.from({length:1024},(_,n)=>.25*Math.sin(n*.12))});await f.click('Finish voice turn')};
 const fence=f.l.audioFence('owner');
 try{
  await f.click('Start listening with text replies (consent)');await utter();await until(()=>entered);
  await f.click('Interrupt / speak again');await until(()=>aborted);
  assert.equal(recordings,1);assert.match(f.$('surface').textContent,/INTERRUPTING/);assert.equal(requests,0);
 }finally{release()}
 await until(()=>f.find(f.$('surface'),'Finish voice turn'));assert.equal(recordings,2);assert.equal(f.l.audioFence('owner'),fence);
 await f.refresh();await utter();await until(()=>f.$('surface').textContent.includes('fresh answer'));
 assert.equal(decodes,2);assert.equal(requests,1);
 f.c('mute-next','voiceMute');await f.refresh();assert.equal(f.find(f.$('surface'),'Stop conversation'),undefined);
});

test('Rev27 voice output distinguishes a busy controller from a missing voice and from timeout',async t=>{
 const f=await mounted(t,null,null,undefined,synthesisConfig(process.execPath),async()=>{throw Object.assign(Error('private diagnostic'),{code:504})});
 const slot=f.l.reserveVoiceUpload(f.owner,'busy-voice');
 try{await f.click('Test selected female voice');assert.match(f.$('surface').textContent,/SPEECH_BUSY_OR_CANCELLED/);assert.doesNotMatch(f.$('surface').textContent,/EXACT_FEMALE_VOICE_UNAVAILABLE/)}finally{f.l.releaseVoiceUpload(slot)}
 await f.click('Test selected female voice');assert.match(f.$('surface').textContent,/SPEECH_SYNTHESIS_TIMEOUT/);assert.doesNotMatch(f.$('surface').textContent,/private diagnostic/);
});

test('Rev28 reactor shows actual owner audio activity and neutralizes on Stop, viewer, disconnect and reduced motion',async t=>{
 const f=await mounted(t);const {evaluate,$}=f;
 assert.equal($('reactor').attrs['data-mode'],'ready');assert.equal($('reactor').attrs['data-level'],'0');
 evaluate("micDisplay={state:'MEASURING',level:.63};updateAudioDisplay()");assert.equal($('reactor').attrs['data-mode'],'listen');assert.equal($('reactor').attrs['data-level'],'4');
 evaluate("micDisplay={state:'MUTED',level:.63};ttsDisplay='PLAYBACK_STARTED';updateReactor()");assert.equal($('reactor').attrs['data-mode'],'speak');assert.equal($('reactor').attrs['data-level'],'0');
 evaluate("overview.stopped=true;updateReactor()");assert.equal($('reactor').attrs['data-mode'],'stopped');
 await f.connect(f.viewer);assert.equal($('reactor').attrs['data-mode'],'ready');assert.equal($('reactor').attrs['data-level'],'0');
 await $('disconnect').click();assert.equal($('reactor').attrs['data-mode'],'offline');
 const css=readFileSync(new URL('../virtual/app.css',import.meta.url),'utf8');assert.match(css,/prefers-reduced-motion:reduce\)\{\.orb \*\{animation:none!important;transition:none!important/);assert.match(css,/body\[data-reduce-motion="true"\] \.orb \*/);
});

test('Rev29 owner UI pairs actual local adapter, refreshes proof and revokes, viewer sees no grant',async t=>{
 const {createDeviceClient}=await import('../virtual/device-client.mjs');
 const f=await mounted(t),client=createDeviceClient();await f.nav('Control');
 const field=label=>tree(f.$('surface')).find(n=>n.attrs['aria-label']===label);
 for(const [label,value] of [['Local adapter label','Test local device'],['Local adapter public key',client.publicKey]]){const input=field(label);assert.ok(input);input.value=value;input.oninput()}
 await f.click('Pair local read-only adapter');
 assert.match(f.$('surface').textContent,/AWAITING_KEY_PROOF/);
 const grant=JSON.parse(field('Local device pairing grant').value);
 f.l.deviceStatus(client.status(grant,1));await f.refresh();
 assert.match(f.$('surface').textContent,/KEY_VERIFIED/);
 await f.click('Revoke local adapter');assert.equal(field('Local device pairing grant'),undefined);
 assert.match(f.$('surface').textContent,/No active local adapter sessions/);
 await f.connect(f.viewer);await f.nav('Control');
 assert.equal(field('Local adapter public key'),undefined);assert.doesNotMatch(f.$('surface').textContent,/Test local device/);
});
test('Rev30 encrypted recovery UI round trip and viewer isolation',async t=>{
 const f=await mounted(t);f.c('note','saveNote',{objectId:'n',text:'unique encrypted recovery हिंदी اردو'});await f.refresh();await f.nav('Nexus');
 const field=name=>{const x=tree(f.$('surface')).find(n=>n.attrs['aria-label']===name);assert.ok(x,name+' missing');return x};
 const password='test-only robust phrase 123';
 field('Recovery passphrase').value=password;await f.click('Create encrypted recovery');
 const envelope=field('Encrypted recovery export').value;assert.ok(envelope.includes('AYAT_ENCRYPTED_RECOVERY_1'));assert.ok(!envelope.includes('unique encrypted recovery'));assert.ok(!envelope.includes(password));assert.equal(field('Recovery passphrase').value,'');
 field('Paste encrypted recovery').value=envelope;field('Paste encrypted recovery').oninput();field('Recovery passphrase').value=password;await f.click('Restore encrypted as new records');
 assert.equal(f.l.objects(f.owner).filter(o=>o.type==='note').length,2);assert.equal(field('Recovery passphrase').value,'');
 await f.connect(f.viewer);assert.ok(!tree(f.$('surface')).some(n=>n.attrs['aria-label']==='Encrypted recovery export'));
});
test('Rev30 leaving Nexus fences a delayed encrypted export',async t=>{
 let complete,started;const ready=new Promise(r=>started=r);
 const f=await mounted(t,null,null,undefined,null,undefined,{encryptRecovery:()=>{started();return new Promise(r=>complete=r)}});
 f.c('note','saveNote',{objectId:'n',text:'private synthetic recovery'});await f.refresh();await f.nav('Nexus');
 const field=name=>tree(f.$('surface')).find(n=>n.attrs['aria-label']===name);
 field('Recovery passphrase').value='test-only recovery phrase';
 const pending=f.click('Create encrypted recovery');await ready;await f.nav('Control');complete({format:'stale envelope'});await pending;await f.nav('Nexus');
 assert.equal(field('Encrypted recovery export').value,'');assert.equal(field('Recovery passphrase').value,'');
});
