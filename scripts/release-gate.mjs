import {spawnSync} from 'node:child_process';
import {mkdirSync,writeFileSync,readFileSync,renameSync,openSync,closeSync,unlinkSync,lstatSync} from 'node:fs';
import {randomUUID} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {join} from 'node:path';
import {POLICY,PASS,hash,cycleCount,requiredTests,testFiles,sourceFingerprint,verifyStructuredRun,verifyLedgerOutput,checkLatest,requireCondition} from './gate-policy.mjs';
const root=fileURLToPath(new URL('../',import.meta.url)),base=join(root,'docs','gate'),mode=process.argv[2]??'run';
const env={...process.env};for(const k of ['NODE_OPTIONS','NODE_PATH','NODE_TEST_CONTEXT','NODE_V8_COVERAGE','PYTHONPATH','PYTHONHOME'])delete env[k];
function execute(cmd,args){return spawnSync(cmd,args,{cwd:root,env,encoding:'utf8',timeout:60000,maxBuffer:16*1024*1024,windowsHide:true})}
function atomic(path,data){const tmp=path+'.'+randomUUID()+'.tmp';writeFileSync(tmp,JSON.stringify(data,null,2)+'\n',{mode:0o600,flag:'wx'});renameSync(tmp,path)}
function successful(r,label){requireCondition(r.status===0&&!r.error&&!r.signal,label+' failed/timed out');return r}
function ledger(){let r=execute('python3',['-B','catalog/build_ledger.py','--verify-only']);if(r.error?.code==='ENOENT')r=execute('python',['-B','catalog/build_ledger.py','--verify-only']);return r}
function run(){
 const requested=cycleCount(process.argv[3]??5);requireCondition(process.argv.length<=4,'unexpected arguments');
 requireCondition(Number(process.versions.node.split('.')[0])===24&&Number(process.versions.node.split('.')[1])>=24,'release gate requires Node 24.24.x or later Node 24');
 mkdirSync(join(base,'runs'),{recursive:true,mode:0o700});requireCondition(!lstatSync(base).isSymbolicLink()&&!lstatSync(join(base,'runs')).isSymbolicLink(),'gate directory symlink denied');
 const lock=join(base,'active.lock'),id=randomUUID(),runDir=join(base,'runs',id),latest=join(base,'latest.json');
 let fd;try{fd=openSync(lock,'wx',0o600)}catch{throw Error('another gate is running or lock requires manual review')}
 const receipt={policy:POLICY,runId:id,status:'RUNNING',startedAt:new Date().toISOString(),requestedCycles:requested,node:process.version,platform:process.platform,productionAuthorized:false,productionCertified:0,productionCases:107,cycles:[],totalExecutions:0};
 try{
  writeFileSync(fd,JSON.stringify({pid:process.pid,runId:id}));closeSync(fd);fd=undefined;
  mkdirSync(runDir,{mode:0o700});atomic(latest,{runId:id,status:'RUNNING'});atomic(join(runDir,'receipt.json'),receipt);
  const required=requiredTests(root),files=testFiles(root),fingerprint=sourceFingerprint(root);
  receipt.sourceDigest=fingerprint.digest;receipt.sourceFileCount=fingerprint.fileCount;receipt.requiredTests=required.length;
  const l=ledger(),ledgerFile=join(runDir,'ledger.txt');writeFileSync(ledgerFile,(l.stdout??'')+(l.stderr??''),{mode:0o600});
  successful(l,'acceptance ledger');
  const lb=readFileSync(join(root,'catalog','rev12-ledger.json'));verifyLedgerOutput(l.stdout,lb);
  receipt.ledgerHash=hash(readFileSync(ledgerFile));receipt.ledgerDigest=hash(lb);
  let allKeys=null;
  for(let i=1;i<=requested;i++){
   const file='cycle-'+String(i).padStart(2,'0')+'.ndjson',stderr=file+'.stderr';
   const r=execute(process.execPath,['--test','--test-reporter=./scripts/gate-reporter.mjs',...files]);
   const out=r.stdout??'',err=r.stderr??'';writeFileSync(join(runDir,file),out,{mode:0o600});writeFileSync(join(runDir,stderr),err,{mode:0o600});
   const c={index:i,file,stderr,hash:hash(out),stderrHash:hash(err),exitCode:r.status,signal:r.signal??null};receipt.cycles.push(c);
   atomic(join(runDir,'receipt.json'),receipt);successful(r,'test cycle '+i);
   const result=verifyStructuredRun(out,required);requireCondition(!allKeys||JSON.stringify(allKeys)===JSON.stringify(result.keys),'case inventory changed between cycles');
   allKeys=result.keys;c.passed=result.passed;receipt.testsPerCycle=result.passed;receipt.totalExecutions+=result.passed;
   requireCondition(sourceFingerprint(root).digest===fingerprint.digest,'source changed during test; run invalidated');
   atomic(join(runDir,'receipt.json'),receipt);console.log('Gate cycle '+i+'/'+requested+': '+result.passed+'/'+result.passed+' passed');
  }
  receipt.status=PASS;receipt.completedAt=new Date().toISOString();atomic(join(runDir,'receipt.json'),receipt);
  atomic(latest,{runId:id,status:PASS,receiptHash:hash(readFileSync(join(runDir,'receipt.json')))});
  console.log(PASS+': '+receipt.totalExecutions+' executions. Production blocked (0/107).');
 }catch(e){
  receipt.status='BLOCKED';receipt.reason=String(e.message??e);receipt.completedAt=new Date().toISOString();
  try{atomic(join(runDir,'receipt.json'),receipt);atomic(latest,{runId:id,status:'BLOCKED',receiptHash:hash(readFileSync(join(runDir,'receipt.json')))});}catch{}
  throw e;
 }finally{if(fd!==undefined)closeSync(fd);unlinkSync(lock)}
 return checkLatest(root);
}
try{
 if(mode==='production'){console.error('BLOCKED: this virtual-only package cannot authorize production release. 0/107 certified.');process.exitCode=2}
 else if(mode==='run'){run()}
 else if(mode==='check'&&process.argv.length===3){const r=checkLatest(root);console.log(PASS+' evidence verified: '+r.testsPerCycle+' tests × '+r.requestedCycles+' cycles. Production blocked.')}
 else throw Error('Use run [5–10], check, or production');
}catch(e){console.error('BLOCKED: '+e.message);process.exitCode=1}
