import {test} from 'node:test';
import assert from 'node:assert/strict';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
import {createDeviceClient} from '../virtual/device-client.mjs';
async function lab(t){
 let now=1000000;const e=new VirtualEngine(':memory:',':memory:',()=>now),owner=e.issue(),viewer=e.issue('viewer'),other=e.issue(),server=virtualServer(e),url=await listen(server);
 t.after(async()=>{server.closeAllConnections();await new Promise(r=>server.close(r));e.close()});
 const post=async(path,body,token,headers={})=>{const r=await fetch(url+path,{method:'POST',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{}),...headers},body:JSON.stringify(body)});return {status:r.status,body:await r.json()}};
 const consent={'X-AYAT-Device-Consent':'local-status-only'};
 const pair=(c,label='Probe',token=owner)=>post('/api/device/pair',{label,publicKey:c.publicKey},token,consent);
 const status=(a)=>post('/api/device/status',a,null,{'X-AYAT-Device-Protocol':'ayat.device.v1'});
 const revoke=(id,token=owner)=>post('/api/device/revoke',{id},token,consent);
 return {e,owner,viewer,other,post,pair,status,revoke,advance:ms=>now+=ms}
}
test('Rev29 real HTTP device proof rejects wrong key, replay and out-of-order counters',async t=>{
 const f=await lab(t),a=createDeviceClient(),b=createDeviceClient(),r=await f.pair(a);
 assert.equal(r.status,200);assert.equal(f.e.overview(f.owner).deviceHub.devices[0].state,'AWAITING_KEY_PROOF');
 assert.equal((await f.status(b.status(r.body,1))).status,403);
 assert.equal((await f.status(a.status(r.body,2))).status,403);
 const proof=a.status(r.body,1),valid=await f.status(proof);
 assert.deepEqual(valid.body,{protocol:'ayat.device.v1',scope:'controller.status',state:'LOCAL_STAGING_READY',counter:1,expiresAt:r.body.expiresAt,productionCertified:false});
 assert.equal((await f.status(proof)).status,403);assert.equal((await f.status(a.status(r.body,2))).status,429);
 f.advance(500);assert.equal((await f.status(a.status(r.body,2))).status,200);
 assert.equal(f.e.overview(f.owner).deviceHub.devices[0].state,'KEY_VERIFIED')
});
test('Rev29 device pairing and revocation require exact owner, consent and canonical data',async t=>{
 const f=await lab(t),a=createDeviceClient();
 assert.equal((await f.pair(a,'Probe',f.viewer)).status,403);
 assert.equal((await f.post('/api/device/pair',{label:'Probe',publicKey:a.publicKey},f.owner)).status,403);
 assert.equal((await f.pair({publicKey:'bad'})).status,400);
 assert.equal((await f.pair({publicKey:a.publicKey+'='})).status,400);
 assert.equal((await f.post('/api/device/pair',{label:'Probe',publicKey:a.publicKey,scope:'admin'},f.owner,{'X-AYAT-Device-Consent':'local-status-only'})).status,400);
 const {body:g}=await f.pair(a);
 assert.equal((await f.pair(a)).status,409);
 assert.deepEqual(f.e.overview(f.viewer).deviceHub.devices,[]);assert.deepEqual(f.e.overview(f.other).deviceHub.devices,[]);
 assert.equal((await f.revoke(g.id,f.other)).status,403);
 assert.equal((await f.revoke(g.id,f.viewer)).status,403);
 assert.equal((await f.revoke(g.id)).status,200);
 assert.equal((await f.status(a.status(g,1))).status,403)
});
test('Rev29 device grants expire, Stop clears them, owner token revocation clears them',async t=>{
 const f=await lab(t),a=createDeviceClient(),{body:first}=await f.pair(a);
 f.advance(120000);assert.equal((await f.status(a.status(first,1))).status,403);
 const {body:second}=await f.pair(a);assert.equal((await f.status(a.status(second,1))).status,200);
 f.advance(1800000);assert.equal((await f.status(a.status(second,2))).status,403);
 const {body:third}=await f.pair(a);f.e.command(f.owner,'stop','stop');assert.equal((await f.status(a.status(third,1))).status,409);
 f.e.command(f.owner,'resume','resume');assert.equal((await f.status(a.status(third,1))).status,403);
 const {body:fourth}=await f.pair(a);f.e.revoke(f.owner);assert.equal((await f.status(a.status(fourth,1))).status,403)
});
test('Rev29 device capacity is bounded, isolated from private data and reflected in conditional overview',async t=>{
 const f=await lab(t),a=createDeviceClient(),{body:g}=await f.pair(a);
 for(let i=0;i<7;i++)assert.equal((await f.pair(createDeviceClient(),'Probe '+i)).status,200);
 assert.equal((await f.pair(createDeviceClient())).status,429);
 const base=f.e.overview(f.owner),delta=f.e.overviewIfChanged(f.owner,base.stream,base.highWater);
 assert.equal(delta.unchanged,true);assert.equal(delta.deviceHub.devices.length,8);
 assert.equal((await f.status({...a.status(g,1),command:'stop'})).status,400);
 assert.equal((await f.post('/api/device/status',a.status(g,1),f.owner,{'X-AYAT-Device-Protocol':'ayat.device.v1'})).status,403);
 const verified=await f.status(a.status(g,1));assert.equal(verified.status,200);assert.ok(!JSON.stringify(verified.body).includes('Probe'));
 const proof=f.e.overviewIfChanged(f.owner,base.stream,base.highWater);assert.equal(proof.deviceHub.devices[0].state,'KEY_VERIFIED');assert.ok(proof.events.some(x=>x.type==='pair.changed'&&x.payload.state==='KEY_VERIFIED'));
 assert.ok(!JSON.stringify(proof.events).includes(a.publicKey));assert.ok(!JSON.stringify(proof.events).includes(g.challenge));assert.equal(f.e.overview(f.viewer).events.length,0);
 f.advance(120000);const expired=f.e.overviewIfChanged(f.owner,proof.stream,proof.highWater);assert.equal(expired.unchanged,true);assert.equal(expired.deviceHub.devices.length,1);
 const restarted=new VirtualEngine();try{assert.throws(()=>restarted.deviceStatus(a.status(g,2)),/authorization denied/)}finally{restarted.close()}
});
