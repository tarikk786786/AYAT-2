// Explicit read-only Chrome DevTools Protocol screenshot adapter.
// Never discovers account tabs, navigates, evaluates JavaScript, clicks, or reads cookies.
const error=(code,message)=>Object.assign(Error(message),{code});
const check=(v,c,m)=>{if(!v)throw error(c,m)};
export function browserConfig(port,target,{timeoutMs=3000}={}){
 check(Number.isInteger(port)&&port>=1024&&port<=65535&&typeof target==='string'&&/^[A-Za-z0-9_-]{1,100}$/.test(target),400,'numeric loopback CDP port and explicit tab target required');
 check(Number.isInteger(timeoutMs)&&timeoutMs>=50&&timeoutMs<=5000,400,'invalid screenshot timeout');
 return Object.freeze({port,target,timeoutMs})
}
export function screenshotClip(metrics){
 const v=metrics?.cssVisualViewport;
 check(v&&[v.pageX,v.pageY,v.clientWidth,v.clientHeight].every(Number.isFinite)&&v.pageX>=0&&v.pageY>=0&&v.pageX<1e7&&v.pageY<1e7&&v.clientWidth>=1&&v.clientHeight>=1,502,'invalid browser viewport');
 return {x:v.pageX,y:v.pageY,width:Math.min(960,v.clientWidth),height:Math.min(540,v.clientHeight),scale:1}
}
export function jpegDimensions(b){
 check(Buffer.isBuffer(b)&&b.length>=16&&b.length<=512*1024&&b[0]===255&&b[1]===216&&b.at(-2)===255&&b.at(-1)===217,502,'invalid or oversized screenshot');
 let p=2;
 while(p+4<b.length){
  if(b[p++]!==255)break;while(b[p]===255)p++;const marker=b[p++];
  if(marker===0xd9||marker===0xda)break;
  if(p+2>b.length)break;const n=b.readUInt16BE(p);if(n<2||p+n>b.length)break;
  if([0xc0,0xc1,0xc2].includes(marker)){
   check(n>=8,502,'invalid screenshot dimensions');const height=b.readUInt16BE(p+3),width=b.readUInt16BE(p+5);
   check(width>=1&&height>=1&&width<=1920&&height<=1080,502,'screenshot pixel limit exceeded');return {width,height}
  }
  p+=n
 }
 throw error(502,'screenshot dimensions missing')
}
export function decodeScreenshot(data){
 check(typeof data==='string'&&data.length>0&&data.length<=700000&&/^[A-Za-z0-9+/]+={0,2}$/.test(data)&&data.length%4===0,502,'invalid screenshot response');
 const b=Buffer.from(data,'base64');check(b.toString('base64')===data,502,'invalid screenshot encoding');return {bytes:b,...jpegDimensions(b)}
}
export async function captureBrowser(config,signal,makeSocket=url=>new WebSocket(url)){
 if(signal?.aborted)throw error(409,'browser capture cancelled');
 return new Promise((resolve,reject)=>{
  let ws,timer,done=false,stage=0;
  const finish=(e,value)=>{if(done)return;done=true;clearTimeout(timer);signal?.removeEventListener('abort',cancel);try{ws?.close()}catch{}if(e)reject(e);else resolve(value)};
  const cancel=()=>finish(error(409,'browser capture cancelled'));
  const fail=()=>finish(error(502,'local browser unavailable or capture failed'));
  try{
   ws=makeSocket('ws://127.0.0.1:'+config.port+'/devtools/page/'+config.target);
   ws.addEventListener('open',()=>{if(done)return;try{stage=1;ws.send(JSON.stringify({id:1,method:'Page.getLayoutMetrics'}))}catch{fail()}});
   ws.addEventListener('message',e=>{
    if(done)return;
    try{
     check(typeof e.data==='string'&&e.data.length<=710000,502,'invalid browser response');
     const m=JSON.parse(e.data);
     check(m&&typeof m==='object',502,'invalid browser response');
     // Events (no id) are discarded, never forwarded or logged.
     if(m.id===undefined&&typeof m.method==='string')return;
     check(m.id===stage&&!m.error&&m.result&&typeof m.result==='object',502,'browser response mismatch');
     if(stage===1){const clip=screenshotClip(m.result);stage=2;ws.send(JSON.stringify({id:2,method:'Page.captureScreenshot',params:{format:'jpeg',quality:60,clip,fromSurface:true,captureBeyondViewport:false}}));return}
     check(stage===2,502,'browser response mismatch');
     const out=decodeScreenshot(m.result.data);finish(null,out)
    }catch{fail()}
   });
   ws.addEventListener('error',fail);ws.addEventListener('close',fail);
   timer=setTimeout(()=>finish(error(504,'browser capture timed out')),config.timeoutMs);
   signal?.addEventListener('abort',cancel,{once:true});if(signal?.aborted)cancel()
  }catch{fail()}
 })
}

// Explicit owner-only listing of page IDs and titles from an isolated CDP browser.
// Do not return URLs, cookies, storage, or any page contents.
export async function listPreviewTabs(port,signal){
 browserConfig(port,'validation');
 const {request}=await import('node:http');
 if(signal?.aborted)throw error(409,'tab discovery cancelled');
 return new Promise((resolve,reject)=>{
  let done=false,timer,req,res;
  const finish=(e,x)=>{if(done)return;done=true;clearTimeout(timer);signal?.removeEventListener('abort',abort);if(e){res?.destroy();req?.destroy();reject(e)}else resolve(x)};
  const abort=()=>finish(error(409,'tab discovery cancelled'));
  try{
   req=request({hostname:'127.0.0.1',port,path:'/json/list',method:'GET',agent:false,headers:{Accept:'application/json'}},r=>{
    res=r;if(r.statusCode!==200||String(r.headers['content-type']??'').split(';')[0].trim().toLowerCase()!=='application/json'){finish(error(502,'isolated browser tab list unavailable'));return}
    let size=0;const chunks=[];r.on('data',b=>{size+=b.length;if(size>128*1024)finish(error(502,'tab catalog exceeds limit'));else chunks.push(b)});
    r.on('end',()=>{if(done)return;try{
     const x=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks)));check(Array.isArray(x)&&x.length<=100,502,'invalid tab catalog');
     const seen=new Set(),tabs=[];for(const t of x){if(t?.type!=='page'||typeof t.id!=='string'||!(/^[A-Za-z0-9_-]{1,100}$/).test(t.id)||seen.has(t.id))continue;seen.add(t.id);tabs.push({id:t.id,title:typeof t.title==='string'?t.title.slice(0,120):'Untitled'})}finish(null,tabs)
    }catch{finish(error(502,'invalid tab catalog'))}});
    r.on('error',()=>finish(error(502,'tab discovery interrupted')));r.on('aborted',()=>finish(error(502,'tab discovery interrupted')))
   });req.on('error',()=>finish(error(502,'isolated browser unavailable on the local port')));timer=setTimeout(()=>finish(error(504,'browser discovery timeout')),4000);signal?.addEventListener('abort',abort,{once:true});if(signal?.aborted){abort();return}req.end()
  }catch{finish(error(502,'browser discovery unavailable'))}
 })
}
