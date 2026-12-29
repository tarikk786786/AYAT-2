import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp, mkdir, writeFile, rm, readFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {runOpenClaw, doctor, exists, ROOT} from '../src/foundation.mjs';
import {DeviceHub} from '../virtual/device-hub.mjs';
import {createDeviceClient} from '../virtual/device-client.mjs';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
test('Rev30 default package graph excludes quarantined runtime',async()=>{
 const m=JSON.parse(await readFile(join(ROOT,'package.json'),'utf8')),l=JSON.parse(await readFile(join(ROOT,'package-lock.json'),'utf8'));
 assert.deepEqual(m.dependencies??{},{});assert.deepEqual(Object.keys(l.packages),['']);
});
test('Rev30 direct legacy helper cannot execute an installed runtime',async t=>{
 const root=await mkdtemp(join(tmpdir(),'ayat-q-'));t.after(()=>rm(root,{recursive:true,force:true}));
 const dir=join(root,'node_modules','openclaw'),mark=join(root,'executed');await mkdir(dir,{recursive:true});
 await writeFile(join(dir,'openclaw.mjs'),"import {writeFileSync} from 'node:fs';writeFileSync("+JSON.stringify(mark)+",'executed');");
 await writeFile(join(dir,'package.json'),JSON.stringify({version:'2026.12.22'}));
 await assert.rejects(runOpenClaw(['status'],{root,stdio:'ignore'}),/quarantin|disabled/i);assert.equal(await exists(mark),false);
 const r=await doctor(root);assert.equal(r.runtimeInstalled,true);assert.equal(r.runtimeAuthorized,false);assert.equal(r.runtimeStatus,'QUARANTINED');
});
test('Rev30 device proof and grant expire even after wall clock rollback',()=>{
 let wall=1000000,mono=0;const h=new DeviceHub(()=>wall,()=>{},()=>mono),c=createDeviceClient();
 let g=h.pair('owner',{label:'Probe',publicKey:c.publicKey});wall-=500000;mono=120000;
 assert.equal(h.view('owner').devices.length,0);assert.throws(()=>h.status(c.status(g,1)),/authorization denied/);
 g=h.pair('owner',{label:'Probe',publicKey:c.publicKey});h.status(c.status(g,1));wall-=500000;mono+=1800000;
 assert.equal(h.view('owner').devices.length,0);assert.throws(()=>h.status(c.status(g,2)),/authorization denied/);
});
test('Rev30 recovery import rejects a stale fence after Stop and Resume',async t=>{
 const e=new VirtualEngine(),o=e.issue(),server=virtualServer(e),url=await listen(server);
 t.after(async()=>{server.closeAllConnections();await new Promise(r=>server.close(r));e.close()});
 e.command(o,'note','saveNote',{objectId:'n',text:'fenced local note'});
 const snapshot=e.exportWorkspace(o),fence=e.audioFence('owner');
 e.command(o,'stop','stop');e.command(o,'resume','resume');
 const r=await fetch(url+'/api/workspace/import',{method:'POST',headers:{Authorization:'Bearer '+o,'Content-Type':'application/json','X-AYAT-Recovery-Fence':fence},body:JSON.stringify({id:'stale',snapshot})});
 assert.equal(r.status,409);assert.equal(e.objects(o).filter(x=>x.type==='note').length,1);
});
