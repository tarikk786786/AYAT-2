// Run only as an isolated local fixture. Local HTTP, no upstream network or real accounts.
import {createServer} from 'node:http';
import {readFileSync} from 'node:fs';
import {Lab} from './reference.mjs';
const json=(res,status,body)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(JSON.stringify(body))};
const staticFiles={'/':'index.html','/projection.mjs':'projection.mjs','/ui.mjs':'ui.mjs','/ui.css':'ui.css'};
export function createLabServer(lab){
 return createServer(async(req,res)=>{
  try{
   const url=new URL(req.url,'http://127.0.0.1');const auth=req.headers.authorization?.match(/^Bearer ([a-f0-9]{64})$/)?.[1];
   const host=req.headers.host??'';
   if(!/^127\.0\.0\.1:\d+$/.test(host))return json(res,403,{error:'fixture only accepts numeric loopback host'});
   if(req.method==='GET'&&staticFiles[url.pathname]){
    const file=staticFiles[url.pathname],type=file.endsWith('.html')?'text/html':file.endsWith('.css')?'text/css':'text/javascript';
    res.writeHead(200,{'Content-Type':type+'; charset=utf-8','Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",'X-Content-Type-Options':'nosniff'});
    return res.end(readFileSync(new URL(file,import.meta.url)));
   }
   if(req.headers.origin&&req.headers.origin!=='http://'+host)return json(res,403,{error:'origin denied'});
   if(req.method==='GET'&&url.pathname==='/api/snapshot')return json(res,200,lab.snapshot(auth));
   if(req.method==='GET'&&url.pathname==='/api/events')return json(res,200,lab.changes(auth,url.searchParams.get('stream'),Number(url.searchParams.get('cursor'))));
   if(req.method==='POST'&&['/api/command','/api/seed'].includes(url.pathname)){
    if(!String(req.headers['content-type']).startsWith('application/json'))return json(res,415,{error:'JSON required'});
    let body='';for await(const chunk of req){body+=chunk.toString();if(body.length>16000)return json(res,413,{error:'payload too large'})}
    let a;try{a=JSON.parse(body)}catch{return json(res,400,{error:'invalid JSON'})}
    return json(res,200,url.pathname==='/api/seed'?lab.seed(auth):lab.command(auth,a.id,a.op,a.args));
   }
   return json(res,404,{error:'unknown route'});
  }catch(e){return json(res,Number.isInteger(e.code)?e.code:500,{error:Number.isInteger(e.code)?e.message:'fixture internal error'})}
 })
}
export async function listen(server){await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve)});return 'http://127.0.0.1:'+server.address().port}
