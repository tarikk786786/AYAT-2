// Owner-supplied local MCP stdio. Discovery by default; one explicitly
// allowlisted, owner-confirmed read-only call. No resources/read, sampling,
// elicitation, credential transfer or auto-install.
import {spawn} from 'node:child_process';
import {dirname} from 'node:path';
import {localFile,safeEnv} from '../host/probes.mjs';
const error=(code,message)=>Object.assign(Error(message),{code});
const check=(v,c,m)=>{if(!v)throw error(c,m)};
export const PROTOCOLS=Object.freeze(['2025-11-25','2026-07-28']);
const clientInfo={name:'AYAT staging MCP',version:'18.0'};
const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
export function mcpConfig(binary,entry,protocol,{timeoutMs=8000,readOnlyTool=null}={}){
 check(PROTOCOLS.includes(protocol)&&Number.isInteger(timeoutMs)&&timeoutMs>=50&&timeoutMs<=10000,400,'explicit supported MCP revision and bounded timeout required');
 check(readOnlyTool===null||(typeof readOnlyTool==='string'&&/^[A-Za-z0-9_.-]{1,128}$/.test(readOnlyTool)),400,'explicit valid read-only tool name required');
 try{return Object.freeze({readOnlyTool,binary:localFile(binary,{maxBytes:512*1024*1024}),entry:localFile(entry,{maxBytes:8*1024*1024}),protocol,timeoutMs})}catch{throw error(400,'trusted absolute MCP executable and local entry file required')}
}
export function mcpMeta(protocol){return {'io.modelcontextprotocol/protocolVersion':protocol,'io.modelcontextprotocol/clientCapabilities':{},'io.modelcontextprotocol/clientInfo':clientInfo}}
export function parseTools(result){
 check(object(result)&&Array.isArray(result.tools)&&result.tools.length<=50,502,'invalid MCP tool list');
 const names=result.tools.map(t=>{
  check(object(t)&&typeof t.name==='string'&&/^[A-Za-z0-9_.-]{1,128}$/.test(t.name)&&object(t.inputSchema)&&t.inputSchema.type==='object',502,'invalid MCP tool metadata');return t.name
 });
 check(new Set(names).size===names.length,502,'duplicate MCP tool name');
 check(result.nextCursor===undefined||(typeof result.nextCursor==='string'&&result.nextCursor.length>0&&result.nextCursor.length<=256),502,'invalid MCP cursor');
 return {names,nextCursor:result.nextCursor}
}
// Deliberately support only flat scalar objects and closed, simple schemas.
export function callArguments(value){
 check(object(value)&&Object.keys(value).length<=16,400,'flat JSON arguments required');
 const clean=Object.create(null);
 for(const k of Object.keys(value).sort()){
  const v=value[k];
  check(/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(k)&&!['constructor','prototype','__proto__'].includes(k),400,'unsafe argument key');
  check((typeof v==='string'&&v.length<=1024)||(typeof v==='number'&&Number.isFinite(v))||typeof v==='boolean',400,'only bounded scalar arguments allowed');
  clean[k]=v
 }
 check(Buffer.byteLength(JSON.stringify(clean))<=4096,400,'MCP arguments exceed limit');
 return Object.freeze(clean)
}
function validateReadOnly(tool,args){
 check(tool?.annotations?.readOnlyHint===true&&tool.annotations.destructiveHint===false,403,'tool must advertise read-only and non-destructive hints');
 const s=tool.inputSchema;
 check(s.type==='object'&&s.additionalProperties===false&&object(s.properties)&&Object.keys(s).every(k=>['type','properties','required','additionalProperties','description','title'].includes(k)),403,'only closed flat tool schemas are supported');
 const req=s.required??[];
 check(Array.isArray(req)&&req.every(k=>typeof k==='string'&&Object.hasOwn(s.properties,k)&&Object.hasOwn(args,k)),400,'required MCP arguments missing');
 for(const [k,v] of Object.entries(args)){
  const d=Object.hasOwn(s.properties,k)?s.properties[k]:null;
  check(object(d)&&Object.keys(d).every(k=>['type','description','title','minLength','maxLength','minimum','maximum','enum'].includes(k)),400,'unsupported or unknown MCP argument');
  check(['string','number','integer','boolean'].includes(d.type)&&(d.type==='integer'?Number.isSafeInteger(v):typeof v===d.type),400,'MCP argument type mismatch');
  check(d.minLength===undefined||(typeof v==='string'&&Number.isSafeInteger(d.minLength)&&v.length>=d.minLength),400,'MCP argument too short');
  check(d.maxLength===undefined||(typeof v==='string'&&Number.isSafeInteger(d.maxLength)&&v.length<=d.maxLength),400,'MCP argument too long');
  check(d.minimum===undefined||(typeof v==='number'&&Number.isFinite(d.minimum)&&v>=d.minimum),400,'MCP argument below minimum');
  check(d.maximum===undefined||(typeof v==='number'&&Number.isFinite(d.maximum)&&v<=d.maximum),400,'MCP argument above maximum');
  check(d.enum===undefined||(Array.isArray(d.enum)&&d.enum.includes(v)),400,'MCP argument outside enum')
 }
}
export function discoverMcp(config,signal){return mcpSession(config,signal,null)}
export function callMcp(config,signal,tool,args){
 check(config.readOnlyTool===tool&&typeof tool==='string',403,'tool is not explicitly allowlisted');
 return mcpSession(config,signal,{tool,args:callArguments(args)})
}
function mcpSession(config,signal,call){
 if(signal?.aborted)return Promise.reject(error(409,'MCP discovery cancelled'));
 return new Promise((resolve,reject)=>{
  let child,timer,settled=false,terminal=null,buffer=Buffer.alloc(0),total=0,stderr=0,pending=0,phase='probe',names=[],cursors=new Set(),pages=0,matched=null,callSent=false;
  const modern=config.protocol==='2026-07-28';
  const cancel=()=>finish(error(409,callSent?'MCP cancelled after dispatch; outcome unknown, never retry automatically':'MCP cancelled before dispatch'));
  function finish(err,out){
   if(settled)return;settled=true;terminal={err,out};clearTimeout(timer);signal?.removeEventListener('abort',cancel);
   if(child){try{child.stdin.end();child.kill('SIGKILL')}catch{}child.stdout.destroy();child.stderr.destroy()}else if(err)reject(err);else resolve(out)
  }
  const fail=()=>finish(error(502,callSent?'MCP response unavailable after dispatch; outcome unknown, never retry automatically':'local MCP discovery failed or incompatible protocol; no tool executed'));
  function send(method,params={},notification=false){
   if(settled)return;const m={jsonrpc:'2.0',method,...(!notification?{id:++pending}:{}),...(modern?{params:{...params,_meta:mcpMeta(config.protocol)}}:{params})};
   child.stdin.write(JSON.stringify(m)+'\n',e=>{if(e&&!settled)fail()})
  }
  function list(cursor){phase='list';pages++;send('tools/list',cursor?{cursor}:{})}
  function handle(line){
   if(settled)return;
   const m=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(line));
   check(object(m)&&m.jsonrpc==='2.0',502,'invalid MCP message');
   // Never answer server-initiated requests (sampling, elicitation, etc.).
   if(m.id===undefined&&typeof m.method==='string'&&m.method.startsWith('notifications/'))return;
   check(m.id===pending&&!m.method&&!m.error&&object(m.result),502,'MCP response mismatch');
   const x=m.result;
   if(phase==='probe'){
    if(modern)check(Array.isArray(x.supportedVersions)&&x.supportedVersions.includes(config.protocol)&&object(x.capabilities),502,'MCP protocol mismatch');
    else{check(x.protocolVersion===config.protocol&&object(x.capabilities)&&object(x.serverInfo),502,'MCP protocol mismatch');send('notifications/initialized',{},true)}
    if(!object(x.capabilities.tools)){if(call){finish(error(403,'server has no tools capability'));return}finish(null,{state:'NO_TOOLS_CAPABILITY',protocol:config.protocol,names:[],complete:true,toolExecution:false,productionCertified:false});return}
    list();return
   }
   if(phase==='call'){
    check(!modern||x.resultType==='complete',502,'incomplete MCP call result');
    check(x.isError!==true&&Array.isArray(x.content)&&x.content.length<=16&&x.content.every(c=>object(c)&&c.type==='text'&&typeof c.text==='string'),502,'bounded text-only MCP result required');
    const text=x.content.map(c=>c.text).join('\n');check(Buffer.byteLength(text)<=8192,502,'MCP result exceeds limit');
    finish(null,{state:'TOOL_RESULT_UNVERIFIED',protocol:config.protocol,tool:call.tool,text,toolExecution:true,productionCertified:false});return
   }
   check(phase==='list'&&(!modern||x.resultType==='complete'),502,'MCP list result not complete');
   const {names:part,nextCursor}=parseTools(x);check(names.length+part.length<=50&&new Set([...names,...part]).size===names.length+part.length,502,'MCP list exceeds limit or duplicates');
   names.push(...part);if(call){const candidate=x.tools.find(t=>t.name===call.tool);if(candidate)matched=candidate}
   if(nextCursor){check(pages<3&&!cursors.has(nextCursor),502,'MCP pagination limit or loop');cursors.add(nextCursor);list(nextCursor);return}
   if(call){
    try{check(matched,403,'allowlisted tool not discovered');validateReadOnly(matched,call.args)}catch(e){finish(e);return}
    phase='call';callSent=true;send('tools/call',{name:call.tool,arguments:call.args});return
   }
   finish(null,{state:'TOOLS_DISCOVERED_UNVERIFIED',protocol:config.protocol,names,complete:true,toolExecution:false,productionCertified:false})
  }
  try{
   child=spawn(config.binary,[config.entry],{cwd:dirname(config.entry),env:safeEnv(),shell:false,windowsHide:true,stdio:['pipe','pipe','pipe']});
   child.on('error',fail);child.stdin.on('error',()=>{if(!settled)fail()});
   child.once('close',()=>{if(!settled){settled=true;clearTimeout(timer);signal?.removeEventListener('abort',cancel);reject(error(502,callSent?'MCP closed after dispatch; outcome unknown, never retry automatically':'local MCP closed before discovery completed'));return}if(terminal?.err)reject(terminal.err);else resolve(terminal?.out)});
   child.stderr.on('data',b=>{stderr+=b.length;if(stderr>32768)fail()});
   child.stdout.on('data',b=>{
    if(settled)return;
    try{total+=b.length;check(total<=131072,502,'MCP response limit exceeded');buffer=Buffer.concat([buffer,b]);let i;
     while(!settled&&(i=buffer.indexOf(10))!==-1){const line=buffer.subarray(0,i);buffer=buffer.subarray(i+1);check(line.length>0&&line.length<=65536,502,'MCP line limit');handle(line)}
     if(!settled)check(buffer.length<=65536,502,'MCP line limit')
    }catch{fail()}
   });
   timer=setTimeout(()=>finish(error(504,callSent?'MCP timeout after dispatch; outcome unknown, never retry automatically':'local MCP discovery timed out')),config.timeoutMs);
   signal?.addEventListener('abort',cancel,{once:true});if(signal?.aborted){cancel();return}
   modern?send('server/discover'):send('initialize',{protocolVersion:config.protocol,capabilities:{},clientInfo})
  }catch{fail()}
 })
}
