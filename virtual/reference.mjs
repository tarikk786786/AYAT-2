// OFFLINE TEST FIXTURE. Never import into production or attach real providers.
import { DatabaseSync } from 'node:sqlite';
import { randomUUID, randomBytes, createHash } from 'node:crypto';
export const VERSION=1;
export const fixtureTypes=new Set(['gateway.session','route.changed','voice.state','memory.changed','goal.changed','capability.changed','connector.changed','artifact.verified','source.observed','device.changed','pair.changed','incident.changed','release.changed','automation.state','task.changed','effect.changed','effect.receipt','health.changed','settings.changed','browser.changed','acceptance.recorded']);
export const fail=(code,message)=>{throw Object.assign(new Error(message),{code})};
export const expect=(ok,code,message)=>{if(!ok)fail(code,message)};
const canon=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canon).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canon(v[k])).join(',')+'}';
export const digest=v=>createHash('sha256').update(canon(v)).digest('hex');
const parse=v=>JSON.parse(v);
export class Lab{
 constructor(path=':memory:',clock=()=>Date.now()){
  this.db=new DatabaseSync(path);this.clock=clock;this.tokens=new Map();this.browser={epoch:randomBytes(6).readUIntBE(0,6),holder:'agent',privacy:false,expires:0};
  this.db.exec(`PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;
  CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS events(n INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE NOT NULL,type TEXT NOT NULL,visibility TEXT NOT NULL,task TEXT,payload TEXT NOT NULL,at INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS effects(id TEXT PRIMARY KEY,args TEXT NOT NULL,hash TEXT NOT NULL,state TEXT NOT NULL,epoch INTEGER NOT NULL,approval TEXT,receipt TEXT);
  CREATE TABLE IF NOT EXISTS commands(id TEXT PRIMARY KEY,principal TEXT NOT NULL,hash TEXT NOT NULL,result TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT NOT NULL,version INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS fake_provider(id TEXT PRIMARY KEY,receipt TEXT NOT NULL);
  `);
  for(const [k,v] of Object.entries({stream:randomUUID(),stop:'0',epoch:'0'}))this.db.prepare('INSERT OR IGNORE INTO meta VALUES(?,?)').run(k,v);
 }
 close(){this.db.close()}
 meta(k){return this.db.prepare('SELECT v FROM meta WHERE k=?').get(k).v}
 setMeta(k,v){this.db.prepare('UPDATE meta SET v=? WHERE k=?').run(String(v),k)}
 tx(f){this.db.exec('BEGIN IMMEDIATE');try{const r=f();this.db.exec('COMMIT');return r}catch(e){this.db.exec('ROLLBACK');throw e}}
 issue(role='owner'){expect(['owner','viewer','agent'].includes(role),403,'unknown role');let token=randomBytes(32).toString('hex');this.tokens.set(token,{id:randomUUID(),role});return token}
 auth(token,roles){const p=this.tokens.get(token);expect(p&&roles.includes(p.role),403,'scope denied');return p}
 revoke(token){const p=this.tokens.get(token);this.tokens.delete(token);if(p&&this.browser.holder===p.id){this.browser.holder=this.browser.privacy?'blocked':'agent';this.browser.epoch++;this.browser.expires=0}}
 // Only internal trusted fixture code may emit. Roles are not accepted from client bodies.
 emit(type,payload,{visibility='owner',task=null}={}){
   expect(fixtureTypes.has(type),400,'unsupported event type');expect(['owner','paired'].includes(visibility),400,'bad event visibility');
   expect(payload&&typeof payload==='object'&&!Array.isArray(payload),400,'bad payload');
   const str=JSON.stringify(payload);
   expect(str.length<=12000&&!/"(?:password|token|api_key|authorization|secret|credential)"\s*:/i.test(str),400,'sensitive or oversized fixture payload');
   const id=randomUUID();this.db.prepare('INSERT INTO events(id,type,visibility,task,payload,at) VALUES(?,?,?,?,?,?)').run(id,type,visibility,task,str,this.clock());
   return id;
 }
 streamId(p){return this.meta('stream')+':'+p.role}
 rows(p){
  return this.db.prepare("SELECT id,type,task,payload,at FROM events WHERE (?='owner' OR visibility='paired') ORDER BY n").all(p.role).map((r,i)=>({version:VERSION,stream:this.streamId(p),seq:i+1,id:r.id,type:r.type,taskId:r.task,at:r.at,payload:parse(r.payload),fixture:true}));
 }
 snapshot(token){const p=this.auth(token,['owner','viewer']);const rows=this.rows(p);return {version:VERSION,stream:this.streamId(p),highWater:rows.length,events:rows,fixture:true,at:this.clock()}}
 changes(token,stream,cursor){
  const p=this.auth(token,['owner','viewer']),rows=this.rows(p);
  expect(stream===this.streamId(p)&&Number.isSafeInteger(cursor)&&cursor>=0&&cursor<=rows.length,409,'snapshot required');
  return {version:VERSION,stream,events:rows.slice(cursor,cursor+100),hasMore:rows.length>cursor+100,fixture:true};
 }
 readEffect(id){const r=this.db.prepare('SELECT * FROM effects WHERE id=?').get(id);expect(r,404,'effect not found');return {...r,args:parse(r.args),approval:r.approval?parse(r.approval):null,receipt:r.receipt?parse(r.receipt):null}}
 active(){expect(this.meta('stop')==='0',409,'stopped')}
 command(token,id,op,args={}){
  const p=this.auth(token,['owner','agent']);expect(typeof id==='string'&&id.length>0&&id.length<=100,400,'bad command id');
  const h=digest({op,args});
  return this.tx(()=>{
   const previous=this.db.prepare('SELECT * FROM commands WHERE id=?').get(id);
   if(previous){expect(previous.principal===p.id&&previous.hash===h,409,'command conflict');return parse(previous.result)}
   const result=this.apply(p,op,args);
   this.db.prepare('INSERT INTO commands VALUES(?,?,?,?)').run(id,p.id,h,JSON.stringify(result));return result;
  });
 }
 apply(p,op,a){
  const owner=()=>expect(p.role==='owner',403,'owner required');
  if(op==='stop'){owner();this.setMeta('stop',1);this.setMeta('epoch',Number(this.meta('epoch'))+1);this.browser.epoch++;this.browser.holder=this.browser.privacy?'blocked':'agent';this.browser.expires=0;this.emit('health.changed',{state:'STOPPED',detail:'new effects fenced'},{visibility:'paired'});return {state:'STOPPED'}}
  if(op==='resume'){owner();this.setMeta('stop',0);this.emit('health.changed',{state:'DEMO_READY'},{visibility:'paired'});return {state:'DEMO_READY'}}
  if(op==='setting'){
   owner();this.active();expect(['appearance.theme','appearance.reduced_motion','automation.global_pause'].includes(a.key),400,'setting not allowed');
   const valid=a.key==='appearance.theme'?['dark','light'].includes(a.value):typeof a.value==='boolean';
   expect(valid,400,'invalid setting value');
   let r=this.db.prepare('SELECT * FROM settings WHERE k=?').get(a.key),v=r?.version??0;expect(a.expectedVersion===v,409,'stale setting version');
   this.db.prepare('INSERT INTO settings VALUES(?,?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v,version=excluded.version').run(a.key,JSON.stringify(a.value),v+1);
   this.emit('settings.changed',{key:a.key,value:a.value,version:v+1});return {state:'APPLIED',version:v+1};
  }
  if(op==='propose'){
    this.active();expect(typeof a.effectId==='string'&&a.effectId.length<=100&&a.effectId.length>0,400,'bad effect ID');
    expect(a.capability==='fixture.mail'&&typeof a.target==='string'&&a.target.endsWith('@example.invalid')&&typeof a.body==='string'&&a.body.length<=500&&a.cost===0,403,'fixture scope or cost denied');
    expect(!this.db.prepare('SELECT id FROM effects WHERE id=?').get(a.effectId),409,'effect exists');
    const args={capability:a.capability,target:a.target,body:a.body,cost:a.cost},hash=digest(args);
    this.db.prepare('INSERT INTO effects VALUES(?,?,?,?,?,?,?)').run(a.effectId,JSON.stringify(args),hash,'PROPOSED',Number(this.meta('epoch')),null,null);
    this.emit('effect.changed',{effectId:a.effectId,state:'PROPOSED',hash});return {state:'PROPOSED',hash};
  }
  if(op==='approve'){
    owner();this.active();const e=this.readEffect(a.effectId);expect(e.state==='PROPOSED'&&e.hash===a.hash&&e.epoch===Number(this.meta('epoch')),409,'stale or mismatched exact effect');
    const approval={hash:e.hash,expires:this.clock()+30000,epoch:e.epoch,actor:p.id};this.db.prepare('UPDATE effects SET state=?,approval=? WHERE id=?').run('APPROVED',JSON.stringify(approval),e.id);
    this.emit('effect.changed',{effectId:e.id,state:'APPROVED'});return {state:'APPROVED'};
  }
  if(op==='dispatch'){
    this.active();const e=this.readEffect(a.effectId);
    expect(e.state==='APPROVED'&&e.approval?.hash===e.hash&&e.approval.expires>=this.clock()&&e.epoch===Number(this.meta('epoch')),409,'not dispatchable');
    // The fake provider store is local SQLite only, deliberately no external effect.
    this.db.prepare('UPDATE effects SET state=? WHERE id=?').run('DISPATCHED',e.id);
    const receipt={fixture:true,providerRef:'fixture:'+e.id,confirmedAt:this.clock()};
    this.db.prepare('INSERT INTO fake_provider VALUES(?,?)').run(e.id,JSON.stringify(receipt));
    if(a.loseAck===true){this.db.prepare('UPDATE effects SET state=? WHERE id=?').run('UNKNOWN',e.id);this.emit('effect.changed',{effectId:e.id,state:'UNKNOWN'});return {state:'UNKNOWN'}}
    this.db.prepare('UPDATE effects SET state=?,receipt=? WHERE id=?').run('VERIFIED',JSON.stringify(receipt),e.id);
    this.emit('effect.receipt',{effectId:e.id,state:'VERIFIED',receipt});return {state:'VERIFIED',receipt};
  }
  if(op==='reconcile'){
    owner();const e=this.readEffect(a.effectId);expect(e.state==='UNKNOWN',409,'not unknown');
    const r=this.db.prepare('SELECT receipt FROM fake_provider WHERE id=?').get(e.id);expect(r,409,'no authoritative receipt; no resend');
    const receipt=parse(r.receipt);this.db.prepare('UPDATE effects SET state=?,receipt=? WHERE id=?').run('VERIFIED',r.receipt,e.id);this.emit('effect.receipt',{effectId:e.id,state:'VERIFIED',receipt});return {state:'VERIFIED',receipt};
  }
  if(op==='take'||op==='release'||op==='privacy'){
    owner();this.active();
    // Ephemeral, exclusive control lease; restart rotates epoch; production must preserve private capture/owner state and fence persisted sessions.
    const b=this.browser;
    if(op==='take'){expect(b.holder==='agent'||b.holder==='blocked'||b.expires<=this.clock()||b.holder===p.id,409,'already taken');b.holder=p.id;b.expires=this.clock()+30000;b.epoch++}
    if(op==='release'){expect(b.holder===p.id,403,'lease owner required');b.holder='agent';b.privacy=false;b.epoch++}
    if(op==='privacy'){expect(b.holder===p.id&&b.expires>this.clock()&&typeof a.enabled==='boolean',403,'lease required');b.privacy=a.enabled;b.epoch++}
    this.emit('browser.changed',{state:b.privacy?'PRIVATE':b.holder==='agent'?'AGENT':'OWNER',epoch:b.epoch});return {epoch:b.epoch,state:b.privacy?'PRIVATE':b.holder==='agent'?'AGENT':'OWNER'};
  }
  if(op==='input'){
    this.active();const b=this.browser;expect(a.epoch===b.epoch&&!b.privacy,409,'stale or private browser epoch');
    expect((p.role==='agent'&&b.holder==='agent')||(p.role==='owner'&&p.id===b.holder&&b.expires>this.clock()),403,'browser lease denied');
    return {state:'FIXTURE_INPUT_ACCEPTED'}; // no real browser actions
  }
  fail(400,'unknown or unsupported command');
 }
 publicFrame(token,epoch){const p=this.auth(token,['owner','viewer']);expect(!this.browser.privacy&&epoch===this.browser.epoch,403,'private or stale frame');expect(this.meta('stop')==='0',409,'stopped');return {fixture:true,epoch,frame:'NO_PIXELS_CAPTURED',source:'test fixture only'}}
 seed(token){
  this.auth(token,['owner']);return this.tx(()=>{
   this.emit('gateway.session',{state:'FIXTURE_ONLY'},{visibility:'paired'});
   this.emit('route.changed',{state:'BLOCKED',reason:'no authorized production model'},{visibility:'paired'});
   this.emit('voice.state',{state:'UNTESTED',capture:false},{visibility:'paired'});
   this.emit('memory.changed',{state:'SAMPLE',summary:'Example preference record'});
   this.emit('goal.changed',{state:'SAMPLE',summary:'Example learning goal'});
   this.emit('capability.changed',{state:'BLOCKED',name:'MCP live validation'});
   this.emit('connector.changed',{state:'NEEDS_AUTH',name:'Example mail'});
   this.emit('artifact.verified',{state:'FIXTURE_ONLY',name:'Example report'});
   this.emit('automation.state',{state:'DISABLED',name:'Example daily briefing'},{visibility:'paired'});
   this.emit('source.observed',{state:'UNKNOWN',source:'No external source fetched',expiresAt:this.clock()},{visibility:'paired'});
   this.emit('device.changed',{state:'UNPAIRED',name:'TV'},{visibility:'paired'});
   this.emit('pair.changed',{state:'UNPAIRED',name:'Phone'},{visibility:'paired'});
   this.emit('incident.changed',{state:'OPEN',name:'Policy and runtime acceptance pending'},{visibility:'paired'});
   this.emit('release.changed',{state:'BLOCKED',reason:'Main acceptance pending'},{visibility:'paired'});
   return {state:'FIXTURE_SEEDED'};
  })
 }
}
