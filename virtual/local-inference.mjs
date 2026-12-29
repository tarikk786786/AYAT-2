// Staging text transport ONLY. No tools, provider credentials, remote routings, or model downloads.
// Owner must supply an already-running, trusted, offline, single-model server.
import {request} from 'node:http';
const error=(code,message)=>Object.assign(Error(message),{code});
const check=(v,c,m)=>{if(!v)throw error(c,m)};
export function inferenceConfig(port,model,{timeoutMs=20000}={}){
 check(Number.isInteger(port)&&port>=1024&&port<=65535,400,'local inference port must be 1024–65535');
 check(typeof model==='string'&&/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(model),400,'explicit local model alias required');
 check(Number.isInteger(timeoutMs)&&timeoutMs>=50&&timeoutMs<=20000,400,'invalid inference timeout');
 return Object.freeze({port,model,timeoutMs})
}
export function parseLaunch(args){
 let id=null,config=null;
 for(let i=0;i<args.length;i++){
  if(args[i]==='--resume'&&!id&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(args[i+1]??'')){id=args[++i];continue}
  if(args[i]==='--owner-local-inference'&&!config&&/^[1-9][0-9]{3,4}$/.test(args[i+1]??'')){config=inferenceConfig(Number(args[++i]),args[++i]);continue}
  throw error(400,'Use [--resume <session-id>] [--owner-local-inference <port> <model-alias>]')
 }
 return {id,config}
}
export function validatePrompt(text){
 check(typeof text==='string'&&text.trim()&&text.length<=2000&&!text.includes('\0'),400,'prompt must be 1–2000 characters');return text.trim()
}
export function requestBody(config,text){
 return {model:config.model,messages:[{role:'system',content:'You are AYAT, a local text-only staging assistant. Respond in the language of the user (Hindi, Urdu, Hinglish or English as appropriate). Be concise and honest. You cannot use tools, access accounts, read memory, browse, or perform external actions.'},{role:'user',content:validatePrompt(text)}],stream:false,max_tokens:256,temperature:0.3}
}
export function decodeCompletion(bytes,model){
 let x;try{x=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes))}catch{throw error(502,'local endpoint returned invalid JSON')}
 check(x&&x.model===model&&Array.isArray(x.choices)&&x.choices.length===1,502,'local endpoint returned mismatched model or schema');
 const c=x.choices[0],m=c?.message;
 check(['stop','length'].includes(c?.finish_reason)&&m?.role==='assistant'&&typeof m.content==='string'&&m.content.trim()&&m.content.length<=8000&&!m.tool_calls&&!m.function_call,502,'local endpoint did not return a bounded text-only response');
 return {answer:m.content.trim(),truncated:c.finish_reason==='length',modelAlias:model,source:'OWNER_CONFIGURED_LOOPBACK_ENDPOINT',modelIdentityVerified:false,productionCertified:false}
}
export async function infer(config,text,signal){
 const body=Buffer.from(JSON.stringify(requestBody(config,text)));
 if(signal?.aborted)throw error(409,'local inference cancelled');
 return await new Promise((resolve,reject)=>{
  let settled=false,timer,req,res;
  const finish=(err,value)=>{if(settled)return;settled=true;clearTimeout(timer);signal?.removeEventListener('abort',cancel);if(err){res?.destroy();req?.destroy();reject(err)}else resolve(value)};
  const cancel=()=>finish(error(409,'local inference cancelled'));
  try{
   req=request({hostname:'127.0.0.1',port:config.port,path:'/v1/chat/completions',method:'POST',agent:false,headers:{'Content-Type':'application/json','Content-Length':body.length,Accept:'application/json'}},response=>{
    res=response;
    if(res.statusCode!==200){finish(error(res.statusCode===429?429:502,'local endpoint rejected request; no fallback or retry'));return}
    if(String(res.headers['content-type']??'').split(';')[0].trim().toLowerCase()!=='application/json'){finish(error(502,'local endpoint response is not JSON'));return}
    if(Number(res.headers['content-length']??0)>32768){finish(error(502,'local endpoint response exceeded byte limit'));return}
    const chunks=[];let size=0;
    res.on('data',chunk=>{size+=chunk.length;if(size>32768){finish(error(502,'local endpoint response exceeded byte limit'));return}chunks.push(chunk)});
    res.on('end',()=>{if(settled)return;try{finish(null,decodeCompletion(Buffer.concat(chunks),config.model))}catch(e){finish(e)}});
    res.on('error',()=>finish(error(502,'local endpoint response interrupted')));
    res.on('aborted',()=>finish(error(502,'local endpoint response interrupted')))
   });
   req.on('error',()=>finish(error(502,'local endpoint unavailable; no fallback or retry')));
   timer=setTimeout(()=>finish(error(504,'local inference timed out; no retry')),config.timeoutMs);
   signal?.addEventListener('abort',cancel,{once:true});if(signal?.aborted){cancel();return}req.end(body)
  }catch{finish(error(502,'local endpoint unavailable; no fallback or retry'))}
 })
}
