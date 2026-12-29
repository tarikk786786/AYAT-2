// Test-only local calculator. No accounts, files, network or real provider.
import {createInterface} from 'node:readline';
const input=createInterface({input:process.stdin}),write=x=>process.stdout.write(JSON.stringify(x)+'\n');
let modern=false,ready=false;
const tool={name:'fixture.sum',annotations:{readOnlyHint:true,destructiveHint:false},inputSchema:{type:'object',additionalProperties:false,properties:{a:{type:'integer',minimum:-10000,maximum:10000},b:{type:'integer',minimum:-10000,maximum:10000}},required:['a','b']}};
for await(const line of input){
 const x=JSON.parse(line),respond=result=>write({jsonrpc:'2.0',id:x.id,result});
 if(x.method==='initialize'){respond({protocolVersion:'2025-11-25',serverInfo:{name:'fixture',version:'1'},capabilities:{tools:{}}})}
 else if(x.method==='notifications/initialized'){ready=true}
 else if(x.method==='server/discover'&&x.params._meta?.['io.modelcontextprotocol/protocolVersion']==='2026-07-28'){modern=true;ready=true;respond({supportedVersions:['2026-07-28'],capabilities:{tools:{}}})}
 else if(x.method==='tools/list'&&ready){respond({...(modern?{resultType:'complete'}:{}),tools:[tool]})}
 else if(x.method==='tools/call'&&ready&&x.params.name===tool.name){respond({...(modern?{resultType:'complete'}:{}),content:[{type:'text',text:String(x.params.arguments.a+x.params.arguments.b)}],isError:false})}
 else process.exit(5)
}
