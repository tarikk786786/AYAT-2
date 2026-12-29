import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,existsSync,symlinkSync,readdirSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createHash} from 'node:crypto';
import {validatePinSet,verifyRuntime,verifyRouter,installBundle,launchPlan,launchers} from '../installer/portable.mjs';
const digest=x=>createHash('sha256').update(x).digest('hex');
const temp=t=>{const root=mkdtempSync(join(tmpdir(),'ayat-complete-'));t.after(()=>rmSync(root,{recursive:true,force:true}));return root};
function mockRuntime(root){
 const files=['node/node.exe','whisper/whisper-cli.exe','models/ggml-base.bin'].map(path=>({path,bytes:Buffer.byteLength(path),sha256:digest(path)}));
 for(const f of files){const p=join(root,...f.path.split('/'));mkdirSync(join(p,'..'),{recursive:true});writeFileSync(p,f.path)}
 return {schema:1,target:'win32-x64',speechOnly:true,files}
}
test('Rev24 runtime pins contain actual publisher-derived Windows CPU files, one STT weight and notices only',()=>{
 const m=JSON.parse(readFileSync(new URL('../installer/runtime-pins.json',import.meta.url)));
 const files=validatePinSet(m);assert.equal(files.length,19);assert.ok(files.reduce((n,f)=>n+f.bytes,0)>235000000);
 assert.equal(files.find(f=>f.path==='models/ggml-base.bin').sha256,'60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe');
 assert.ok(files.some(f=>f.path==='licenses/Node-LICENSE.txt'));assert.ok(files.some(f=>f.path==='licenses/Whisper-LICENSE.txt'));
 assert.ok(m.assets.every(a=>/^[a-f0-9]{64}$/.test(a.sha256)&&a.source.startsWith('https://')));
 assert.ok(files.every(f=>!/llama|parakeet|qwen|server\.exe/i.test(f.path)));
});
test('Rev24 runtime verification admits exact fixture, rejects changed equal-length bytes and extra files',async t=>{
 const root=temp(t),m=mockRuntime(root);assert.deepEqual(await verifyRuntime(root,m),{files:3,bytes:m.files.reduce((n,f)=>n+f.bytes,0)});
 const node=join(root,'node','node.exe');writeFileSync(node,'x'.repeat(m.files[0].bytes));await assert.rejects(verifyRuntime(root,m),/checksum mismatch/);
 writeFileSync(node,m.files[0].path);writeFileSync(join(root,'unexpected.exe'),'x');await assert.rejects(verifyRuntime(root,m),/unexpected files/);
});
test('Rev24 runtime verification rejects missing model, duplicate case, traversal and linked payload',async t=>{
 const root=temp(t),m=mockRuntime(root);
 assert.throws(()=>validatePinSet({...m,files:m.files.slice(0,2)}),/mandatory/);
 assert.throws(()=>validatePinSet({...m,files:[...m.files,{...m.files[0],path:'node/NODE.EXE'}]}),/Duplicate/);
 assert.throws(()=>validatePinSet({...m,files:[...m.files,{...m.files[0],path:'node/../evil.exe'}]}),/Invalid/);
 const p=join(root,'node','node.exe');rmSync(p);await assert.rejects(verifyRuntime(root,m),/incomplete/);
 if(process.platform!=='win32'){symlinkSync(join(root,'models','ggml-base.bin'),p);await assert.rejects(verifyRuntime(root,m),/links/)}
});
function mockPackage(root,label='bundle'){
 const p=join(root,label);mkdirSync(p);mkdirSync(join(p,'app'));mkdirSync(join(p,'runtime'));mkdirSync(join(p,'router'));writeFileSync(join(p,'app','identity'),label);writeFileSync(join(p,'runtime','payload'),'fixture');
 for(const f of launchers)writeFileSync(join(p,f),f);return p
}
const mockVerify=async p=>({sourceDigest:readFileSync(join(p,'app','identity'),'utf8')});
test('Rev24 staged installation copies only package files, reuses equal version, preserves existing projects and private workspace',async t=>{
 const root=temp(t),s=mockPackage(root),base=join(root,'AYAT','Apps'),workspace=join(root,'AYAT','CompleteWorkspace');
 mkdirSync(workspace,{recursive:true});writeFileSync(join(workspace,'journal'),'private');
 writeFileSync(join(s,'unrelated-secret'),'not copied');const a=await installBundle(s,base,mockVerify);assert.equal(a.reused,false);
 assert.equal(readFileSync(join(a.path,'runtime','payload'),'utf8'),'fixture');assert.equal(existsSync(join(a.path,'unrelated-secret')),false);
 assert.equal(readFileSync(join(workspace,'journal'),'utf8'),'private');assert.equal((await installBundle(s,base,mockVerify)).reused,true);
 const other=mockPackage(root,'other');await assert.rejects(installBundle(other,base,mockVerify),/different/);
 assert.equal(readFileSync(join(a.path,'app','identity'),'utf8'),'bundle');
});
test('Rev24 failed stage is never committed and existing unrelated app data is not deleted',async t=>{
 const root=temp(t),s=mockPackage(root),base=join(root,'Apps');mkdirSync(base);mkdirSync(join(base,'OldAYAT'));
 const verify=async p=>{if(p.includes('.Rev24-stage-'))throw Error('staged verification error');return mockVerify(p)};
 await assert.rejects(installBundle(s,base,verify),/staged verification error/);
 assert.deepEqual(readdirSync(base),['OldAYAT']);assert.equal(existsSync(join(base,'Rev24')),false);
 await assert.rejects(installBundle(s,join(s,'Apps'),mockVerify),/outside/);
});
test('Rev24 installed launcher always passes exact bundled speech paths and separate data cwd; text mode never starts an offline model',()=>{
 const root=join('space path','AYAT'),work=join('personal','workspace'),sys=join('System root','Windows');
 const plan=launchPlan(root,work,sys);
 assert.equal(plan.command,join(root,'runtime','node','node.exe'));assert.equal(plan.cwd,work);
 assert.deepEqual(plan.args,[join(root,'app','virtual','main.mjs'),'--desktop','--owner-local-stt',join(root,'runtime','whisper','whisper-cli.exe'),join(root,'runtime','models','ggml-base.bin'),'--owner-local-vad',join(root,'runtime','models','ggml-silero-v6.2.0.bin'),'--owner-windows-tts',join(sys,'System32','WindowsPowerShell','v1.0','powershell.exe')]);
 assert.deepEqual(launchPlan(root,work,sys,{textOnly:true}).args,[plan.args[0],'--desktop']);
});
test('Rev24 complete Windows package launches bundled Node directly and installs normal-user version only with explicit confirmation',()=>{
 const read=f=>readFileSync(new URL('../installer/'+f,import.meta.url),'utf8');
 const installer=read('Install-AYAT.cmd'),start=read('Start-AYAT.cmd'),helper=read('windows-setup.ps1');
 assert.match(installer,/choice \/C YN/);assert.match(installer,/runtime\\node\\node\.exe/);assert.match(installer,/portable\.mjs" install/);
 assert.match(start,/portable\.mjs" start/);assert.match(helper,/Administrator/);assert.match(helper,/Existing AYAT Next Rev24 shortcut preserved/);
 for(const file of ['Install-AYAT.cmd','Start-AYAT.cmd','Start-AYAT-Text.cmd','Check-AYAT.cmd','windows-setup.ps1'])assert.doesNotMatch(read(file),/ExecutionPolicy\s+Bypass|--owner-local-inference|npm install|curl\.exe/i);
});

test('Rev24 separately bundled router has fixed publisher executable, exact checksum validation and an independent owner launch',async t=>{
 const dir=temp(t),m=JSON.parse(readFileSync(new URL('../installer/router-pins.json',import.meta.url)));
 assert.equal(m.version,'3.8.56');assert.equal(m.files.find(f=>f.path.endsWith('.exe')).bytes,258661757);
 const fake={...m,files:m.files.map(f=>({...f,bytes:Buffer.byteLength(f.path),sha256:digest(f.path)}))};
 for(const f of fake.files)writeFileSync(join(dir,f.path),f.path);
 assert.equal((await verifyRouter(dir,fake)).routerVersion,'3.8.56');
 writeFileSync(join(dir,'OmniRoute.3.8.56.exe'),'changed');await assert.rejects(verifyRouter(dir,fake),/checksum\/size/);
 const start=readFileSync(new URL('../installer/Start-AYAT-Router.cmd',import.meta.url),'utf8');
 assert.match(start,/choice \/C YN/);assert.match(start,/portable\.mjs" router/);
 const normal=readFileSync(new URL('../installer/Start-AYAT.cmd',import.meta.url),'utf8');assert.doesNotMatch(normal,/portable\.mjs" router/);
});

test('Rev25 installer preserves Rev24 and stages the repaired revision separately',async t=>{
 const root=temp(t),old=mockPackage(root),base=join(root,'Apps'),r24=await installBundle(old,base,mockVerify),next=mockPackage(root,'rev25');
 const r25=await installBundle(next,base,mockVerify,'Rev25');assert.notEqual(r24.path,r25.path);assert.equal(readFileSync(join(r24.path,'app','identity'),'utf8'),'bundle');assert.equal(readFileSync(join(r25.path,'app','identity'),'utf8'),'rev25');assert.equal((await installBundle(next,base,mockVerify,'Rev25')).reused,true);
 await assert.rejects(installBundle(next,base,mockVerify,'../escape'),/Unsupported installation version/)
});

test('Rev26 installer keeps both earlier revisions untouched and reuses only the exact new revision',async t=>{
 const root=temp(t),base=join(root,'Apps'),p24=mockPackage(root),p25=mockPackage(root,'rev25'),p26=mockPackage(root,'rev26');
 const r24=await installBundle(p24,base,mockVerify,'Rev24'),r25=await installBundle(p25,base,mockVerify,'Rev25'),r26=await installBundle(p26,base,mockVerify,'Rev26');
 assert.equal(new Set([r24.path,r25.path,r26.path]).size,3);
 for(const [r,name] of [[r24,'bundle'],[r25,'rev25'],[r26,'rev26']])assert.equal(readFileSync(join(r.path,'app','identity'),'utf8'),name);
 assert.equal((await installBundle(p26,base,mockVerify,'Rev26')).reused,true);
});

test('Rev27 versioned installer preserves every previous revision and the Check command returns the diagnostic result',async t=>{
 const root=temp(t),base=join(root,'Apps');
 for(const [i,version] of ['Rev24','Rev25','Rev26','Rev27'].entries()){
  const source=mockPackage(root,'bundle'+i);
  const result=await installBundle(source,base,mockVerify,version);
  assert.equal((await installBundle(source,base,mockVerify,version)).reused,true);
  assert.equal(readFileSync(join(result.path,'app','identity'),'utf8'),'bundle'+i)
 }
 for(const [i,v] of ['Rev24','Rev25','Rev26','Rev27'].entries())assert.equal(readFileSync(join(base,v,'app','identity'),'utf8'),'bundle'+i);
 const command=readFileSync(new URL('../installer/Check-AYAT.cmd',import.meta.url),'utf8');
 assert.match(command,/set "AYAT_CHECK_RESULT=%ERRORLEVEL%"/);assert.match(command,/exit \/b %AYAT_CHECK_RESULT%/);
});

test('Rev28 model allowance permits only the declared Silero VAD and its notice alongside multilingual STT',()=>{
 const m=JSON.parse(readFileSync(new URL('../installer/runtime-pins.json',import.meta.url)));
 assert.equal(m.vadModel,'models/ggml-silero-v6.2.0.bin');assert.equal(m.files.find(f=>f.path===m.vadModel).sha256,'2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987');
 assert.throws(()=>validatePinSet({...m,files:m.files.filter(f=>f.path!=='licenses/Silero-LICENSE.txt')}),/VAD/);
 assert.throws(()=>validatePinSet({...m,vadModel:undefined}),/VAD/);
 assert.throws(()=>validatePinSet({...m,files:[...m.files,{...m.files[0],path:'models/chat-llm.bin'}]}),/Unexpected model/);
});
test('Rev28 installs separately and keeps the prior release intact',async t=>{
 const root=temp(t),base=join(root,'Apps'),old=mockPackage(root),newer=mockPackage(root,'rev28');
 const a=await installBundle(old,base,mockVerify,'Rev27'),b=await installBundle(newer,base,mockVerify,'Rev28');
 assert.notEqual(a.path,b.path);assert.equal(readFileSync(join(a.path,'app','identity'),'utf8'),'bundle');
 assert.equal((await installBundle(newer,base,mockVerify,'Rev28')).reused,true)
});
test('Rev29 installer retains Rev28 and refuses replacement of a different Rev29 bundle',async t=>{
 const root=temp(t),base=join(root,'Apps'),old=mockPackage(root,'rev28'),next=mockPackage(root,'rev29'),rogue=mockPackage(root,'different');
 const prior=await installBundle(old,base,mockVerify,'Rev28'),current=await installBundle(next,base,mockVerify,'Rev29');
 assert.notEqual(prior.path,current.path);assert.equal((await installBundle(next,base,mockVerify,'Rev29')).reused,true);
 await assert.rejects(installBundle(rogue,base,mockVerify,'Rev29'),/no overwrite/);
 assert.equal(readFileSync(join(prior.path,'app','identity'),'utf8'),'rev28');
});
test('Rev30 installer preserves Rev29 and rejects replacement of Rev30',async t=>{
 const root=temp(t),base=join(root,'Apps'),old=mockPackage(root,'rev29'),next=mockPackage(root,'rev30'),rogue=mockPackage(root,'wrong');
 const prior=await installBundle(old,base,mockVerify,'Rev29'),current=await installBundle(next,base,mockVerify,'Rev30');
 assert.notEqual(prior.path,current.path);assert.equal((await installBundle(next,base,mockVerify,'Rev30')).reused,true);
 await assert.rejects(installBundle(rogue,base,mockVerify,'Rev30'),/no overwrite/);
 assert.equal(readFileSync(join(prior.path,'app','identity'),'utf8'),'rev29');
});
