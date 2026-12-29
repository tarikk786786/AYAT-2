import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,mkdirSync,writeFileSync,readFileSync,symlinkSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {spawnSync} from 'node:child_process';
import {POLICY,PASS,hash,cycleCount,sourceFingerprint,verifyStructuredRun,verifyLedgerOutput,checkLatest,requiredTests,testFiles} from '../scripts/gate-policy.mjs';

const root=fileURLToPath(new URL('../',import.meta.url)),required=[{file:'tests/virtual.test.mjs',name:'original A'},{file:'tests/virtual.test.mjs',name:'original B'}];
const event=c=>({kind:'case',status:'PASS',...c,category:'test',skip:false,todo:false,durationMs:1,error:null});
const summary=n=>({kind:'summary',success:true,counts:{tests:n,passed:n,failed:0,cancelled:0,skipped:0,todo:0}});
const serialize=rows=>rows.map(x=>JSON.stringify(x)).join('\n')+'\n';
const good=()=>[...required.map(event),summary(required.length)];
function isolated(t){
 const p=mkdtempSync(join(tmpdir(),'ayat-gate-tests-'));t.after(()=>rmSync(p,{recursive:true,force:true}));return p;
}
test('G01 exact inventory passes structured reporter; an additional passing case is accepted',()=>{
 let result=verifyStructuredRun(serialize(good()),required);assert.equal(result.passed,2);
 const third={file:'tests/recheck.test.mjs',name:'new passing case'};
 result=verifyStructuredRun(serialize([...required.map(event),event(third),summary(3)]),required);assert.equal(result.passed,3);
});
test('G02 skipped, TODO, cancelled, failed and invalid summary each block the gate',()=>{
 for(const key of ['skipped','todo','cancelled','failed']){const rows=good();rows.at(-1).counts[key]=1;assert.throws(()=>verifyStructuredRun(serialize(rows),required),/failed, skipped/)}
 for(const key of ['skip','todo']){const rows=good();rows[0][key]=true;assert.throws(()=>verifyStructuredRun(serialize(rows),required),/non-passing/)}
 const rows=good();rows[0].status='FAIL';assert.throws(()=>verifyStructuredRun(serialize(rows),required),/non-passing/);
});
test('G03 absent required test cannot be replaced by another passing test of equal count',()=>{
 const rows=good();rows[0].name='substitute';assert.throws(()=>verifyStructuredRun(serialize(rows),required),/required test missing/);
});
test('G04 duplicated results, truncated or multiple summaries and malformed JSON fail closed',()=>{
 const rows=good();rows[1]={...rows[0]};assert.throws(()=>verifyStructuredRun(serialize(rows),required),/duplicate/);
 assert.throws(()=>verifyStructuredRun(serialize(good().slice(0,-1)),required),/incomplete/);
 assert.throws(()=>verifyStructuredRun(serialize([...good(),summary(2)]),required),/incomplete/);
 assert.throws(()=>verifyStructuredRun('not json',required));
});
test('G05 release requires 5–10 cycles; invalid values fail without bypass',()=>{
 for(const n of [0,1,4,11,5.5,NaN,'abc'])assert.throws(()=>cycleCount(n),/5–10/);
 assert.equal(cycleCount(5),5);assert.equal(cycleCount(10),10);
});
test('G06 source digest changes for edited, new or removed source; evidence directory does not pollute digest',t=>{
 const p=isolated(t);mkdirSync(join(p,'docs','gate'),{recursive:true});writeFileSync(join(p,'app.mjs'),'export const sample=1');
 const before=sourceFingerprint(p).digest;writeFileSync(join(p,'docs','gate','receipt.json'),'evidence');assert.equal(sourceFingerprint(p).digest,before);
 writeFileSync(join(p,'app.mjs'),'export const sample=2');assert.notEqual(sourceFingerprint(p).digest,before);
 writeFileSync(join(p,'app.mjs'),'export const sample=1');writeFileSync(join(p,'new.mjs'),'new');assert.notEqual(sourceFingerprint(p).digest,before);
 rmSync(join(p,'new.mjs'));assert.equal(sourceFingerprint(p).digest,before);
 rmSync(join(p,'app.mjs'));assert.notEqual(sourceFingerprint(p).digest,before);
});
test('G07 source symlink blocks fingerprinting on Linux',t=>{
 const p=isolated(t);writeFileSync(join(p,'target'),'x');
 if(process.platform==='win32'){assert.equal(sourceFingerprint(p).fileCount,1);return}
 symlinkSync(join(p,'target'),join(p,'link'));assert.throws(()=>sourceFingerprint(p),/symlink/);
});
test('G08 ledger proof requires exact mutation summary and matching digest; production promotion rejected',()=>{
 const bytes=readFileSync(join(root,'catalog','rev12-ledger.json'));
 const valid='PASS: exact Rev10 original entries preserved, 110 requirements, 125 controls, 32 proposals, 83 backend + 24 frontend acceptance cases, 14 workflows disabled, all phase dependencies retained.\nPASS: 10/10 ledger mutations rejected; production certified 0/107.\nSHA256 '+hash(bytes);
 assert.equal(verifyLedgerOutput(valid,bytes),107);
 assert.throws(()=>verifyLedgerOutput(valid.replace('10/10','9/10'),bytes),/mutation/);
 const mutated=JSON.parse(bytes);mutated.main_release_authorized=true;const changed=Buffer.from(JSON.stringify(mutated));
 assert.throws(()=>verifyLedgerOutput(valid,changed),/digest/);
 assert.throws(()=>verifyLedgerOutput(valid.replace(hash(bytes),hash(changed)),changed),/production/);
});
test('G09 active or blocked latest attempt cannot reuse an earlier success',t=>{
 const p=isolated(t),base=join(p,'docs','gate');mkdirSync(base,{recursive:true});
 writeFileSync(join(base,'latest.json'),JSON.stringify({status:'BLOCKED',runId:'00000000-0000-0000-0000-000000000000'}));
 assert.throws(()=>checkLatest(p),/latest attempt/);
 writeFileSync(join(base,'active.lock'),'test');assert.throws(()=>checkLatest(p),/running or abandoned/);
});
test('G10 real production command is blocked, including when given extra flags',()=>{
 const result=spawnSync(process.execPath,[join(root,'scripts','release-gate.mjs'),'production','--force'],{cwd:root,encoding:'utf8',timeout:4000});
 assert.equal(result.status,2);assert.match(result.stderr,/0\/107/);
});
test('G11 required inventory and discovery preserve all 65 previous distinct cases',()=>{
 const cases=requiredTests(root),files=testFiles(root);assert.ok(cases.length>=65);assert.equal(new Set(cases.map(c=>JSON.stringify([c.file,c.name]))).size,cases.length);
 for(const name of ['test/foundation.test.mjs','virtual/test.mjs','tests/virtual.test.mjs','tests/recheck.test.mjs','tests/launcher.test.mjs','tests/ui.test.mjs','tests/release-gate.test.mjs'])assert.ok(files.includes(name));
});
test('G12 actual structured reporter reports skipped case as non-passing release evidence',t=>{
 const p=isolated(t),fixture=join(p,'skip.test.mjs');writeFileSync(fixture,"import {test} from 'node:test';test('skip', {skip:true},()=>{});");
 const env={...process.env};delete env.NODE_TEST_CONTEXT;delete env.NODE_OPTIONS;const r=spawnSync(process.execPath,['--test','--test-reporter='+pathToFileURL(join(root,'scripts','gate-reporter.mjs')).href,fixture],{cwd:p,env,encoding:'utf8',timeout:5000});
 assert.equal(r.status,0);assert.throws(()=>verifyStructuredRun(r.stdout,[{name:'skip',file:'skip.test.mjs'}]),/failed, skipped/);
});
