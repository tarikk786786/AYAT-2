// Deterministic test-only stdio server; implements discovery, NOT actual provider tools.
import {createInterface} from 'node:readline';
let ready=false,modern=false;
const input=createInterface({input:process.stdin});
const write=x=>process.stdout.write(JSON.stringify(x)+'\n');
const meta=p=>p?._meta?.['io.modelcontextprotocol/protocolVersion'];
const tool=name=>({name,inputSchema:{type:'object',properties:{}}});
for await(const line of input){
 const x=JSON.parse(line);
 if(x.method==='initialize'&&x.params.protocolVersion==='2025-11-25'){write({jsonrpc:'2.0',id:x.id,result:{protocolVersion:'2025-11-25',serverInfo:{name:'fixture',version:'1'},capabilities:{tools:{}}}})}
 else if(x.method==='notifications/initialized'){ready=true}
 else if(x.method==='server/discover'&&meta(x.params)==='2026-07-28'){modern=true;ready=true;write({jsonrpc:'2.0',id:x.id,result:{supportedVersions:['2026-07-28'],capabilities:{tools:{}}}})}
 else if(x.method==='tools/list'&&ready&&(!modern||meta(x.params)==='2026-07-28')){
  const second=x.params.cursor==='next';write({jsonrpc:'2.0',id:x.id,result:{...(modern?{resultType:'complete'}:{}),tools:[tool(second?'fixture.second':'fixture.first')],...(second?{}:{nextCursor:'next'})}})
 }else{process.exit(5)}
}
