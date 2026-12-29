// Small synthetic local workload; no inference, real provider, or actual UI renderer.
import {performance} from 'node:perf_hooks';
import {mkdtempSync,rmSync,statSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {VirtualEngine} from '../virtual/engine.mjs';
import {virtualServer,listen} from '../virtual/full-http.mjs';
import {Projection} from '../virtual/projection.mjs';
import assert from 'node:assert/strict';
const dir=mkdtempSync(join(tmpdir(),'ayat-benchmark-'));const journal=join(dir,'journal.db'),provider=join(dir,'provider.db');
let l,s;try{
 l=new VirtualEngine(journal,provider);const owner=l.issue(),viewer=l.issue('viewer'),start=performance.now();const write=[];
 for(let i=0;i<1000;i++){let a=performance.now();l.command(owner,'w'+i,'saveNote',{objectId:'n'+i,text:'Synthetic record '+i+' हिंदी اردو'});write.push(performance.now()-a)}
 const writeTotal=performance.now()-start;
 s=virtualServer(l);const url=await listen(s);const latencies=[];let bytes=0;
 for(let i=0;i<20;i++){const a=performance.now();const r=await fetch(url+'/api/overview',{headers:{Authorization:'Bearer '+owner}});assert.equal(r.status,200);const raw=await r.text();const p=JSON.parse(raw);assert.equal(p.highWater,1000);assert.equal(p.objects.length,1000);latencies.push(performance.now()-a);bytes=Buffer.byteLength(raw)}
 const projection=new Projection();projection.snapshot({...l.snapshot(owner),highWater:0,events:[]});let pages=0;const replayStart=performance.now();
 while(projection.cursor<1000){const r=await fetch(url+'/api/events?cursor='+projection.cursor+'&stream='+encodeURIComponent(projection.stream),{headers:{Authorization:'Bearer '+owner}});assert.equal(r.status,200);assert.ok(projection.delta(await r.json()));pages++}
 const replayMs=performance.now()-replayStart;assert.equal(pages,10);assert.equal(projection.events.length,1000);assert.equal(l.objects(viewer).length,0);
 const pct=(x,p)=>[...x].sort((a,b)=>a-b)[Math.ceil(p*x.length)-1];const round=x=>Number(x.toFixed(2));
 console.log(JSON.stringify({scope:'synthetic Linux local fixture only',node:process.version,records:1000,writeTotalMs:round(writeTotal),writeP95Ms:round(pct(write,.95)),snapshotRequests:20,snapshotResponseBytes:bytes,snapshotMedianMs:round(pct(latencies,.5)),snapshotP95Ms:round(pct(latencies,.95)),replayPages:pages,replayMs:round(replayMs),peakProcessRSSMiB:round(process.resourceUsage().maxRSS/1024),journalAndWalBytes:statSync(journal).size+statSync(journal+'-wal').size,viewerRecords:l.objects(viewer).length},null,2))
}finally{if(s)await new Promise(r=>s.close(r));l?.close();rmSync(dir,{recursive:true,force:true})}
