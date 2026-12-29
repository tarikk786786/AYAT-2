// Authenticated on-demand Python 3.12 worker client (ayat.worker.v1).
// One bounded request at a time, ephemeral HMAC-SHA256 key, stripped env, fail-closed.
import {spawn} from 'node:child_process';
import {createHmac,randomBytes,timingSafeEqual} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {existsSync,lstatSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {resolve} from 'node:path';

export const WORKER_PROTOCOL='ayat.worker.v1';
const MAX_FRAME_BYTES=64*1024;
const defaultWorker=fileURLToPath(new URL('../workers/ayat_worker.py',import.meta.url));
const allowedEnvKeys=new Set(['SYSTEMROOT','WINDIR','PATH','TEMP','TMP','HOME','USERPROFILE','LANG','LC_ALL']);

const fail=(code,message)=>Object.assign(Error(message),{code});
const canonical=obj=>{
 const sort=v=>{
  if(Array.isArray(v))return v.map(sort);
  if(v&&typeof v==='object'){
   const out={};for(const k of Object.keys(v).sort())out[k]=sort(v[k]);return out;
  }
  return v;
 };
 return Buffer.from(JSON.stringify(sort(obj)),'utf8');
};
const sign=(key,payload)=>createHmac('sha256',key).update(canonical(payload)).digest('hex');

function safeEnv(workerKeyHex){
 const env={};
 for(const [k,v] of Object.entries(process.env)){
  if(allowedEnvKeys.has(k.toUpperCase())&&typeof v==='string')env[k]=v;
 }
 env.PYTHONDONTWRITEBYTECODE='1';
 env.PYTHONUTF8='1';
 env.AYAT_WORKER_KEY=workerKeyHex;
 return env;
}

export function validateWorkerBinary(pythonBin,scriptPath=defaultWorker){
 if(typeof pythonBin!=='string'||!pythonBin.trim()||!existsSync(pythonBin))throw fail(400,'Explicit Python 3.12 executable required.');
 const ps=lstatSync(pythonBin);if(!ps.isFile()||ps.isSymbolicLink())throw fail(400,'Python executable must be a regular file.');
 const ss=lstatSync(scriptPath);if(!ss.isFile()||ss.isSymbolicLink())throw fail(400,'Worker script must be a regular file.');
 return Object.freeze({pythonBin:resolve(pythonBin),scriptPath:resolve(scriptPath)});
}

export async function callPythonWorker(config,op,args={},{signal,timeoutMs=5000}={}){
 if(signal?.aborted)throw fail(409,'Worker call cancelled.');
 if(!Number.isInteger(timeoutMs)||timeoutMs<100||timeoutMs>30000)throw fail(400,'Invalid worker timeout.');
 const checked=validateWorkerBinary(config.pythonBin,config.scriptPath??defaultWorker);
 const key=randomBytes(32),keyHex=key.toString('hex');
 const id=randomBytes(8).toString('hex'),nonce=randomBytes(16).toString('base64url');
 const payload={protocol:WORKER_PROTOCOL,id,nonce,op,args};
 const frame=JSON.stringify({payload,hmac:sign(key,payload)})+'\n';
 if(Buffer.byteLength(frame,'utf8')>MAX_FRAME_BYTES)throw fail(413,'Worker request exceeds 64 KiB.');

 return new Promise((resolvePromise,rejectPromise)=>{
  let done=false,child,timer,stdoutBuf='',stderrBytes=0;
  const finish=(err,out)=>{
   if(done)return;done=true;clearTimeout(timer);signal?.removeEventListener('abort',onAbort);
   try{if(child&&!child.killed)child.kill('SIGKILL')}catch{}
   key.fill(0);
   if(err)rejectPromise(err);else resolvePromise(out);
  };
  const onAbort=()=>finish(fail(409,'Worker call cancelled.'));
  try{
   child=spawn(checked.pythonBin,['-B','-u',checked.scriptPath],{
    cwd:tmpdir(),
    env:safeEnv(keyHex),
    stdio:['pipe','pipe','pipe'],
    shell:false,
    windowsHide:true
   });
   child.on('error',()=>finish(fail(502,'Python worker failed to start.')));
   child.stderr.on('data',b=>{stderrBytes+=b.length;if(stderrBytes>16384)finish(fail(502,'Worker stderr limit exceeded.'))});
   child.stdout.on('data',chunk=>{
    stdoutBuf+=chunk.toString('utf8');
    if(Buffer.byteLength(stdoutBuf,'utf8')>MAX_FRAME_BYTES)return finish(fail(502,'Worker response limit exceeded.'));
    const idx=stdoutBuf.indexOf('\n');
    if(idx===-1)return;
    const line=stdoutBuf.slice(0,idx).trim();
    try{
     const env=JSON.parse(line);
     if(!env||typeof env!=='object'||!env.payload||typeof env.hmac!=='string')throw Error('Invalid frame');
     const expected=Buffer.from(sign(key,env.payload),'hex');
     const actual=Buffer.from(env.hmac,'hex');
     if(expected.length!==actual.length||!timingSafeEqual(expected,actual))throw Error('Worker HMAC mismatch');
     if(env.payload.protocol!==WORKER_PROTOCOL||env.payload.id!==id||env.payload.nonce!==nonce)throw Error('Worker frame correlation mismatch');
     if(env.payload.ok!==true)return finish(fail(400,String(env.payload.error??'Worker request rejected.')));
     finish(null,env.payload.result);
    }catch(e){finish(fail(502,'Invalid worker response: '+String(e.message??e)))}
   });
   child.once('close',code=>{if(!done)finish(fail(502,'Worker exited without response (code '+code+').'))});
   signal?.addEventListener('abort',onAbort,{once:true});
   timer=setTimeout(()=>finish(fail(504,'Python worker timed out.')),timeoutMs);
   if(signal?.aborted)return onAbort();
   child.stdin.end(frame);
  }catch{finish(fail(502,'Unable to spawn Python worker.'))}
 });
}
