// Local release-evidence policy. Not a production signing or trust boundary.
import {createHash} from 'node:crypto';
import {readdirSync,readFileSync,lstatSync,existsSync} from 'node:fs';
import {join,relative} from 'node:path';
export const POLICY='AYAT-VIRTUAL-GATE-1';
export const PASS='PASS_VIRTUAL_ONLY';
export const MIN_CYCLES=5,MAX_CYCLES=10;
export const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
export const validRunId=id=>typeof id==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(id);
export function requireCondition(ok,message){if(!ok)throw Error(message)}
export function cycleCount(x){const n=Number(x);requireCondition(Number.isInteger(n)&&n>=MIN_CYCLES&&n<=MAX_CYCLES,'release gate requires 5–10 complete cycles');return n}
export function caseKey(c){return JSON.stringify([c.file,c.name])}
export function readJson(path){return JSON.parse(readFileSync(path,'utf8'))}
export function readPlain(path){requireCondition(lstatSync(path).isFile()&&!lstatSync(path).isSymbolicLink(),'not a regular evidence file');return readFileSync(path)}
export function sourceFingerprint(root){
 const files=[];const excluded=new Set(['.git','docs/gate','docs/repeat','node_modules','.ayat-state','.ayat-virtual']);
 function walk(dir){for(const entry of readdirSync(dir,{withFileTypes:true})){
  const path=join(dir,entry.name),rel=relative(root,path).replaceAll('\\','/');
  if(excluded.has(rel)||entry.name==='__pycache__')continue;
  requireCondition(!entry.isSymbolicLink(),'source symlink denied: '+rel);
  if(entry.isDirectory())walk(path);
  else if(entry.isFile())files.push([rel,hash(readFileSync(path))]);
  else throw Error('unsupported source entry: '+rel);
 }}
 walk(root);files.sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0);
 return {digest:hash(JSON.stringify(files)),fileCount:files.length,files};
}
export function requiredTests(root){
 const baseline=readJson(join(root,'catalog','release-required-tests.json'));
 requireCondition(baseline.policy===POLICY&&Array.isArray(baseline.cases)&&baseline.cases.length>=65,'required test inventory missing or incomplete');
 const keys=baseline.cases.map(c=>{requireCondition(typeof c.name==='string'&&c.name.length>0&&typeof c.file==='string'&&/^(test|tests|virtual)\/[A-Za-z0-9_.-]+\.mjs$/.test(c.file),'invalid required test entry');return caseKey(c)});
 requireCondition(new Set(keys).size===keys.length,'duplicate required test inventory entry');
 return baseline.cases;
}
export function testFiles(root){
 const files=['test/foundation.test.mjs','virtual/test.mjs',...readdirSync(join(root,'tests')).filter(n=>n.endsWith('.test.mjs')).sort().map(n=>'tests/'+n)];
 for(const c of requiredTests(root))requireCondition(files.includes(c.file)&&existsSync(join(root,c.file)),'required suite missing: '+c.file);
 return files;
}
export function verifyStructuredRun(raw,required){
 requireCondition(typeof raw==='string'&&raw.trim().length>0,'missing structured test output');
 const rows=raw.trim().split(/\r?\n/).map(line=>JSON.parse(line));
 const summaries=rows.filter(r=>r.kind==='summary'),cases=rows.filter(r=>r.kind==='case');
 requireCondition(rows.length===cases.length+summaries.length&&summaries.length===1&&rows.at(-1).kind==='summary','invalid or incomplete test event stream');
 const s=summaries[0],n=s.counts;
 requireCondition(s.success===true&&n&&Number.isSafeInteger(n.tests)&&n.tests>=required.length&&n.passed===n.tests&&n.failed===0&&n.cancelled===0&&n.skipped===0&&n.todo===0,'test run failed, skipped, cancelled, TODO, or incomplete');
 requireCondition(cases.length===n.tests,'test result count mismatch');
 const keys=cases.map(c=>{requireCondition(c.status==='PASS'&&c.category==='test'&&c.skip===false&&c.todo===false&&typeof c.file==='string'&&typeof c.name==='string','non-passing test or invalid case');return caseKey(c)});
 const unique=new Set(keys);requireCondition(unique.size===keys.length,'duplicate test result');
 for(const c of required)requireCondition(unique.has(caseKey(c)),'required test missing: '+c.file+' :: '+c.name);
 return {passed:n.passed,keys:[...unique].sort()};
}
export function verifyLedgerOutput(text,ledgerBytes){
 requireCondition(text.includes('PASS: exact Rev10 original entries preserved, 110 requirements, 125 controls, 32 proposals, 83 backend + 24 frontend acceptance cases, 14 workflows disabled, all phase dependencies retained.'),'ledger validation summary missing');
 requireCondition(text.includes('PASS: 10/10 ledger mutations rejected; production certified 0/107.'),'ledger mutation gate incomplete');
 requireCondition(text.includes('SHA256 '+hash(ledgerBytes)),'ledger digest mismatch');
 const l=JSON.parse(ledgerBytes);
 requireCondition(l.main_release_authorized===false&&l.kind==='INTEGRATION_PLAN_ONLY'&&l.acceptance?.length===83&&l.frontend_acceptance?.length===24,'production gate state invalid');
 for(const c of [...l.acceptance,...l.frontend_acceptance])requireCondition(c.production_status==='NOT_VERIFIED'&&Array.isArray(c.production_evidence)&&c.production_evidence.length===0,'production certification forbidden in virtual gate');
 return 107;
}
export function checkLatest(root){
 const base=join(root,'docs','gate'),lock=join(base,'active.lock');
 requireCondition(!existsSync(lock),'gate running or abandoned lock; review before removing');
 const latestPath=join(base,'latest.json'),latestBytes=readPlain(latestPath),latest=JSON.parse(latestBytes);
 requireCondition(latest.status===PASS&&validRunId(latest.runId),'latest attempt did not pass');
 const dir=join(base,'runs',latest.runId);for(const p of [base,join(base,'runs'),dir])requireCondition(lstatSync(p).isDirectory()&&!lstatSync(p).isSymbolicLink(),'invalid evidence directory');const receiptBytes=readPlain(join(dir,'receipt.json')),r=JSON.parse(receiptBytes);
 requireCondition(hash(receiptBytes)===latest.receiptHash&&r.policy===POLICY&&r.runId===latest.runId&&r.status===PASS&&r.productionAuthorized===false&&r.productionCertified===0&&r.productionCases===107,'receipt invalid or outside virtual scope');
 const fingerprint=sourceFingerprint(root);
 requireCondition(r.sourceDigest===fingerprint.digest&&r.sourceFileCount===fingerprint.fileCount,'source changed since gate; rerun required');
 const required=requiredTests(root),n=cycleCount(r.requestedCycles);
 requireCondition(Array.isArray(r.cycles)&&r.cycles.length===n,'cycle evidence missing');
 let allKeys=null,total=0;
 for(let i=0;i<n;i++){
  const c=r.cycles[i],file='cycle-'+String(i+1).padStart(2,'0')+'.ndjson',stderr=file+'.stderr';
  requireCondition(c.index===i+1&&c.file===file&&c.stderr===stderr&&c.exitCode===0,'cycle sequence or exit invalid');
  const bytes=readPlain(join(dir,file)),err=readPlain(join(dir,stderr));
  requireCondition(hash(bytes)===c.hash&&hash(err)===c.stderrHash,'cycle evidence hash mismatch');
  const result=verifyStructuredRun(bytes.toString('utf8'),required);
  requireCondition(c.passed===result.passed&&(!allKeys||JSON.stringify(allKeys)===JSON.stringify(result.keys)),'cycle inventory drift');
  allKeys=result.keys;total+=result.passed;
 }
 requireCondition(total===r.totalExecutions&&r.testsPerCycle===allKeys.length,'execution count invalid');
 const ledgerLog=readPlain(join(dir,'ledger.txt')),ledgerBytes=readPlain(join(root,'catalog','rev12-ledger.json'));
 requireCondition(hash(ledgerLog)===r.ledgerHash&&hash(ledgerBytes)===r.ledgerDigest,'ledger artifact hash mismatch');
 verifyLedgerOutput(ledgerLog.toString('utf8'),ledgerBytes);
 requireCondition(!existsSync(lock)&&hash(readPlain(latestPath))===hash(latestBytes)&&sourceFingerprint(root).digest===fingerprint.digest,'gate or source changed during verification');
 return r;
}
