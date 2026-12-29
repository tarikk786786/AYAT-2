import {VirtualEngine} from './engine.mjs';
import {mcpConfig} from './local-mcp.mjs';
import {browserConfig} from './local-browser.mjs';
import {synthesisConfig} from './local-synthesis.mjs';
import {parseVoiceLaunch} from './local-voice.mjs';
import {virtualServer,listen} from './full-http.mjs';
import {mkdirSync,openSync,closeSync,writeFileSync,unlinkSync,lstatSync,realpathSync} from 'node:fs';
import {resolve,join,dirname} from 'node:path';
import {randomUUID,randomBytes} from 'node:crypto';
import {virtualBaseline,admitVirtualConfig,configDigest} from '../src/admission.mjs';
import {desktopSession,bootstrapGrant,openDesktop} from './desktop-launch.mjs';
const root=resolve('.ayat-virtual'),args=process.argv.slice(2);
let tts=null,browser=null,mcp=null,mcpTool=null,desktop=false;const rest=[];
for(let i=0;i<args.length;i++){if(args[i]==='--desktop'){if(desktop)throw Error('Only one desktop window flag allowed.');desktop=true}else if(args[i]==='--owner-windows-tts'){if(tts||process.platform!=='win32'||!args[i+1])throw Error('Windows only: --owner-windows-tts <absolute-powershell.exe>');tts=synthesisConfig(args[++i])}else if(args[i]==='--owner-browser-preview'){if(browser||!/^\d{4,5}$/.test(args[i+1]??''))throw Error('use --owner-browser-preview <port> <target-id>');browser=browserConfig(Number(args[++i]),args[++i])}else if(args[i]==='--owner-mcp'){if(mcp||i+3>=args.length)throw Error('use --owner-mcp <absolute-binary> <absolute-entry> <protocol>');mcp=mcpConfig(args[++i],args[++i],args[++i])}else if(args[i]==='--owner-mcp-readonly-tool'){if(mcpTool||!args[i+1])throw Error('one explicit read-only tool name required');mcpTool=args[++i]}else rest.push(args[i])}
if(mcpTool){if(!mcp)throw Error('--owner-mcp-readonly-tool requires --owner-mcp');mcp=mcpConfig(mcp.binary,mcp.entry,mcp.protocol,{readOnlyTool:mcpTool})}
const options=parseVoiceLaunch(rest);if(desktop&&options.id)throw Error('Desktop mode owns its persistent workspace; use --resume separately.');mkdirSync(root,{recursive:true,mode:0o700});if(lstatSync(root).isSymbolicLink())throw Error('virtual root symlink forbidden');
const existing=desktop?desktopSession(root):options.id,id=existing??randomUUID(),dir=join(root,id);
if(!existing)mkdirSync(dir,{mode:0o700});else if(!lstatSync(dir).isDirectory()||lstatSync(dir).isSymbolicLink()||dirname(realpathSync(dir))!==realpathSync(root))throw Error('invalid resume directory');
const lock=join(dir,'session.lock');let fd;try{fd=openSync(lock,'wx',0o600);writeFileSync(fd,String(process.pid));}catch{throw Error('Virtual session locked. Stop the other process; after a crash verify no process owns it before manually removing session.lock.')}
closeSync(fd);let engine,server,scheduler,cleaned=false;
function cleanup(){if(cleaned)return;cleaned=true;clearInterval(scheduler);try{engine?.close()}finally{try{unlinkSync(lock)}catch{}}}
try{
 const candidate=virtualBaseline(dir,randomBytes(32).toString('hex'));
 if(admitVirtualConfig(candidate,dir,configDigest(candidate)).length)throw Error('virtual-only admission invariant failed');
 engine=new VirtualEngine(join(dir,'journal.db'),join(dir,'fixture-provider.db'),()=>Date.now(),options.config,options.voice,undefined,tts,undefined,browser,undefined,mcp);
 const owner=engine.issue('owner'),viewer=engine.issue('viewer'),grant=desktop?bootstrapGrant(owner):null;server=virtualServer(engine,{bootstrap:grant});const url=await listen(server);scheduler=setInterval(()=>{try{engine.tick()}catch{console.error('Local scheduler blocked by error; no external action executed.');clearInterval(scheduler)}},1000);scheduler.unref();
 console.log('AYAT REV24 APPLICATION WORKSPACE — local tools + virtual fixtures\n'+url+'\nOwner fixture token: '+owner+'\nRead-only fixture token: '+viewer+'\nSession ID: '+id+'\nVirtual data: '+dir+'\nNo production Gateway is started. Optional local inference is '+(options.config?'owner configured, unverified':'disabled')+'. Local file STT is '+(options.voice?'owner configured, unverified':'disabled')+'. Exact female SAPI is '+(tts?'owner configured, unverified':'disabled')+'. Local CDP preview is '+(browser?'owner configured, unverified':'disabled')+'. MCP is '+(mcp?(mcpTool?'one explicitly allowlisted read-only tool; confirmation required':'owner configured, discovery only'):'disabled')+'. Ctrl+C to stop.');
 if(desktop){const opened=openDesktop(url+'/#launch='+grant.code,root);console.log(opened?'Launching an isolated browser app window.':'Open the printed local address and enter the owner token.');}
 for(const signal of ['SIGINT','SIGTERM'])process.once(signal,()=>{engine.cancelFrame();engine.cancelMcp('CANCELLED_SHUTDOWN');engine.cancelInference('CANCELLED_SHUTDOWN');engine.cancelStt('CANCELLED_SHUTDOWN');engine.cancelTts('CANCELLED_SHUTDOWN');server.close(()=>{cleanup();process.exit(0)});});
}catch(e){cleanup();throw e}
