// Explicit owner-authorized OpenAI-compatible loopback router adapter.
// No provider API credential storage, downloads, remote URL input or automatic retry.
import {request} from 'node:http';
const fail=(code,message)=>Object.assign(Error(message),{code});
const need=(v,c,m)=>{if(!v)throw fail(c,m)};
export const routableModel=id=>typeof id==='string'&&/^[A-Za-z0-9][A-Za-z0-9._:/@+\-]{0,159}$/.test(id);
export function routerConfig(port,key){
 need(Number.isInteger(port)&&port>=1024&&port<=65535,400,'Enter a numeric loopback router port (1024–65535).');
 need(typeof key==='string'&&key.length>=1&&key.length<=512&&/^[\x21-\x7e]+$/.test(key),400,'Enter the router-issued client key, without spaces.');
 return Object.freeze({port,key,mode:'online-router'});
}
function jsonRequest(config,path,body,signal,timeoutMs,limit){
 if(signal?.aborted)return Promise.reject(fail(409,'Router request cancelled.'));
 return new Promise((resolve,reject)=>{
  let done=false,timer,req,res;
  const finish=(err,out)=>{if(done)return;done=true;clearTimeout(timer);signal?.removeEventListener('abort',cancel);if(err){res?.destroy();req?.destroy();reject(err)}else resolve(out)};
  const cancel=()=>finish(fail(409,'Router request cancelled.'));
  try{
   const bytes=body===null?null:Buffer.from(JSON.stringify(body));
   req=request({hostname:'127.0.0.1',port:config.port,path,method:bytes?'POST':'GET',agent:false,headers:{Authorization:'Bearer '+config.key,Accept:'application/json',...(bytes?{'Content-Type':'application/json','Content-Length':bytes.length}:{})}},r=>{
    res=r;if(r.statusCode!==200){const c=r.statusCode===401||r.statusCode===403?403:r.statusCode===429?429:502;finish(fail(c,c===403?'Router rejected the client key or scope.':c===429?'Router quota or rate limit reached. No retry.':'Router returned an unsuccessful response. No fallback.'));return}
    if(String(r.headers['content-type']??'').split(';')[0].trim().toLowerCase()!=='application/json'||Number(r.headers['content-length']??0)>limit){finish(fail(502,'Router response is not bounded JSON.'));return}
    let size=0;const chunks=[];r.on('data',b=>{size+=b.length;if(size>limit)finish(fail(502,'Router response exceeded its size limit.'));else chunks.push(b)});
    r.on('end',()=>{if(done)return;try{finish(null,JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks))))}catch{finish(fail(502,'Router returned invalid JSON.'))}});
    r.on('error',()=>finish(fail(502,'Router response interrupted.')));r.on('aborted',()=>finish(fail(502,'Router response interrupted.')))
   });
   req.on('error',()=>finish(fail(502,'Router unavailable on the configured local port.')));
   timer=setTimeout(()=>finish(fail(504,'Router request timed out. No automatic retry.')),timeoutMs);
   signal?.addEventListener('abort',cancel,{once:true});if(signal?.aborted){cancel();return}req.end(bytes??undefined)
  }catch{finish(fail(502,'Router request could not start.'))}
 })
}
export async function discoverRouter(config,signal){
 const x=await jsonRequest(config,'/v1/models',null,signal,8000,512*1024);
 need(Array.isArray(x?.data)&&x.data.length>0&&x.data.length<=3000,502,'Router returned an invalid or oversized model catalog.');
 const ids=[...new Set(x.data.map(m=>m?.id).filter(routableModel))].filter(id=>!id.includes(config.key));
 need(ids.length>0&&ids.length<=1500,502,'No compatible bounded model IDs were returned.');
 return ids.sort((a,b)=>a.localeCompare(b));
}
export async function routerInfer(config,text,signal){
 const prompt={model:config.model,stream:false,max_tokens:256,temperature:0.4,messages:[
 {role:'system',content:'You are AYAT, Tarik’s warm, respectful personal assistant. Match the user’s Hindi, Urdu, Hinglish or English. Be conversational and concise, especially for speech. Do not claim to execute tools, browse, access accounts, remember private records, or perform real-world actions. Explain limitations honestly.'},
 {role:'user',content:text}]};
 const x=await jsonRequest(config,'/v1/chat/completions',prompt,signal,20000,32768);
 const c=x?.choices?.[0],m=c?.message;
 need(Array.isArray(x?.choices)&&x.choices.length===1&&['stop','length'].includes(c?.finish_reason)&&m?.role==='assistant'&&typeof m.content==='string'&&m.content.trim().length>0&&m.content.length<=8000&&!m.tool_calls&&!m.function_call,502,'Router did not return a bounded text-only completion.');
 // A routed combo may report its upstream model rather than the requested alias.
 // This is metadata, not proof of route identity. Never expose the router key.
 const reported=routableModel(x.model)&&!x.model.includes(config.key)?x.model:null;
 need(!m.content.includes(config.key),502,'Router response contained the client key; output discarded.');
 return {answer:m.content.trim(),truncated:c.finish_reason==='length',modelAlias:config.model,reportedModel:reported,source:'OWNER_CONFIGURED_ONLINE_ROUTER',modelIdentityVerified:false,productionCertified:false};
}
